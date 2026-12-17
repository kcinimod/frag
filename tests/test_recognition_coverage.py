from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
import gzip
import json

import pytest

from frag.annual_note_claims import NoteDiscoveryCache, NoteSource, _check_recognition_coverage, _sources, _targeted_discovery, interpret_notes
from frag.filing_claims import ClaimCalls
from frag.local_model import ModelUnavailable, PromptBudget, RecognitionReviewer
from frag.lookup import ask_revenue
from frag.recognition_coverage import WHOLE, check_coverage
from frag.revenue_selection import filing_inventory
from frag.store import SourceMetadata, SourceStore
from frag.web import create_app


EVIDENCE = Path(__file__).resolve().parents[1] / "artifacts/phase06/annual-lookup-evaluation"
RESTAURANT = "cava:RestaurantRevenueMember"
PACKAGED = "cava:CPGRevenueAndOtherMember"


@pytest.fixture(scope="module")
def cava_bytes():
    with ZipFile(EVIDENCE / "custody.zip") as custody, ZipFile(BytesIO(custody.read("runner/inputs.zip"))) as runner:
        source = next(source for source in json.loads(runner.read("manifest.json"))["sources"]
                      if source["ticker"] == "CAVA")
        original = runner.read(source["path"])
    return original


@pytest.fixture(scope="module")
def cava_original(cava_bytes):
    return filing_inventory(cava_bytes)


def claim(stream, sources, scope, policy):
    reference = next((ref for ref, value in sources.items() if scope in value["text"] and policy in value["text"]), None)
    if reference is None:
        return None
    return {"stream": stream, "scope_source": reference, "policy_source": reference}


def retained_case(year):
    with ZipFile(EVIDENCE / "remaining-evidence/captures.zip") as archive:
        return json.loads(gzip.decompress(archive.read(f"candidate/CAVA-{year}.json.gz")))["case"]


def cava_reviewer(complete, recovery_stages):
    def reviewer(stage, payload):
        """Deterministic test double with source-scoped claims against the original excerpts."""
        evidence = json.loads(payload["messages"][1]["content"])
        if "-scoped-timing-" in stage:
            return json.dumps({"claims": []})
        if stage.endswith("-confirm"):
            return json.dumps({"claims": [{"stream": key} for key in evidence["mappings"]]})
        if stage.startswith("notes-coverage-"):
            if stage.endswith("-recovery"):
                recovery_stages.append(stage)
            policies = evidence["policies"]
            claims = [claim(PACKAGED, policies, "CPG revenue associated with dips, spreads, and dressings",
                            "recognized upon transfer of control")] if PACKAGED in evidence["streams"] else []
            if complete and RESTAURANT in evidence["streams"]:
                claims.append(claim(RESTAURANT, policies, "in-restaurant and digital revenue",
                                    "when payment is tendered at the point of sale"))
            return json.dumps({"claims": [item for item in claims if item is not None]})
        candidates = evidence["candidates"]
        claims = []
        for ref, candidate in candidates.items():
            text = " ".join(item["text"] for item in candidate["sources"].values())
            status = "supported" if candidate["topic"] in {"consolidation", "revenue_breakdown"} else "inapplicable"
            if candidate["topic"] == "revenue_recognition" and ("CPG revenue" in text or "loyalty" in text.casefold()):
                status = "supported"
            claims.append({"candidate": ref, "status": status, "reason": "Pinned regression test decision."})
        return json.dumps({"claims": claims})

    return reviewer


@pytest.mark.parametrize("year", [2022, 2023, 2024])
@pytest.mark.parametrize("complete", [False, True])
def test_cava_requires_both_original_policies(cava_original, year, complete):
    old = retained_case(year)
    fact = old["lookup"]["fact"]
    assert cava_original.original_sha256 == old["original_sha256"]
    recovery_stages = []
    reviewer = cava_reviewer(complete, recovery_stages)
    result, interpretation = interpret_notes(cava_original, {"facts": [fact]}, reviewer, year,
                                              discovery_cache=NoteDiscoveryCache(), require_recognition_coverage=True)
    updated = result["facts"][0]
    coverage = updated["recognition_coverage"]
    assert set(coverage["streams"]) == {RESTAURANT, PACKAGED}
    assert updated["normalized_amount"] == fact["normalized_amount"]
    assert interpretation["version"] == "original-note-claims-v3"
    assert len(recovery_stages) <= 1
    if complete:
        assert coverage["status"] == "complete"
        assert updated["status"] == "verified"
        assert all(link["policy_source"].replace(":", "-") in {note["id"].removeprefix("disclosure-")
                   for note in updated["applicable_notes"]} for link in coverage["links"].values())
    else:
        assert updated["status"] == "provisional"
        assert "Restaurant revenue" in updated["applicable_notes_gap"]
        source = {"source_id": fact["source_id"], "source_hash": cava_original.original_sha256,
                  "facts": [updated], "parser_version": fact["parser_version"], "diagnostics": [],
                  "period_interpretation": old["period_interpretation"], "statement_periods": old["statement_periods"]}
        answer = ask_revenue(source, f"What was revenue in FY{year}?", lambda _: pytest.fail("Provisional amount was planned."))
        assert answer["status"] == "evidence_unavailable"
        assert answer["citations"]


def test_whole_company_policy_requires_verified_quotes_and_independent_confirmation():
    from frag.annual_note_claims import NoteSource

    sentence = "All of our consolidated sales follow one policy. Sales are recognized on shipment."
    policies = {"8:20": NoteSource(sentence, {"start": {"line": 8, "character": 20}})}
    observation = {"reporting_period": {"fiscal_year": 2024}}

    def reviewer(stage, payload):
        answer = {"stream": WHOLE} if stage.endswith("-confirm") else {
            "stream": WHOLE, "scope_quote": "Q1", "policy_quote": "Q2",
        }
        return json.dumps({"claims": [answer]})

    assert check_coverage(ClaimCalls(reviewer), observation, {}, policies).missing == []
    incomplete = {"8:20": NoteSource("Packaged products are recognized on shipment.", policies["8:20"].locator)}
    assert check_coverage(ClaimCalls(reviewer), observation, {}, incomplete).missing == ["consolidated revenue"]


def test_focused_search_can_find_an_issuer_wide_policy_outside_the_primary_nomination():
    observation = {"reporting_period": {"fiscal_year": 2024}}
    operative = "All consolidated net sales are recognized upon shipment."
    original = {
        "8:20": NoteSource("Financial policies include subsequent events.", {"start": {"line": 8, "character": 20}}),
        "100:20": NoteSource(operative, {"start": {"line": 100, "character": 20}}),
    }
    stages = []

    def reviewer(stage, payload):
        stages.append(stage)
        evidence = json.loads(payload["messages"][1]["content"])
        assert set(evidence["policies"]) == {"100:20"}
        if stage.endswith("-confirm"):
            assert evidence["mappings"][WHOLE]["policy_quote"] == operative
            return json.dumps({"claims": [{"stream": WHOLE}]})
        return json.dumps({"claims": [{"stream": WHOLE, "scope_quote": "Q1", "policy_quote": "Q1"}]})

    coverage = check_coverage(ClaimCalls(reviewer), observation, {}, {}, original_sources=original)
    assert stages == ["notes-coverage-2024-recovery", "notes-coverage-2024-recovery-confirm"]
    assert coverage.links[WHOLE]["policy_source"] == "100:20"
    assert not coverage.missing


def test_scoped_timing_uses_original_class_and_preserves_unknown_residual():
    from frag.recognition_coverage import _scoped_timing_coverage

    def original(line, text):
        return NoteSource(text, {"start": {"line": line, "character": 1}})

    timing = "Revenue recognition typically occurs upon delivery of our manufactured products."
    sources = {
        "1:1": original(1, "Our manufactured products include the Sheet line."),
        "2:1": original(2, "First. Second. Third. Fourth. Fifth. Sixth. " + timing),
        "3:1": original(3, "Our revenues are recorded net of discounts."),
        "4:1": original(4, "Sheet"),
        "5:1": original(5, "Other product revenues"),
    }
    streams = {
        "sheet": {"label": "Sheet", "label_locator": {"line": 4, "character": 1}},
        "other": {"label": "Other product revenues", "label_locator": {"line": 5, "character": 1}},
    }
    observation = {"reporting_period": {"fiscal_year": 2024}}
    calls = []

    def reviewer(stage, payload):
        evidence = json.loads(payload["messages"][1]["content"])
        calls.append(stage)
        assert set(evidence["streams"]) == {"sheet"}
        assert evidence["scope_sources"]["1:1"]["text"] == sources["1:1"].text
        assert evidence["timing_clauses"] == {"Q1": {"source": "2:1", "text": timing}}
        claim = {"stream": "sheet"}
        if not stage.endswith("-confirm"):
            claim.update(scope_source="1:1", policy_quote="Q1", additional_timing="none")
        return json.dumps({"claims": [claim]})

    links = _scoped_timing_coverage(ClaimCalls(reviewer), "test", observation, streams,
                                    {"2:1": sources["2:1"], "3:1": sources["3:1"]}, sources)
    assert links == {"sheet": {"stream": "sheet", "scope_source": "1:1", "policy_source": "2:1",
                                "policy_quote": timing}}
    assert calls == ["test-scoped-timing-1", "test-scoped-timing-1-confirm"]


def test_scoped_timing_residual_requires_product_statement_and_product_wide_original():
    from frag.recognition_coverage import _scoped_timing_coverage

    def original(line, text):
        return NoteSource(text, {"start": {"line": line, "character": 1}})

    timing = ("We recognize net product revenues from sales of our products when customers obtain control, "
              "upon delivery for equipment and upon installation for systems.")
    originals = {
        "1:1": original(1, "Other product revenues included systems sales."),
        "2:1": original(2, timing),
        "3:1": original(3, "We recognize renewal revenue when service starts."),
        "4:1": original(4, "Other product revenues"),
    }
    streams = {"other": {"label": "Other product revenues", "label_locator": {"line": 4, "character": 1}}}
    observation = {"reporting_period": {"fiscal_year": 2024}}
    policies = {"3:1": originals["3:1"]}

    def reviewer(stage, payload):
        evidence = json.loads(payload["messages"][1]["content"])
        assert evidence["timing_clauses"]["Q1"] == {"source": "2:1", "text": timing}
        claim = {"stream": "other"}
        if not stage.endswith("-confirm"):
            assert set(payload["response_format"]["schema"]["properties"]["claims"]["items"]["properties"]
                       ["policy_quote"]["enum"]) == {"Q1"}
            claim.update(scope_source="4:1", policy_quote="Q1", additional_timing="none")
        return json.dumps({"claims": [claim]})

    assert not _scoped_timing_coverage(ClaimCalls(reviewer), "test", observation, streams, policies, originals)
    partial = {ref: source for ref, source in originals.items() if ref != "2:1"}
    assert not _scoped_timing_coverage(ClaimCalls(reviewer), "test", observation, streams, policies, partial,
                                       net_product_revenue=True)
    links = _scoped_timing_coverage(ClaimCalls(reviewer), "test", observation, streams, policies, originals,
                                    net_product_revenue=True)
    assert links["other"]["policy_source"] == "2:1"


def test_explicit_end_use_market_partition_uses_confirmed_consolidated_policy(cava_bytes):
    # Synthetic layout derived from the existing tagged product-axis fixture.
    lead_in = b"revenue was as follows for the fiscal years indicated"
    revised_lead_in = b"revenue by end-use markets was as follows for the fiscal years indicated"
    rule_start = b"CPG revenue associated with dips, spreads, and dressings"
    rule = b"All consolidated sales are recognized upon transfer of control."
    assert lead_in in cava_bytes and rule_start in cava_bytes
    inventory = filing_inventory(cava_bytes.replace(lead_in, revised_lead_in, 1)
                                 .replace(rule_start, rule + b" " + rule_start, 1))
    fact = retained_case(2024)["lookup"]["fact"]
    statement = fact["locators"]["value"]["table"]
    original = _sources(inventory, statement)
    ref, policy = next((ref, source) for ref, source in original.items() if source.text.startswith(rule.decode()))
    decisions = [{"topic": "revenue_recognition", "status": "supported", "sources": [ref],
                  "locators": [policy.locator]}]

    def confirm_original_scope(stage, payload):
        evidence = json.loads(payload["messages"][1]["content"])
        assert list(evidence["streams"]) == [WHOLE]
        if stage.endswith("-confirm"):
            assert "end-use markets" in evidence["mappings"][WHOLE]["scope_quote"]
            assert evidence["mappings"][WHOLE]["policy_quote"] == rule.decode()
            return json.dumps({"claims": [{"stream": WHOLE}]})
        quotes = evidence["quotations"]
        return json.dumps({"claims": [{
            "stream": WHOLE,
            "scope_quote": next(key for key, quote in quotes.items() if "end-use markets" in quote["text"]),
            "policy_quote": next(key for key, quote in quotes.items() if quote["text"] == rule.decode()),
        }]})

    discovery = _targeted_discovery(inventory, statement)
    coverage, sources = _check_recognition_coverage(inventory, ClaimCalls(confirm_original_scope), fact,
                                                     discovery, decisions)
    assert not coverage.missing
    assert coverage.links[WHOLE]["policy_source"] == ref
    assert "end-use markets" in sources[coverage.links[WHOLE]["scope_source"]].text
    rejected, _ = _check_recognition_coverage(inventory, ClaimCalls(lambda *_: '{"claims":[]}'), fact,
                                              discovery, decisions)
    assert rejected.missing == ["consolidated revenue"]


@pytest.mark.parametrize("universal", [False, True])
def test_service_segment_policies_need_genuinely_universal_original_scope(universal):
    from frag.annual_note_claims import NoteSource

    scope = "We provide installation and maintenance services."
    rule = "All of our revenue is recognized over time." if universal else "We recognize some revenue over time."
    groups = {"install": {"label": "Installation Segment"}, "maintain": {"label": "Maintenance Segment"}}
    facts = {"reporting_period": {"fiscal_year": 2024}}
    policies = {
        "8:20": NoteSource(scope + " " + rule, {"start": {"line": 8, "character": 20}}),
        "8:100": NoteSource("Revenue is recognized based on progress.", {"start": {"line": 8, "character": 100}}),
    }

    def reviewer(stage, payload):
        evidence = json.loads(payload["messages"][1]["content"])
        if stage.endswith("-all-revenue"):
            assert evidence["quotations"]["Q2"]["text"] == rule
            return '{"claims":[{"stream":"consolidated_revenue","scope_quote":"Q1","policy_quote":"Q2"}]}'
        if stage.endswith("-all-revenue-confirm"):
            return '{"claims":[{"stream":"consolidated_revenue"}]}'
        return json.dumps({"claims": [
            {"stream": stream, "scope_source": "8:20", "policy_source": "8:100"} for stream in groups
        ]})

    coverage = check_coverage(ClaimCalls(reviewer), facts, groups, policies, original_sources=policies)
    assert set(coverage.links) == (set(groups) if universal else set())


@pytest.mark.parametrize("confirm", [True, False])
def test_named_scope_recovery_distinguishes_the_reported_stream_from_a_sibling_exclusion(confirm):
    from frag.annual_note_claims import NoteSource

    stream = "reimbursements"
    label = "Pooled wellness contribution reimbursements"
    streams = {stream: {"label": label}, "other": {"label": f"Service fees, excluding {label}"}}
    policies = {
        "8:20": NoteSource("Service fees are recognized over time.", {"start": {"line": 8, "character": 20}}),
    }
    scope = NoteSource(f"The wellness services category is disaggregated to show {label}.",
                       {"start": {"line": 8, "character": 200}})
    facts = {"reporting_period": {"fiscal_year": 2024}}

    def reviewer(stage, payload):
        if "named-scope" in stage:
            evidence = json.loads(payload["messages"][1]["content"])
            if stream not in evidence["streams"]:
                return '{"claims":[]}'
            assert evidence["original_sources"]["8:200"]["text"] == scope.text
            if stage.endswith("-confirm"):
                return json.dumps({"claims": [{"stream": stream}] if confirm else []})
            return json.dumps({"claims": [{"stream": stream, "scope_source": "8:200", "policy_source": "8:20"}]})
        return '{"claims":[]}'

    coverage = check_coverage(ClaimCalls(reviewer), facts, streams, policies,
                              original_sources=policies | {"8:200": scope})
    assert (stream in coverage.links) is confirm
    assert "other" not in coverage.links


@pytest.mark.parametrize("confirm", [True, False])
def test_product_class_requires_independent_timing_confirmation_and_preserves_exceptions(confirm):
    from frag.annual_note_claims import NoteSource
    from frag.recognition_coverage import ProductClass, _product_class_coverage

    source = NoteSource("We recognize revenue from product sales upon delivery to customers.",
                        {"start": {"line": 8, "character": 20}})
    group = ProductClass("8:90", "8:110", "1500", {
        "8:90": NoteSource("Total product sales", {"start": {"line": 8, "character": 90}}),
        "8:110": NoteSource("1,500", {"start": {"line": 8, "character": 110}}),
    }, ("product_a", "product_b", "revenue_share", "confirmed_share"))
    streams = {
        "product_a": {"label": "Product A"}, "product_b": {"label": "Product B"},
        "revenue_share": {"label": "Revenue share"},
        "confirmed_share": {"label": "Other collaboration revenue share"},
        "royalty": {"label": "Royalty revenue"},
    }
    existing = {"confirmed_share": {"scope_source": "8:400", "policy_source": "8:400"}}
    calls_seen = []

    def model(stage, payload):
        calls_seen.append(stage)
        evidence = json.loads(payload["messages"][1]["content"])
        if stage.endswith("-confirm"):
            assert evidence["proposed_timing_quote"] == source.text
            return json.dumps({"claims": [{
                "scope_source": "8:90", "conclusion": "product sales timing policy" if confirm else "limited or unclear",
            }]})
        assert set(evidence["streams"]) == {"product_a", "product_b"}
        assert evidence["subtotal_normalized_amount"] == "1500"
        assert evidence["separately_covered_product_rows"] == ["Other collaboration revenue share"]
        assert evidence["unverified_exceptions"] == ["Revenue share"]
        assert evidence["other_revenue_rows"] == ["Royalty revenue"]
        return '{"claims":[{"scope_source":"8:90","policy_quote":"Q1"}]}'

    grouped = _product_class_coverage(
        ClaimCalls(model), "product-coverage",
        {"company": "Example Corporation", "reporting_period": {"fiscal_year": 2024}, "scope": "consolidated"},
        streams, existing, {"8:20": source}, group,
    )
    assert calls_seen == ["product-coverage", "product-coverage-confirm"]
    assert set(grouped) == ({"product_a", "product_b"} if confirm else set())
    for link in grouped.values():
        assert link["subtotal_source"] == "8:110" and link["policy_source"] == "8:20"


@pytest.mark.parametrize(("recognition_text", "complete", "expected"), [
    ("Systems revenue is recognized upon shipment. Services revenue is recognized over time.", True, True),
    ("Systems revenue is recognized upon shipment. Services revenue is recognized over time.", False, False),
    ("Systems revenue and services revenue are included in the consolidated total.", True, False),
])
def test_empty_nomination_recovery_requires_exact_complete_operative_component_coverage(
    recognition_text, complete, expected,
):
    from frag.annual_note_claims import _confirmed_original_recognition
    from frag.recognition_coverage import Coverage

    inventory = filing_inventory(f"<html><body><div>{recognition_text}</div></body></html>".encode())
    sources = _sources(inventory, -1)
    ref, = sources
    streams = {label: {"label": label, "amount_locator": {"line": 5}} for label in ("Systems", "Services")}
    links = {label: {"stream": label, "scope_source": ref, "policy_source": ref}
             for label in streams if complete or label == "Systems"}
    assert _confirmed_original_recognition(inventory, Coverage(streams, links, False), sources) is expected


@pytest.mark.parametrize("stop", [None, "initial", "confirmation", "tokenizer"])
def test_budget_checks_long_original_scope_and_policy_together(stop):
    from frag.annual_note_claims import NoteSource

    scope = "All consolidated sales follow the same policy."
    rule = "Sales are recognized upon delivery."
    policies = {
        "8:20": NoteSource(scope, {"start": {"line": 8, "character": 20}}),
        "8:80": NoteSource(rule + (" Additional terms apply to the transaction." * 300),
                           {"start": {"line": 8, "character": 80}}),
    }
    observation = {"reporting_period": {"fiscal_year": 2024}, "value": {"redundant_locator": [0] * 1000}}
    generated = []

    class Reviewer(RecognitionReviewer):
        def prompt_budget(self, payload):
            incoming = json.loads(payload["messages"][1]["content"])
            assert incoming["policies"] == {key: source.record() for key, source in policies.items()}
            assert incoming["observation"]["reporting_period"] == observation["reporting_period"]
            confirmation = "mappings" in incoming
            if stop == "tokenizer":
                raise ModelUnavailable
            over = (stop == "initial" or stop == "confirmation" and confirmation
                    or "value" in incoming["observation"])
            return PromptBudget(851 if over else 850, payload["max_tokens"], 1500)

        def __call__(self, stage, payload):
            generated.append(stage)
            evidence = json.loads(payload["messages"][1]["content"])
            assert len(payload["messages"][1]["content"]) > 11_000
            assert "value" not in evidence["observation"]
            if stage.endswith("-confirm"):
                assert evidence["mappings"][WHOLE]["scope_quote"] == scope
                assert evidence["mappings"][WHOLE]["policy_quote"] == rule
                claim = {"stream": WHOLE}
            else:
                claim = {"stream": WHOLE, "scope_quote": "Q1", "policy_quote": "Q2"}
            return json.dumps({"claims": [claim]})

    calls = ClaimCalls(Reviewer())
    coverage = check_coverage(calls, observation, {}, policies)
    initial = "notes-coverage-2024"
    if stop is None:
        assert generated == [initial, f"{initial}-confirm"]
        assert len(calls.records[initial]["budget_attempts"]) == 3
        assert coverage.links[WHOLE]["scope_source"] == "8:20"
        assert coverage.links[WHOLE]["policy_source"] == "8:80"
        assert not coverage.missing
    else:
        assert generated == ([initial] if stop == "confirmation" else [])
        assert coverage.missing == ["consolidated revenue"]
        receipt = coverage.record()["review_stop"]
        assert receipt["stage"] == (f"{initial}-confirm" if stop == "confirmation" else initial)
        if stop == "tokenizer":
            assert receipt["reason"] == "reviewer_unavailable"
        else:
            assert receipt == {"reason": "review_budget_exceeded", "stage": receipt["stage"],
                               "prompt_tokens": 851, "output_tokens": 650, "context_tokens": 1500}


def test_wide_recognition_partition_reserves_a_bounded_reply_for_all_streams():
    from frag.annual_note_claims import NoteSource

    streams = {f"custom:Product{chr(65 + index)}Member": {"label": f"Item{chr(65 + index)}"}
               for index in range(16)}
    scope_and_policy = ", ".join(row["label"] for row in streams.values()) + " are recognized on delivery."
    policies = {"8:20": NoteSource(scope_and_policy, {"start": {"line": 8, "character": 20}})}

    class Reviewer(RecognitionReviewer):
        def prompt_budget(self, payload):
            return PromptBudget(200, payload["max_tokens"], 2_000)

        def __call__(self, stage, payload):
            if stage.endswith("-confirm"):
                assert payload["max_tokens"] == 650
                return json.dumps({"claims": [{"stream": key} for key in streams]})
            assert payload["max_tokens"] >= 1_280
            return json.dumps({"claims": [
                {"stream": key, "scope_source": "8:20", "policy_source": "8:20"} for key in streams
            ]})

    observation = {"reporting_period": {"fiscal_year": 2024}}
    coverage = check_coverage(ClaimCalls(Reviewer()), observation, streams, policies)
    assert coverage.links.keys() == streams.keys()


def test_local_token_budget_uses_the_chat_payload_and_effective_slot_context(monkeypatch):
    from frag import local_model

    calls = []

    def exchange(path, payload=None, *, port):
        calls.append((path, payload, port))
        return {
            "/props": {"build_info": local_model.RUNTIME_FINGERPRINT, "total_slots": 2,
                       "default_generation_settings": {"n_ctx": 4050}},
            "/apply-template": {"prompt": "<chat>content<assistant>"},
            "/tokenize": {"tokens": [100, 200, 300]},
        }[path]

    monkeypatch.setenv("FRAG_QUESTION_MODEL_ALIAS", "budget-reviewer")
    monkeypatch.setenv("FRAG_QUESTION_MODEL_PORT", "18211")
    monkeypatch.setattr(local_model, "_request_json", exchange)
    payload = {"messages": [{"role": "user", "content": "content"}], "max_tokens": 650,
               "response_format": {"type": "json_object"}}

    assert RecognitionReviewer().prompt_budget(payload) == PromptBudget(3, 650, 4050)
    assert calls == [
        ("/props", None, 18211),
        ("/apply-template", payload | {"model": "budget-reviewer"}, 18211),
        ("/tokenize", {"content": "<chat>content<assistant>", "add_special": True, "parse_special": True}, 18211),
    ]


def test_recovery_opens_the_neighboring_restaurant_policy_once(cava_original):
    baseline = retained_case(2024)
    fact = baseline["lookup"]["fact"]
    statement = fact["locators"]["value"]["table"]
    original = _sources(cava_original, statement)
    packaged_ref = next(ref for ref, source in original.items()
                        if source.text.startswith("CPG revenue associated with dips, spreads, and dressings"))
    decisions = [{"topic": "revenue_recognition", "status": "supported", "sources": [packaged_ref],
                  "locators": [original[packaged_ref].locator]}]
    recovery_stages = []
    calls = ClaimCalls(cava_reviewer(True, recovery_stages))
    coverage, _ = _check_recognition_coverage(cava_original, calls, fact,
                                               _targeted_discovery(cava_original, statement), decisions)
    assert recovery_stages == ["notes-coverage-2024-recovery"]
    assert set(coverage.links) == {RESTAURANT, PACKAGED}
    assert coverage.links[RESTAURANT]["policy_source"] != packaged_ref


@pytest.mark.parametrize("failure", [None, "invalid", "unavailable"])
def test_focused_recognition_search_can_exhaust_or_stop_with_partial_support(cava_original, failure):
    fact = retained_case(2024)["lookup"]["fact"]
    statement = fact["locators"]["value"]["table"]
    original = _sources(cava_original, statement)
    packaged_ref = next(ref for ref, source in original.items()
                        if source.text.startswith("CPG revenue associated with dips, spreads, and dressings"))
    decisions = [{"topic": "revenue_recognition", "status": "supported", "sources": [packaged_ref],
                  "locators": [original[packaged_ref].locator]}]
    stages = []
    reviewer = cava_reviewer(True, [])

    def model(stage, payload):
        stages.append(stage)
        if stage == "notes-coverage-2024-recovery":
            if failure == "unavailable":
                raise ModelUnavailable
            if failure == "invalid":
                return json.dumps({"claims": [{"stream": "unknown"}]})
            return json.dumps({"claims": []})
        return reviewer(stage, payload)

    coverage, _ = _check_recognition_coverage(
        cava_original, ClaimCalls(model), fact, _targeted_discovery(cava_original, statement), decisions,
    )
    assert stages.count("notes-coverage-2024-recovery") == 1
    assert set(coverage.links) == {PACKAGED}
    if failure is None:
        assert coverage.review_stop is None
    else:
        assert stages[-1] == "notes-coverage-2024-recovery"
        assert coverage.review_stop == {
            "stage": stages[-1], "reason": "invalid_reply" if failure == "invalid" else "reviewer_unavailable",
        }


def test_reviewer_cannot_assign_one_streams_policy_to_another_stream():
    from frag.annual_note_claims import NoteSource

    observation = {"reporting_period": {"fiscal_year": 2024}}
    streams = {RESTAURANT: {"label": "Restaurant revenue"}, PACKAGED: {"label": "CPG revenue and other"}}
    location = {"start": {"line": 8, "character": 20}}

    def reviewer(stage, payload):
        evidence = json.loads(payload["messages"][1]["content"])
        if stage.endswith("-confirm"):
            return json.dumps({"claims": [{"stream": key} for key in evidence["mappings"]]})
        return json.dumps({"claims": [{"stream": key, "scope_source": "8:20", "policy_source": "8:20"}
                                      for key in streams]})

    partial = {"8:20": NoteSource("CPG revenue is recognized on delivery.", location)}
    assert check_coverage(ClaimCalls(reviewer), observation, streams, partial).missing == ["Restaurant revenue"]
    shared = {"8:20": NoteSource("Restaurant and CPG revenue are recognized when control transfers.", location)}
    assert check_coverage(ClaimCalls(reviewer), observation, streams, shared).missing == []


@pytest.mark.parametrize("mode", ["complete", "partial", "budget", "unavailable", "legacy_partial", "legacy_verified"])
def test_ask_checks_fresh_and_saved_filing_and_reopens_original_citations(tmp_path, monkeypatch, cava_bytes, mode):
    baseline = retained_case(2024)
    fact = baseline["lookup"]["fact"]
    question = "What was CAVA revenue in FY2024?"
    extraction_calls = []
    store = SourceStore(tmp_path / "store")
    metadata = SourceMetadata(company=fact["company"], form="10-K")
    complete = mode not in ("partial", "budget", "unavailable")
    coverage_calls = []
    review = cava_reviewer(complete, [])

    class Reviewer(RecognitionReviewer):
        def prompt_budget(self, payload):
            if mode == "unavailable":
                raise ModelUnavailable
            return PromptBudget(8000 if mode == "budget" else 800, payload["max_tokens"], 8192)

        def __call__(self, stage, payload):
            if stage.startswith("notes-coverage-"):
                coverage_calls.append(stage)
                assert mode not in ("budget", "unavailable", "legacy_verified")
            return review(stage, payload)

    def extract(inventory, source, model, *, note_year, require_recognition_coverage, **options):
        # Replay the accepted upstream observation and execute real disclosure verification.
        assert require_recognition_coverage and note_year == 2024
        extraction_calls.append(source["source_id"])
        evidence, recorded = interpret_notes(inventory, {"facts": [fact]}, model, note_year,
                                             require_recognition_coverage=require_recognition_coverage)
        return {"observations": evidence["facts"], "diagnostics": [],
                "parser_version": fact["parser_version"], "evidence_version": fact["evidence_version"],
                "unresolved_requirements": evidence["unresolved_requirements"],
                "period_interpretation": baseline["period_interpretation"], "statement_periods": baseline["statement_periods"],
                "notes_interpretation": recorded}

    def acquire(open_store, issuer, fiscal_year, **options):
        assert issuer == "CAVA" and fiscal_year == 2024
        if extraction_calls:
            return open_store.inspect(extraction_calls[0])
        return open_store.ingest_bytes(cava_bytes, provenance="local_original", metadata=metadata)

    monkeypatch.setattr("frag.annual_statement_claims.interpret_statement", extract)
    monkeypatch.setattr("frag.web.acquire_annual_filing", acquire)
    intent = lambda _: json.dumps({"operation": "lookup", "issuer": "CAVA", "years": [2024],
                                  "equal_length": False, "clarification": None})
    if mode.startswith("legacy_"):
        legacy = SourceStore(store.root, recognition_model=cava_reviewer(mode == "legacy_verified", []),
                             recognition_model_id="test-review")
        source = legacy.ingest_bytes(cava_bytes, provenance="local_original", metadata=metadata)
        saved = legacy.prepare_recognition_lookup(source, 2024)
        assert saved["facts"][0]["status"] == ("verified" if mode == "legacy_verified" else "provisional")
    app = create_app(store, tmp_path, intent_model=intent, recognition_model=Reviewer(), recognition_model_id="test-review")
    client = app.test_client()
    answers = []
    for _ in range(2):
        response = client.post("/api/collection/lookup", json={"question": question, "trace": "completed"},
                               headers={"X-Frag-Ask": "1"})
        assert response.status_code == 200
        answer = response.get_json()
        events = answer.pop("explorer_trace")["events"]
        retrieval, = (event["stage"]["output"] for event in events
                      if event["type"] == "stage-finish" and event["stage"]["kind"] == "retrieve_evidence")
        review_record, = retrieval["disclosure_evidence"]["observation_reviews"]
        assert review_record["source_id"] == fact["source_id"]
        assert review_record["fact_id"] == fact["fact_id"]
        assert review_record["candidates_considered"]
        assert bool(review_record["verified_applicable_notes"]) == complete
        assert review_record["applicability"] == ("verified" if complete else "unresolved")
        assert answer["status"] == ("answered" if complete else "evidence_unavailable")
        if complete:
            assert answer["fact"]["normalized_amount"] == fact["normalized_amount"]
        elif mode == "partial":
            assert "Restaurant revenue" in answer["message"]
        elif mode == "budget":
            assert "required evidence and response allowance exceed" in answer["message"]
            assert answer["recognition_review_stop"]["reason"] == "review_budget_exceeded"
        else:
            assert "tokenizer is unavailable" in answer["message"]
            assert answer["recognition_review_stop"]["reason"] == "reviewer_unavailable"
        assert answer["citations"]
        for citation in answer["citations"]:
            assert client.get(citation["href"]).status_code == 200
        answers.append(answer)
    assert len(extraction_calls) == (2 if mode in ("legacy_partial", "budget", "unavailable") else 1)
    assert bool(coverage_calls) is (mode not in ("legacy_verified", "budget", "unavailable"))
    assert answers[0]["citations"] == answers[1]["citations"]


@pytest.mark.parametrize("mixed_result", ["complete", "partial", "unavailable", "timeout", "invalid"])
def test_review_streams_groups_original_scope_and_independently_reviews_mixed_timing(mixed_result):
    from time import perf_counter

    from frag.recognition_coverage import review_streams
    from frag.trace import QuestionTrace

    # Synthetic original rows and accounting policies.
    streams = {
        key: {"label": label, "label_locator": {"line": line, "character": 1}}
        for line, (key, label) in enumerate((
            ("standard", "Standard"), ("custom", "Custom"), ("systems", "Integrated systems"), ("other", "Other"),
            ("individual", "Individual service"),
        ), 10)
    }
    originals = {
        ref: NoteSource(sentence, {"start": {"line": line, "character": 1}})
        for line, ref, sentence in (
            (1, "1:1", "For Standard and Custom, we recognize a sale when the product ships."),
            (2, "2:1", "For Integrated systems, we recognize a sale when the equipment ships."),
            (3, "3:1", "Installed Integrated systems revenue is recognized over time."),
            (4, "4:1", "Individual service revenue is recognized when completed."),
            (10, "10:1", "Standard"), (11, "11:1", "Custom"),
            (12, "12:1", "Integrated systems"), (13, "13:1", "Other"), (14, "14:1", "Individual service"),
        )
    }
    policies = {ref: originals[ref] for ref in ("1:1", "2:1", "3:1", "4:1")}
    events = []
    trace = QuestionTrace(events.append, perf_counter, question="Synthetic FY2024 revenue", scope="collection",
                          mode="auto")

    def reviewer(stage, payload):
        evidence = json.loads(payload["messages"][1]["content"])
        if "scoped-timing" in stage and set(evidence["streams"]) == {"individual"}:
            if stage.endswith("-confirm"):
                # A duplicate quote offers one timing clause. The reviewer still checks its scope.
                assert len(evidence["timing_clauses"]) == 1
                return '{"claims":[{"stream":"individual"}]}'
            clause = next(key for key, quote in evidence["timing_clauses"].items() if quote["source"] == "4:1")
            return json.dumps({"claims": [{"stream": "individual", "scope_source": "14:1",
                                           "policy_quote": clause, "additional_timing": clause}]})
        if "scoped-timing" in stage:
            assert set(evidence["streams"]) == {"systems"}
            if stage.endswith("-confirm"):
                return '{"claims":[{"stream":"systems"}]}'
            if mixed_result == "unavailable":
                raise ModelUnavailable()
            if mixed_result == "timeout":
                raise TimeoutError()
            if mixed_result == "invalid":
                return "{}"
            assert evidence["distinct_original_timing_sources"] == ["2:1", "3:1"]
            clauses = {quote["source"]: key for key, quote in evidence["timing_clauses"].items()}
            claim = {"stream": "systems", "scope_source": "2:1",
                     "policy_quote": clauses["2:1"], "additional_timing": (
                         clauses["3:1"] if mixed_result == "complete" else "none"
                     )}
            return json.dumps({"claims": [claim]})
        if "-recovery" in stage:
            return '{"claims":[]}'
        mappings = {"standard": "1:1", "custom": "1:1", "systems": "2:1"}
        claims = [{"stream": key} if stage.endswith("-confirm")
                  else {"stream": key, "scope_source": ref, "policy_source": ref}
                  for key, ref in mappings.items()]
        return json.dumps({"claims": claims})

    coverage = review_streams(
        ClaimCalls(reviewer), {"reporting_period": {"fiscal_year": 2024}}, streams, policies,
        original_sources=originals, product_class=None, metric_label="Net sales",
        validate=lambda link: link["policy_source"] in originals, trace=trace, parent_id=None,
    )
    assert [task["streams"] for task in coverage.tasks] == [
        ["Standard", "Custom"], ["Integrated systems"], ["Other"], ["Individual service"],
    ]
    assert coverage.tasks[0]["scope"] == "shared policy"
    assert coverage.tasks[0]["references"] == ["10:1", "11:1", "1:1"]
    assert coverage.tasks[0]["call_stages"] == ["notes-coverage-2024", "notes-coverage-2024-confirm"]
    assert coverage.tasks[1]["references"] == (["12:1", "2:1", "3:1"] if mixed_result == "complete" else ["12:1"])
    assert {"2:1", "3:1"} <= set(coverage.tasks[1]["consulted_references"])
    assert coverage.tasks[2]["references"] == ["13:1"]
    expected_statuses = {
        "complete": ["completed", "completed", "unverified", "completed"],
        "partial": ["completed", "unverified", "unverified", "completed"],
        "unavailable": ["completed", "incomplete", "unverified", "completed"],
        "timeout": ["completed", "incomplete", "unverified", "completed"],
        "invalid": ["completed", "incomplete", "unverified", "completed"],
    }
    assert [task["status"] for task in coverage.tasks] == expected_statuses[mixed_result]
    assert coverage.missing == (["Other"] if mixed_result == "complete" else ["Integrated systems", "Other"])
    if mixed_result == "complete":
        assert coverage.links["systems"]["related_policy_source"] == "3:1"
    assert coverage.links["individual"]["policy_source"] == "4:1"
    assert "related_policy_source" not in coverage.links["individual"]
    assert "reason" not in coverage.tasks[3]
    stages = [event["stage"] for event in events
              if event.get("stage", {}).get("kind") == "discovery_agent_recognition_task"]
    assert [stage["input"]["streams"] for stage in stages if stage["status"] == "running"] == [
        task["streams"] for task in coverage.tasks
    ]
    assert [stage["output"]["status"] for stage in stages if stage["status"] == "finished"] == expected_statuses[mixed_result]


def test_review_streams_uses_one_consolidated_task_and_reopens_shared_original():
    from frag.recognition_coverage import review_streams

    # Synthetic scope with no reconciled original breakdown.
    reference = "1:1"
    source = NoteSource("All revenues are recognized when shipped.", {"start": {"line": 1, "character": 1}})

    def reviewer(stage, payload):
        claim = {"stream": WHOLE}
        assert list(json.loads(payload["messages"][1]["content"])["streams"]) == [WHOLE]
        if not stage.endswith("-confirm"):
            claim |= {"scope_quote": "Q1", "policy_quote": "Q1"}
        return json.dumps({"claims": [claim]})

    validation = []
    coverage = review_streams(
        ClaimCalls(reviewer), {"reporting_period": {"fiscal_year": 2024}}, {}, {reference: source},
        original_sources={reference: source}, product_class=None, metric_label="Net sales",
        validate=lambda link: validation.append(link["policy_source"]) is None,
        trace=None, parent_id=None,
    )
    assert validation == [reference]
    assert not coverage.missing
    task, = coverage.tasks
    assert task["scope"] == "consolidated"
    assert task["status"] == "completed"
    assert len(task["call_stages"]) == 2


@pytest.mark.parametrize("add_third_policy", [False, True])
def test_review_streams_requires_both_timing_clauses_in_one_original_passage(add_third_policy):
    from frag.recognition_coverage import review_streams

    # Synthetic policy with two timing clauses under one source reference.
    streams = {
        "systems": {"label": "Integrated systems", "label_locator": {"line": 2, "character": 1}},
        "standard": {"label": "Standard", "label_locator": {"line": 3, "character": 1}},
    }
    policy = ("For Integrated systems and Standard, a sale is recognized when the equipment ships. "
              "Installed Integrated systems revenue is recognized over time.")
    if add_third_policy:
        policy += " Refurbished Integrated systems revenue is recognized when the equipment ships to the dealer."
    originals = {
        "1:1": NoteSource(policy, {"start": {"line": 1, "character": 1}}),
        "2:1": NoteSource("Integrated systems", {"start": {"line": 2, "character": 1}}),
        "3:1": NoteSource("Standard", {"start": {"line": 3, "character": 1}}),
    }

    def reviewer(stage, payload):
        evidence = json.loads(payload["messages"][1]["content"])
        if "scoped-timing" in stage:
            assert not add_third_policy
            assert set(evidence["streams"]) == {"systems"}
            assert len(evidence["distinct_original_timing_clauses"]) == 2
            if stage.endswith("-confirm"):
                return '{"claims":[{"stream":"systems"}]}'
            claim = {"stream": "systems", "scope_source": "1:1", "policy_quote": "Q1", "additional_timing": "Q2"}
            return json.dumps({"claims": [claim]})
        claims = [{"stream": key} if stage.endswith("-confirm")
                  else {"stream": key, "scope_source": "1:1", "policy_source": "1:1"}
                  for key in streams]
        return json.dumps({"claims": claims})

    coverage = review_streams(
        ClaimCalls(reviewer), {"reporting_period": {"fiscal_year": 2024}}, streams, {"1:1": originals["1:1"]},
        original_sources=originals, product_class=None, metric_label="Net sales",
        validate=lambda _: True, trace=None, parent_id=None,
    )
    systems, standard = coverage.tasks
    assert systems["streams"] == ["Integrated systems"]
    assert standard["streams"] == ["Standard"]
    if add_third_policy:
        assert systems["status"] == "unverified"
        assert "systems" not in coverage.links
        assert "1:1" in systems["consulted_references"]
    else:
        assert systems["status"] == "completed"
        assert coverage.links["systems"]["policy_source"] == coverage.links["systems"]["related_policy_source"]
        assert coverage.links["systems"]["policy_quote"] != coverage.links["systems"]["related_policy_quote"]


def test_shared_policy_requires_one_confirmed_operative_clause():
    from frag.recognition_coverage import _shared_policy

    # Synthetic original paragraph combines two timing rules for separate streams.
    source = NoteSource("Hardware revenue is recognized when shipped. Software revenue is recognized over time.",
                        {"start": {"line": 1, "character": 1}})
    link = {"stream": "hardware", "scope_source": "1:1", "policy_source": "1:1"}
    assert _shared_policy({"label": "Hardware"}, link, {"1:1": source}) is None
