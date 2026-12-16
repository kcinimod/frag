from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
import gzip
import json

import pytest

from frag.annual_note_claims import NoteDiscoveryCache, _check_recognition_coverage, _sources, _targeted_discovery, interpret_notes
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
