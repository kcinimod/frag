"""Ask regression against the original Forestar FY2025 10-K from issue #219."""

import gzip
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from time import perf_counter
from typing import Any

import pytest

from frag.annual_note_claims import _nominate_consolidation, _targeted_discovery, interpret_notes
from frag.citations import disclosure_span_text
from frag.collection import RecoveryBudget, ask_collection, replay_collection
from frag.filing_acquisition import acquire_annual_filing
from frag.filing_claims import ClaimCalls, position_reference
from frag.local_model import ModelUnavailable
from frag.lookup import ask_revenue, replay_revenue
from frag.revenue_selection import FilingInventory, filing_inventory
from frag.store import (
    ANNUAL_DISCLOSURE_REVIEW_VERSION, CURRENT_DISCOVERY_REVIEW_VERSION, LEGACY_ANNUAL_DISCLOSURE_REVIEW_VERSION,
    EARLY_DISCOVERY_REVIEW_VERSION, PREVIOUS_DISCOVERY_REVIEW_VERSION, PRE_STREAM_REVIEW_VERSION,
    SourceError, SourceMetadata, SourceStore,
    _extraction_cache_version,
)
from frag.trace import QuestionTrace
from frag.web import create_app
from test_opened_absent_periods import preserved_case

QUESTION = "What revenue did Forestar Group Inc. report in FY2025?"
ORIGINAL_HASH = "42b1cb3f22631ce55631bc079f657cafa25fc6b7e81d37aaa84da4c6affbe4c4"
CONSOLIDATION = "8:732537"
CONSOLIDATION_HEADING = "8:732287"
ORIGINAL_SCOPE = "accounts of Forestar Group Inc."
EXACT_BREAKDOWN_STAGE = "notes-review-2025-exact-8:801050"


def _intent(_: dict[str, Any]) -> str:
    return json.dumps({"operation": "lookup", "issuer": "Forestar Group Inc.", "years": [2025],
                       "equal_length": False, "clarification": None})


@pytest.fixture
def forestar(tmp_path: Path) -> tuple[SourceStore, dict[str, Any]]:
    original = gzip.decompress((Path(__file__).parent / "fixtures/for-20250930.htm.gz").read_bytes())
    store = SourceStore(tmp_path / "store")
    source = store.ingest_bytes(original, provenance="local_original", metadata=SourceMetadata(
        company="Forestar Group Inc.", form="10-K",
    ))
    assert source["source_hash"] == ORIGINAL_HASH
    return store, source


def _ask(client: Any) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    response = client.post("/api/collection/lookup", json={"question": QUESTION, "trace": "completed"},
                           headers={"X-Frag-Ask": "1"})
    assert response.status_code == 200
    outcome = response.get_json()
    stages: dict[str, dict[str, Any]] = {}
    for event in outcome.pop("explorer_trace")["events"]:
        if "stage" in event:
            stage = event["stage"]
            stages.setdefault(stage["kind"], {}).update(stage)
    return outcome, stages


@pytest.mark.parametrize(("case", "expected"), [
    ("compatible", "provisional_growth"),
    ("equal_length", "evidence_unavailable"),
    ("conflict", "evidence_unavailable"),
    ("unavailable_comparison", "evidence_unavailable"),
    ("reviewer_declines_pair", "evidence_unavailable"),
])
def test_ask_growth_continues_from_pinned_original_statement_observations(
    forestar: tuple[SourceStore, dict[str, Any]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    case: str, expected: str,
) -> None:
    store, source = forestar
    question = "What was Forestar Group Inc.'s reported consolidated revenue growth from FY2024 to FY2025?"

    def intent(_: dict[str, Any]) -> str:
        return json.dumps({"operation": "growth", "issuer": "Forestar Group Inc.", "years": [2024, 2025],
                           "equal_length": case == "equal_length", "clarification": None})

    def model(stage: str, _: dict[str, Any]) -> str:
        assert stage == "ask-discover-comparable"
        return json.dumps({"claims": [] if case == "reviewer_declines_pair" else ["pair-1"]})

    def prepare(
        current: SourceStore, selected: dict[str, Any], year: int, **_: Any,
    ) -> dict[str, Any]:
        # Isolate the disclosure outcome while retaining actual original cells, dates and citations.
        _, original = current.inspect_with_original(selected["source_id"])
        fact, = [item for item in selected["facts"] if item["reporting_period"]["fiscal_year"] == year]
        assert fact["status"] == "provisional" and fact["unresolved_requirements"] == ["applicable_notes"]
        conflict = year == 2024 and case == "conflict"
        stop = {"reason": "conflict" if conflict else "exhausted",
                "message": "The applicable revenue breakdown is unresolved."}
        checked = fact | {"applicable_notes_gap": stop["message"], "disclosure_stop": stop}
        if case == "unavailable_comparison":
            checked["comparison_notes_unverified"] = True
        discovery = _targeted_discovery(filing_inventory(original), fact["locators"]["value"]["table"])
        note = discovery.opening_notes[0][CONSOLIDATION]
        candidates = [{"id": CONSOLIDATION, "topic": "consolidation", "locator": note.locator}]
        key = current._save_annual_lookup_gap(selected, original, checked, candidates,
                                              provisional_observation=not conflict, disclosure_stop=stop)
        return selected | {"annual_lookup_gap_key": key}

    if case == "compatible":
        # Use a real original locator to exercise the comparison citation receipt independently of recognition.
        _, original = store.inspect_with_original(source["source_id"])
        table = source["facts"][-1]["locators"]["value"]["table"]
        scope = _targeted_discovery(filing_inventory(original), table).opening_notes[0][CONSOLIDATION]
        monkeypatch.setattr(
            "frag.revenue_notes.reported_acquisition_comparison",
            lambda *_: [{"id": "test_original_comparison_context", "locator": scope.locator}],
        )
    monkeypatch.setattr(SourceStore, "prepare_annual_evidence", prepare)
    reviewing = SourceStore(store.root, annual_review_model=model, discovery_agents=True)
    client = create_app(reviewing, tmp_path, intent_model=intent).test_client()
    response = client.post("/api/collection/lookup", json={"question": question},
                           headers={"X-Frag-Ask": "1"})
    assert response.status_code == 200
    answer = response.get_json()
    assert answer["status"] == expected
    assert answer["disclosure_gaps"][0]["message"] == "The applicable revenue breakdown is unresolved."
    if expected == "provisional_growth":
        assert answer["percent"] == {"unit": "percent", "value": "10.14"}
        assert all(fact["status"] == "provisional" for fact in answer["operands"])
        comparison_links = [citation for citation in answer["citations"] if citation["id"] != "revenue"]
        assert {link["id"] for link in comparison_links} == {
            "test_original_comparison_context", f"reviewed-{CONSOLIDATION}",
        }
        for link in comparison_links:
            excerpt = client.get(link["href"])
            assert excerpt.status_code == 200
            assert ORIGINAL_SCOPE in excerpt.get_data(as_text=True)
    else:
        assert answer["percent"] is None
        assert len(answer["observations"]) == (1 if case == "conflict" else 2)
        if case == "conflict":
            assert [issue["code"] for issue in answer["issues"]] == ["missing_fiscal_year"]
        if case == "equal_length":
            assert any("366 days" in issue["detail"] and "365 days" in issue["detail"] for issue in answer["issues"])
    for observation in answer["observations"]:
        citation = client.get(observation["citation"]["href"])
        assert citation.status_code == 200
        assert "1,662.4" in citation.get_data(as_text=True) or "1,509.4" in citation.get_data(as_text=True)
    record: dict[str, Any] = {}
    assert ask_collection(
        reviewing, question, record=record, intent_model=intent,
        acquire=lambda current, issuer, year: acquire_annual_filing(current, issuer, year, None),
    ) == answer
    assert replay_collection(store, record) == answer
    assert store.inspect(source["source_id"]) == source
    if case == "compatible":
        limited = ask_collection(
            reviewing, question, context_limit=2, intent_model=intent,
            acquire=lambda current, issuer, year: acquire_annual_filing(current, issuer, year, None),
        )
        assert limited["status"] == "evidence_unavailable" and limited["percent"] is None
        assert len(limited["observations"]) == 2
        assert any(issue["code"] == "missing_context" for issue in limited["issues"])
        for budget, limit in (
            (RecoveryBudget(max_calls=1), None),
            (RecoveryBudget(max_calls=0), "calls"),
            (RecoveryBudget(max_seconds=0), "time"),
        ):
            bounded_record: dict[str, Any] = {}
            events: list[dict[str, Any]] = []
            trace = QuestionTrace(events.append, perf_counter, question=question, scope="collection", mode="bounded")
            bounded = ask_collection(
                reviewing, question, mode="bounded", budget=budget, record=bounded_record, intent_model=intent,
                acquire=lambda current, issuer, year: acquire_annual_filing(current, issuer, year, None), trace=trace,
            )
            assert bounded.get("budget_limit") == limit
            assert len(bounded["observations"]) == 2
            if limit:
                assert bounded["status"] == "evidence_unavailable" and bounded["percent"] is None
                assert not bounded_record["actions"]
                assert not bounded["issues"]
            else:
                assert bounded["status"] == "provisional_growth" and bounded["percent"] == answer["percent"]
                assert [action["operation"] for action in bounded_record["actions"]] == ["calculate"]
            recovery = next(event["stage"] for event in events
                            if event["type"] == "stage-finish" and event["stage"]["kind"] == "recover_context")
            assert recovery["output"]["calls_used"] == (0 if limit else 1)
            assert recovery["output"]["budget_limit"] == limit
            assert replay_collection(store, bounded_record) == bounded


def _forestar_disclosure_model(stage: str, payload: dict[str, Any], *, complete: bool = True) -> str:
    if stage == "notes-nominate-consolidation-2025":
        return json.dumps({"claims": [CONSOLIDATION]})
    request = json.loads(payload["messages"][1]["content"])
    if stage == "notes-coverage-2025":
        return json.dumps({"claims": [
            {"stream": "consolidated_revenue", "scope_quote": "Q1", "policy_quote": "Q4"},
        ]})
    if stage == "notes-coverage-2025-confirm":
        return json.dumps({"claims": [{"stream": "consolidated_revenue"}]})
    claims = []
    for key, candidate in request["candidates"].items():
        status = "supported" if candidate["topic"] != "revenue_qualification" else "inapplicable"
        if stage == EXACT_BREAKDOWN_STAGE:
            assert key == "8:801050"
            assert {ref for ref in candidate["sources"]} >= {
                "8:794736", "8:797137", "8:799060", "8:801050",
            }
            status = "supported" if complete else "unresolved"
        claims.append({"candidate": key, "status": status, "reason": "Authored scope decision."})
    return json.dumps({"claims": claims})


def test_forestar_ask_reconciles_original_undimensioned_components(
    tmp_path: Path, forestar: tuple[SourceStore, dict[str, Any]],
) -> None:
    store, source = forestar
    client = create_app(store, tmp_path, intent_model=_intent,
                        annual_review_model=_forestar_disclosure_model).test_client()
    answer, stages = _ask(client)
    assert answer["status"] == "answered"
    assert answer["fact"]["normalized_amount"] == "1662400000.0"
    assert answer["fact"]["currency"] == "USD"
    assert answer["fact"]["locators"]["value"]["table"] == 20
    review = stages["annual_disclosure_review"]["output"]
    assert review["status"] == "verified"
    assert EXACT_BREAKDOWN_STAGE in review["call_statuses"]
    note = {citation["id"]: citation for citation in answer["citations"]
            if citation["locator"].get("table") == 25}
    for ref, text in (("8-794736", "1,544.3"), ("8-797137", "\u2014"),
                      ("8-799060", "118.1"), ("8-801050", "1,662.4")):
        citation = note[f"disclosure-{ref}"]
        response = client.get(citation["href"])
        assert response.status_code == 200
        assert text in response.get_data(as_text=True)
    assert store.inspect(source["source_id"])["source_hash"] == ORIGINAL_HASH


@pytest.mark.parametrize(("nomination", "confirm", "expected"), [
    ([], True, "verified"),
    ([], False, "provisional"),
    (["99:999999"], True, "provisional"),
])
def test_exact_whole_company_recognition_can_resolve_a_missing_nomination(
    forestar: tuple[SourceStore, dict[str, Any]], nomination: list[str], confirm: bool, expected: str,
) -> None:
    store, source = forestar
    _, original = store.inspect_with_original(source["source_id"])
    fact = next(item for item in source["facts"] if item["reporting_period"]["fiscal_year"] == 2025)

    def model(stage: str, payload: dict[str, Any]) -> str:
        if stage == "notes-discover-revenue_recognition-2025":
            return json.dumps({"claims": nomination})
        if stage == "notes-discover-revenue_breakdown-2025":
            return '{"claims":["8:801050"]}'
        if stage == "notes-discover-revenue_qualification-2025":
            return '{"claims":[]}'
        if stage == "notes-coverage-2025":
            request = json.loads(payload["messages"][1]["content"])
            quote = next(key for key, item in request["quotations"].items()
                         if item["source"] == "8:736635" and item["text"].startswith("Real estate revenue"))
            return json.dumps({"claims": [
                {"stream": "consolidated_revenue", "scope_quote": quote, "policy_quote": quote},
            ]})
        if stage.startswith("notes-coverage-") and not confirm and stage != "notes-coverage-2025":
            return '{"claims":[]}'
        return _forestar_disclosure_model(stage, payload)

    result, receipt = interpret_notes(
        filing_inventory(original), {"facts": [fact]}, model, 2025, discovery_agents=True,
        require_recognition_coverage=True, allow_undimensioned_breakdown=True,
    )
    updated, = result["facts"]
    assert updated["status"] == expected, (updated.get("applicable_notes_gap"), updated["recognition_coverage"])
    review = receipt["outcomes"][fact["fact_id"]]
    assert "notes-coverage-2025-confirm" in receipt["calls"]
    if expected == "verified":
        assert updated["normalized_amount"] == "1662400000.0"
        assert any(note["title"] == "Revenue recognition" for note in updated["applicable_notes"])
    elif nomination:
        assert any("invalid_references" in gap for gap in review["gaps"])
    else:
        assert any("Original revenue recognition discovery found no eligible evidence" in gap for gap in review["gaps"])


@pytest.mark.parametrize("control", ["wrong_period", "untagged_dash", "blank_amount", "duplicate_subtotal",
                                    "trailing_row", "duplicate_concept", "aliased_concept", "rebound_transform",
                                    "rebound_currency", "rebound_inline", "insufficient_precision",
                                    "incomplete_scope"])
def test_forestar_ask_withholds_without_exact_original_breakdown(
    tmp_path: Path, forestar: tuple[SourceStore, dict[str, Any]], control: str,
) -> None:
    store, source = forestar
    if control != "incomplete_scope":
        # Synthetic variants of Note 4. Ingest through the original-file API to exercise the same Ask gate.
        _, original = store.inspect_with_original(source["source_id"])
        template = rb'(<ix:nonFraction\b[^>]*\bid="f-%d"[^>]*>)([^<]*)(</ix:nonFraction>)'
        fact_id = 390 if control in {"untagged_dash", "blank_amount", "duplicate_subtotal", "rebound_transform"} else 393
        match = re.search(template % fact_id, original)
        assert match is not None
        if control in {"duplicate_subtotal", "trailing_row"}:
            row_start = original.rindex(b"<tr ", 0, match.start())
            row_end = original.index(b"</tr>", match.end()) + len(b"</tr>")
            row = original[row_start:row_end]
            if control == "duplicate_subtotal":
                duplicate = row.replace(b"Deferred development lot sales", b"Subtotal").replace(
                    b"ContractWithCustomerLiabilityRevenueRecognized", b"RevenueFromDeferredLotSales",
                )
                assert duplicate != row
                original = original[:row_end] + duplicate + original[row_end:]
            else:
                total = re.search(template % 396, original)
                assert total is not None
                total_end = original.index(b"</tr>", total.end()) + len(b"</tr>")
                original = original[:total_end] + row + original[total_end:]
        else:
            edits = {
                "wrong_period": (b'contextRef="c-1"', b'contextRef="c-8"'),
                "duplicate_concept": (b"OtherRevenueExpenseFromRealEstateOperations",
                                      b"RevenueFromContractWithCustomerIncludingAssessedTax"),
                "aliased_concept": (b"us-gaap:OtherRevenueExpenseFromRealEstateOperations",
                                    b"alias:RevenueFromContractWithCustomerIncludingAssessedTax"),
                "rebound_transform": (b'format="ixt:fixed-zero"',
                                      b'format="ixt:fixed-zero" xmlns:ixt="urn:synthetic:transform"'),
                "rebound_currency": (b'unitRef="usd"', b'unitRef="usd" xmlns:iso4217="urn:synthetic:currency"'),
                "rebound_inline": (b'unitRef="usd"', b'unitRef="usd" xmlns:ix="urn:synthetic:inline"'),
                "insufficient_precision": (b'decimals="-5"', b'decimals="-6"'),
            }
            if control == "untagged_dash":
                replacement = match[2]
            elif control == "blank_amount":
                replacement = b""
            else:
                before, after = edits[control]
                assert before in match[1]
                replacement = match[0].replace(before, after)
            original = original[:match.start()] + replacement + original[match.end():]
            if control == "aliased_concept":
                namespace = b'xmlns:us-gaap="http://fasb.org/us-gaap/2025"'
                assert namespace in original
                original = original.replace(namespace, namespace + b' xmlns:alias="http://fasb.org/us-gaap/2025"', 1)
        store = SourceStore(tmp_path / "synthetic-variant")
        source = store.ingest_bytes(original, provenance="local_original", metadata=SourceMetadata(
            company="Forestar Group Inc.", form="10-K",
        ))
        assert source["source_hash"] != ORIGINAL_HASH

    def model(stage: str, payload: dict[str, Any]) -> str:
        return _forestar_disclosure_model(stage, payload, complete=False)

    reviewer = model if control == "incomplete_scope" else _forestar_disclosure_model
    client = create_app(store, tmp_path, intent_model=_intent, annual_review_model=reviewer).test_client()
    answer, stages = _ask(client)
    assert answer["status"] == "evidence_unavailable"
    assert "fact" not in answer
    review = stages["annual_disclosure_review"]["output"]
    assert review["status"] == "unresolved"
    assert any("reconciliation to the consolidated total" in gap for gap in review["gaps"])
    assert any(stage.startswith("notes-review-2025-exact-") for stage in review["call_statuses"]) == (
        control == "incomplete_scope"
    )
    assert not (store.root / "recognition-coverage.sqlite3").exists()


def test_undimensioned_reconciliation_is_scoped_to_exact_ask_disclosure_review(
    forestar: tuple[SourceStore, dict[str, Any]],
) -> None:
    store, source = forestar
    fact = next(fact for fact in source["facts"] if fact["reporting_period"]["fiscal_year"] == 2025)
    _, original = store.inspect_with_original(source["source_id"])
    result, review = interpret_notes(
        filing_inventory(original), {"facts": [fact]}, _forestar_disclosure_model, 2025,
        require_recognition_coverage=True, adjudicate_disclosure_scope=True, nominate_consolidation=True,
    )
    assert result["facts"][0]["unresolved_requirements"] == ["applicable_notes"]
    assert EXACT_BREAKDOWN_STAGE not in review["calls"]


@pytest.mark.parametrize(("breakdown_reply", "status", "unclear_scope", "failed_qualification"), [
    (["8:801050"], "nominated", False, False),
    (["8:801050"], "nominated", True, False),
    ([CONSOLIDATION], "invalid_references", False, False),
    ([], "no_evidence", False, False),
    (["8:801050"], "nominated", False, True),
])
def test_runtime_disclosure_agents_reopen_original_nominations(
    forestar: tuple[SourceStore, dict[str, Any]], breakdown_reply: list[str], status: str, unclear_scope: bool,
    failed_qualification: bool,
) -> None:
    store, source = forestar
    fact = next(fact for fact in source["facts"] if fact["reporting_period"]["fiscal_year"] == 2025)
    _, original = store.inspect_with_original(source["source_id"])
    events: list[dict[str, Any]] = []
    trace = QuestionTrace(events.append, perf_counter, question=QUESTION, scope="collection", mode="completed")

    def model(stage: str, payload: dict[str, Any]) -> str:
        if stage.startswith("notes-discover-"):
            passages = json.loads(payload["messages"][1]["content"])["passages"]
            refs = {passage["reference"]: passage["text"] for passage in passages}
            if stage == "notes-discover-revenue_recognition-2025":
                assert any("recognized" in text.casefold() for text in refs.values())
                claims = [next(ref for ref, text in refs.items() if "recognized" in text.casefold())]
            elif stage == "notes-discover-revenue_breakdown-2025":
                assert "8:801050" in refs
                claims = breakdown_reply
            elif failed_qualification:
                return "{}"
            else:
                claims = []
            return json.dumps({"claims": claims})
        reply = _forestar_disclosure_model(stage, payload)
        if unclear_scope and stage == EXACT_BREAKDOWN_STAGE:
            claims = json.loads(reply)["claims"]
            claims[0].update(status="unresolved", reason="The partition scope needs more original evidence.")
            return json.dumps({"claims": claims})
        return reply

    result, review = interpret_notes(
        filing_inventory(original), {"facts": [fact]}, model, 2025, require_recognition_coverage=True,
        adjudicate_disclosure_scope=True, allow_undimensioned_breakdown=True, discovery_agents=True, agent_trace=trace,
    )
    assert review["version"] == "original-note-claims-v7"
    receipt = review["outcomes"][fact["fact_id"]]
    breakdown = receipt["disclosure_agents"]["revenue_breakdown"]
    stages = {stage["kind"]: stage["output"] for event in events if (stage := event.get("stage"))
              and "output" in stage and stage["kind"].startswith("discovery_agent_")}
    assert set(stages) == {f"discovery_agent_{role}" for role in (
        "consolidation", "revenue_recognition", "revenue_breakdown", "revenue_qualification", "recognition_task",
    )}
    assert stages["discovery_agent_recognition_task"]["streams"] == ["consolidated revenue"]
    assert stages["discovery_agent_recognition_task"]["scope"] == "consolidated"
    assert breakdown["status"] == status
    if failed_qualification:
        updated, = result["facts"]
        assert updated["status"] == "provisional"
        assert updated["comparison_notes_unverified"] is True
        assert updated["disclosure_stop"]["reason"] == "review_incomplete"
        assert EXACT_BREAKDOWN_STAGE in review["calls"]
    elif status != "nominated":
        assert result["facts"][0]["status"] == "provisional"
        assert EXACT_BREAKDOWN_STAGE not in review["calls"]
        stop = result["facts"][0]["disclosure_stop"]
        assert receipt["disclosure_stop"] == stop
        if status == "invalid_references":
            assert stop["reason"] == "review_incomplete"
            assert stop["failed_stages"]["notes-discover-revenue_breakdown-2025"] == "invalid_references"
        else:
            assert stop["reason"] == "exhausted"
    elif unclear_scope:
        assert result["facts"][0]["status"] == "provisional"
        assert EXACT_BREAKDOWN_STAGE in review["calls"]
        stop = result["facts"][0]["disclosure_stop"]
        assert stop["reason"] == "exhausted"
        assert {"route": "percentage_breakdown", "stage": "notes-percentage-breakdown-2025", "status": "no_evidence"} in (
            stop["focused_searches"]
        )
    else:
        assert breakdown["references"] == ["8:801050"]
        assert stages["discovery_agent_recognition_task"]["status"] == "completed"
        assert stages["discovery_agent_recognition_task"]["references"] == ["8:736281"]
        assert result["facts"][0]["status"] == "verified"
        assert "disclosure_stop" not in receipt
        assert EXACT_BREAKDOWN_STAGE in review["calls"]


def test_forestar_exact_provisional_reaches_native_review_during_model_outage(
    tmp_path: Path, forestar: tuple[SourceStore, dict[str, Any]],
) -> None:
    store, source = forestar
    calls = []
    observations = []

    def unavailable(stage: str, payload: dict[str, Any]) -> str:
        calls.append(stage)
        if not stage.startswith("notes-nominate-consolidation-"):
            request = json.loads(payload["messages"][1]["content"])
            if observation := request.get("observation"):
                observations.append(observation)
        raise ModelUnavailable

    app = create_app(store, tmp_path, intent_model=_intent, annual_review_model=unavailable)
    for _ in range(2):
        answer, stages = _ask(app.test_client())
        parent = stages["prepare_annual_evidence"]["id"]
        for name in ("annual_parser_observation", "annual_model_observation",
                     "annual_disclosure_review", "annual_disclosure_reuse"):
            assert stages[name]["parent_id"] == parent
        parser = stages["annual_parser_observation"]["output"]
        assert parser["status"] == "provisional"
        assert parser["raw_amount"] == "1,662.4"
        assert parser["normalized_amount"] == "1662400000.0"
        assert parser["currency"] == "USD" and parser["scale"] == 1_000_000
        assert parser["value_locator"]["table"] == 20
        assert stages["annual_model_observation"]["status"] == "skipped"
        assert stages["annual_disclosure_reuse"]["status"] == "skipped"
        review = stages["annual_disclosure_review"]["output"]
        assert review["status"] == "unresolved"
        assert "ModelUnavailable" in review["call_statuses"].values()
        assert answer["status"] == "evidence_unavailable"
        assert "fact" not in answer
        assert all(citation["id"] != "revenue" for citation in answer["citations"])
    assert any(stage.startswith("notes-review-2025-") for stage in calls)
    assert not any(stage.startswith("statement-") for stage in calls)
    assert observations
    for observation in observations:
        assert observation["scope"] == "consolidated"
        assert observation["reporting_period"]["fiscal_year"] == 2025
    assert store.inspect(source["source_id"]) == source


def test_completed_review_reopens_original_citations_and_pins_both_replay_snapshots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forestar: tuple[SourceStore, dict[str, Any]],
) -> None:
    store, source = forestar
    base = next(fact for fact in source["facts"] if fact["reporting_period"]["fiscal_year"] == 2025)
    assert base["status"] == "provisional"
    assert base["unresolved_requirements"] == ["applicable_notes"]
    assert base["normalized_amount"] == "1662400000.0"

    def acquire(current: SourceStore, issuer: str, year: int) -> dict[str, Any]:
        return acquire_annual_filing(current, issuer, year, None)

    cold_record: dict[str, Any] = {}
    cold = ask_collection(store, QUESTION, intent_model=_intent, acquire=acquire, record=cold_record)
    assert cold["status"] == "evidence_unavailable"
    filing_source, original = store.inspect_with_original(source["source_id"])
    filing_record: dict[str, Any] = {}
    filing = ask_revenue(filing_source, "What was revenue in FY2025?", lambda _: "{}",
                         record=filing_record, original=original)
    assert filing["status"] == "evidence_unavailable"
    reviews = []

    def verified_receipt(
        inventory: FilingInventory, evidence: dict[str, Any], model: Any, fiscal_year: int, **options: Any,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        # Isolate the storage and API contracts using a verifier result with an actual original locator.
        fact, = evidence["facts"]
        assert fact == base and fiscal_year == 2025 and inventory.original_sha256 == ORIGINAL_HASH
        assert options == {"require_recognition_coverage": True, "adjudicate_disclosure_scope": True,
                           "nominate_consolidation": True, "allow_undimensioned_breakdown": True, "expand_consolidation": True,
                           "model_led_consolidation": True}
        reviews.append(fiscal_year)
        discovery = _targeted_discovery(inventory, fact["locators"]["value"]["table"])
        note = discovery.opening_notes[0][CONSOLIDATION]
        checked = fact | {"status": "verified", "unresolved_requirements": [], "applicable_notes": [
            {"id": "forestar-original-note", "number": None, "title": "Test verifier receipt",
             "locator": note.locator, "original_element": "start" not in note.locator},
        ]}
        return {"facts": [checked]}, {"calls": {}, "outcomes": {fact["fact_id"]: {
            "gaps": [], "candidates_considered": [],
        }}}

    monkeypatch.setattr("frag.annual_note_claims.interpret_notes", verified_receipt)

    def no_model(stage: str, payload: dict[str, Any]) -> str:
        pytest.fail(f"The warm Ask call reached the model at {stage}.")

    reviewing = SourceStore(store.root, annual_review_model=no_model)
    client = create_app(reviewing, tmp_path, intent_model=_intent).test_client()
    answered, stages = _ask(client)
    assert answered["status"] == "answered"
    assert answered["fact"]["fact_id"] == base["fact_id"]
    assert answered["fact"]["locators"]["value"] == base["locators"]["value"]
    assert stages["annual_disclosure_review"]["output"]["status"] == "verified"
    assert stages["annual_disclosure_reuse"]["status"] == "skipped"
    assert len(answered["citations"]) >= 2
    assert "1,662.4" in client.get(answered["citations"][0]["href"]).get_data(as_text=True)
    excerpts = []
    for citation in answered["citations"]:
        response = client.get(citation["href"])
        assert response.status_code == 200
        excerpts.append(response.get_data(as_text=True))
    assert any(ORIGINAL_SCOPE in excerpt for excerpt in excerpts)

    offline = create_app(store, tmp_path, intent_model=_intent).test_client()
    repeated, stages = _ask(offline)
    assert repeated == answered
    assert stages["annual_disclosure_review"]["status"] == "skipped"
    assert stages["annual_disclosure_reuse"]["output"]["status"] == "verified"
    assert reviews == [2025]
    warm_record: dict[str, Any] = {}
    assert ask_collection(store, QUESTION, intent_model=_intent, acquire=acquire, record=warm_record) == answered
    assert replay_collection(store, warm_record) == answered
    assert replay_collection(store, cold_record) == cold
    filing_source, original = store.inspect_with_original(source["source_id"])
    assert replay_revenue(filing_source, filing_record, original=original) == filing
    legacy_key = store._annual_review_key(base, LEGACY_ANNUAL_DISCLOSURE_REVIEW_VERSION)
    with sqlite3.connect(store.root / "recognition-coverage.sqlite3") as cache:
        cache.execute("UPDATE annual_disclosure_reviews SET review_key = ?", (legacy_key,))
    legacy_record: dict[str, Any] = {}
    legacy = ask_collection(store, QUESTION, intent_model=_intent, acquire=acquire, record=legacy_record)
    assert legacy == answered | {"snapshot_id": legacy["snapshot_id"]}
    assert legacy_record["snapshot"]["sources"][0]["annual_disclosure_review_keys"] == [legacy_key]
    assert replay_collection(store, legacy_record) == legacy


@pytest.mark.parametrize("previous_version", [
    ANNUAL_DISCLOSURE_REVIEW_VERSION, EARLY_DISCOVERY_REVIEW_VERSION, PREVIOUS_DISCOVERY_REVIEW_VERSION,
    PRE_STREAM_REVIEW_VERSION,
])
def test_current_disclosure_review_rechecks_stale_results_and_reopens_saved_citations(
    tmp_path: Path, forestar: tuple[SourceStore, dict[str, Any]], previous_version: str,
) -> None:
    store, source = forestar
    source_id = source["source_id"]
    fact = next(fact for fact in source["facts"] if fact["reporting_period"]["fiscal_year"] == 2025)
    _, original = store.inspect_with_original(source_id)
    inventory = filing_inventory(original)
    discovery = _targeted_discovery(inventory, fact["locators"]["value"]["table"])
    note = discovery.opening_notes[0][CONSOLIDATION]
    locator = note.locator

    def save_review(key: str, title: str, version: str | None = None) -> None:
        checked = fact | {"status": "verified", "unresolved_requirements": [], "applicable_notes": [
            {"id": "saved-policy", "number": None, "title": title,
             "locator": locator, "original_element": "start" not in locator},
        ]}
        saved = {"fact": checked, "review": {
            "outcomes": {fact["fact_id"]: {"candidates_considered": []}},
        }}
        if version:
            saved["review_version"] = version
        with sqlite3.connect(store.root / "recognition-coverage.sqlite3") as cache:
            cache.execute("CREATE TABLE IF NOT EXISTS annual_disclosure_reviews "
                          "(source_id TEXT, review_key TEXT, result TEXT, PRIMARY KEY(source_id, review_key))")
            cache.execute("INSERT INTO annual_disclosure_reviews VALUES (?, ?, ?)",
                          (source_id, key, json.dumps(saved)))

    def acquire(current: SourceStore, issuer: str, year: int) -> dict[str, Any]:
        return acquire_annual_filing(current, issuer, year, None)

    scope_and_coverage = ("annual-disclosure-scope-v2", "revenue-recognition-coverage-v3") if (
        previous_version == PRE_STREAM_REVIEW_VERSION
    ) else ("annual-disclosure-scope-v1", "revenue-recognition-coverage-v2")
    previous_identity = [previous_version, *scope_and_coverage, _extraction_cache_version(), fact]
    old_key = hashlib.sha256(json.dumps(previous_identity, sort_keys=True).encode()).hexdigest()
    save_review(old_key, "Original saved policy", previous_version)
    saved_run: dict[str, Any] = {}
    old = ask_collection(store, QUESTION, intent_model=_intent, acquire=acquire, record=saved_run)
    assert old["status"] == "answered"
    active = SourceStore(store.root, discovery_agents=True)
    active_source = active.with_annual_reviews().inspect(source_id)
    assert "annual_disclosure_review_keys" not in active_source
    assert fact in active_source["facts"]
    current_key = store._annual_review_key(fact, CURRENT_DISCOVERY_REVIEW_VERSION)
    save_review(current_key, "Current reviewed policy", CURRENT_DISCOVERY_REVIEW_VERSION)
    assert active.with_annual_reviews().inspect(source_id)["annual_disclosure_review_keys"] == [current_key]
    assert replay_collection(active, saved_run) == old
    client = create_app(active, tmp_path, intent_model=_intent).test_client()
    for citation in old["citations"]:
        response = client.get(citation["href"])
        assert response.status_code == 200
        assert ORIGINAL_HASH in response.get_data(as_text=True)


@pytest.mark.parametrize("verified_base", [False, True])
def test_pinned_recovered_observation_can_replace_only_unverified_parser_guesses(
    forestar: tuple[SourceStore, dict[str, Any]], monkeypatch: pytest.MonkeyPatch, verified_base: bool,
) -> None:
    store, source = forestar
    source_id = source["source_id"]
    fact = next(fact for fact in source["facts"] if fact["reporting_period"]["fiscal_year"] == 2025)
    checked = fact | {"status": "verified", "unresolved_requirements": []}
    parser_fact = fact | ({"status": "verified", "unresolved_requirements": []} if verified_base else {
        "status": "provisional", "inline_xbrl": None, "unresolved_requirements": ["inline_xbrl_verification"],
    })
    wrong_year = parser_fact | {"reporting_period": fact["reporting_period"] | {"fiscal_year": 2026}}
    original_result = source | {"facts": [parser_fact, wrong_year]}
    key = "recovered-review"
    saved = {"fact": checked, "agent_observation": True, "review_version": CURRENT_DISCOVERY_REVIEW_VERSION,
             "review": {"outcomes": {fact["fact_id"]: {"candidates_considered": []}}}}
    reviewing = store.with_annual_reviews(frozenset({key}))
    monkeypatch.setattr(reviewing, "_saved_annual_reviews", lambda _: {key: json.dumps(saved)})
    result = reviewing._apply_annual_reviews(source_id, original_result, b"")
    if verified_base:
        assert result == original_result
    else:
        assert result["facts"] == [checked]
        assert result["annual_disclosure_review_keys"] == [key]


@pytest.mark.parametrize(("references", "nomination_status", "verify"), [
    ([CONSOLIDATION], "nominated", True),
    ([CONSOLIDATION], "nominated", False),
    ([CONSOLIDATION_HEADING], "nominated", False),
    ([CONSOLIDATION, "99:999999"], "invalid_references", False),
    ([], "no_evidence", False),
])
def test_forestar_consolidation_nomination_via_normal_ask(
    tmp_path: Path, forestar: tuple[SourceStore, dict[str, Any]], references: list[str],
    nomination_status: str, verify: bool,
) -> None:
    store, _ = forestar
    reviewed: set[str] = set()

    def model(stage: str, payload: dict[str, Any]) -> str:
        content = payload["messages"][1]["content"]
        if stage == "notes-nominate-consolidation-2025":
            body, separator, _ = content.partition(f"\nReference: {CONSOLIDATION}</passage>")
            assert separator and ORIGINAL_SCOPE in body.rsplit("<passage>", 1)[1]
            assert "<passage>Basis of Presentation\n" in content
            return json.dumps({"claims": references})
        if stage == "notes-nominate-consolidation-2025-later":
            assert ORIGINAL_SCOPE not in content
            return json.dumps({"claims": []})
        request = json.loads(content)
        claims = []
        for key, candidate in request.get("candidates", {}).items():
            topic = candidate["topic"]
            reviewed.add(topic)
            if topic == "consolidation":
                sources = candidate["sources"]
                paragraph = sources[CONSOLIDATION]["text"]
                assert ORIGINAL_SCOPE in paragraph
                assert paragraph.endswith("the Company's net income equates to comprehensive income.")
                assert list(sources) == [CONSOLIDATION]
                if CONSOLIDATION_HEADING in references:
                    assert candidate["nearby_context"][CONSOLIDATION_HEADING]["text"] == "Basis of Presentation"
                assert any("Summary of Significant Accounting Policies" in item["text"]
                           for item in candidate["nearby_context"].values())
            claims.append({"candidate": key, "status": "supported" if verify and topic == "consolidation"
                           else "inapplicable", "reason": "Test applicability decision."})
        return json.dumps({"claims": claims})

    app = create_app(store, tmp_path, intent_model=_intent, annual_review_model=model)
    answer, stages = _ask(app.test_client())
    review = stages["annual_disclosure_review"]["output"]
    assert review["consolidation_nomination"] == {
        "status": nomination_status, "references": references if nomination_status == "nominated" else [],
        **({"review_references": [CONSOLIDATION]} if CONSOLIDATION_HEADING in references else {}),
    }
    opening, *later = review["consolidation_passes"]
    assert opening["pass"] == "opening" and opening["status"] == nomination_status
    assert opening["verified_references"] == ([CONSOLIDATION] if verify else [])
    if verify:
        assert opening["verification"] == "supported" and later == []
    else:
        fallback, = later
        assert fallback == {"pass": "later", "stage": "notes-nominate-consolidation-2025-later",
                            "status": "no_evidence", "references": [], "verification": "not_reviewed",
                            "verified_references": [], "decisions": [], "reason": (
                                "The opening reference did not pass applicability review."
                                if nomination_status == "nominated" else "The opening pass nominated no usable reference."
                            )}
    by_topic = {item["topic"] for item in review["candidates_considered"]}
    assert {"revenue_recognition", "revenue_breakdown"} <= by_topic <= reviewed
    assert ("consolidation" in reviewed) == (nomination_status == "nominated")
    assert any("Provide original consolidation evidence" in gap for gap in review["gaps"]) == (not verify)
    assert "applicable_notes" in review["unresolved_requirements"]
    assert answer["status"] == "evidence_unavailable"
    assert "fact" not in answer


@pytest.mark.parametrize(("layout", "first_decision"), [
    ("lettered", "supported"), ("lettered", "neighbor_unavailable"), ("untagged", "supported"), ("no_policy", "absent"),
    ("no_policy", "heading_supported"),
    ("late", "absent"), ("late", "inapplicable"),
    ("late", "unresolved"), ("late", "conflicting"), ("late", "original_unavailable"), ("late", "invalid_references"),
])
def test_consolidation_passes_reopen_and_verify_original_spans(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forestar: tuple[SourceStore, dict[str, Any]],
    layout: str, first_decision: str,
) -> None:
    # Synthetic layouts derived from the preserved filing. The statement and breakdown remain intact.
    store, source = forestar
    _, original = store.inspect_with_original(source["source_id"])
    marker = original.find(b"Summary of Significant Accounting Policies</ix:nonNumeric>")
    assert marker != -1
    ambiguous = b"The Company may consolidate some controlled entities, depending on the relevant circumstances."
    if layout == "lettered":
        start = original.rindex(b"Note 1", 0, marker)
        original = original[:start] + original[start:].replace(b"Note 1", b"Note A", 1)
    elif layout == "untagged":
        start = original.rindex(b"Note 1", 0, marker)
        original = original[:start] + original[start:].replace(b"Note 1", b"Policy", 1)
        for concept in (b"BasisOfAccountingPolicyPolicyTextBlock", b"RevenueRecognitionPolicyTextBlock"):
            policy = original.index(b'name="us-gaap:' + concept + b'"', marker)
            start = original.rindex(b"<ix:nonNumeric", marker, policy)
            stop = original.index(b"</ix:nonNumeric>", policy) + len(b"</ix:nonNumeric>")
            original = (
                original[:start] + original[start:stop].replace(b"ix:nonNumeric", b"xx:nonNumeric") + original[stop:]
            )
        assert not filing_inventory(original).document.policy_blocks
    else:
        start = original.index(b"The accompanying consolidated financial statements have been prepared", marker)
        stop = original.index(b"</span>", start)
        paragraph = original[start:stop]
        initial = ambiguous if first_decision in {"unresolved", "conflicting"} else b""
        original = original[:start] + initial.ljust(len(paragraph)) + original[stop:]
        if layout == "late":
            note = original.index(b"Earnings per Share</", original.index(b"Note 8", stop))
            after_heading = original.index(b"</div>", note) + len(b"</div>")
            original = original[:after_heading] + b"<div>" + paragraph + b"</div>" + original[after_heading:]
    store = SourceStore(tmp_path / "synthetic-consolidation")
    source = store.ingest_bytes(original, provenance="local_original", metadata=SourceMetadata(
        company="Forestar Group Inc.", form="10-K",
    ))
    assert source["source_hash"] != ORIGINAL_HASH
    calls: list[str] = []
    nominated: list[str] = []

    if first_decision in {"original_unavailable", "neighbor_unavailable"}:
        def reopen(lines: list[str], locator: dict[str, Any]) -> str:
            if position_reference(locator["start"]) == CONSOLIDATION_HEADING:
                raise SourceError("Test opening span could not be reopened.")
            return disclosure_span_text(lines, locator)

        monkeypatch.setattr("frag.annual_note_claims.disclosure_span_text", reopen)

    def model(stage: str, payload: dict[str, Any]) -> str:
        calls.append(stage)
        content = payload["messages"][1]["content"]
        if stage.startswith("notes-nominate-consolidation-"):
            passages = re.findall(r"<passage>(.*?)\nReference: ([0-9:]+)</passage>", content, re.S)
            assert sum(len(text) for text, _ in passages) <= 6_000
            if layout == "no_policy":
                assert all(ORIGINAL_SCOPE not in text for text, _ in passages)
                if first_decision == "heading_supported" and not stage.endswith("-later"):
                    return json.dumps({"claims": [CONSOLIDATION_HEADING]})
                return json.dumps({"claims": []})
            if layout == "late" and not stage.endswith("-later"):
                assert all(ORIGINAL_SCOPE not in text for text, _ in passages)
                if first_decision == "absent":
                    return json.dumps({"claims": []})
                if first_decision == "invalid_references":
                    return json.dumps({"claims": ["99:999999"]})
                original_text = ("Basis of Presentation" if first_decision in {"inapplicable", "original_unavailable"}
                                 else ambiguous.decode())
                ref, = [ref for text, ref in passages if text.startswith(original_text)]
                return json.dumps({"claims": [ref]})
            ref, = [ref for text, ref in passages if ORIGINAL_SCOPE in text]
            nominated.append(ref)
            return json.dumps({"claims": [ref]})
        result = json.loads(_forestar_disclosure_model(stage, payload))
        if stage.startswith("notes-review-"):
            candidates = json.loads(content)["candidates"]
            for claim in result["claims"]:
                candidate = candidates[claim["candidate"]]
                if candidate["topic"] != "consolidation":
                    continue
                sources = candidate["sources"]
                if first_decision == "heading_supported":
                    assert sources[CONSOLIDATION_HEADING]["text"] == "Basis of Presentation"
                    claim["status"] = "supported"
                elif layout == "late" and "-later-" not in stage:
                    if first_decision == "inapplicable":
                        assert sources[CONSOLIDATION_HEADING]["text"] == "Basis of Presentation"
                    else:
                        assert any(item["text"].startswith(ambiguous.decode()) for item in sources.values())
                    claim["status"] = first_decision
                else:
                    ref, = nominated
                    text = sources[ref]["text"]
                    assert ORIGINAL_SCOPE in text
                    suffix = ("the Company's net income equates to comprehensive income." if layout != "late"
                              else "entities are recognized before income taxes.")
                    assert text.endswith(suffix)
                    heading = {"lettered": "Note A", "untagged": "Policy", "late": "Note 8"}[layout]
                    assert list(sources) == [ref]
                    assert any(item["text"].startswith(heading) for item in candidate["nearby_context"].values())
        return json.dumps(result)

    app = create_app(store, tmp_path, intent_model=_intent, annual_review_model=model)
    client = app.test_client()
    answer, stages = _ask(client)
    review = stages["annual_disclosure_review"]["output"]
    opening, *fallback = review["consolidation_passes"]
    if layout in {"lettered", "untagged"}:
        assert not fallback and opening["verified_references"] == nominated
        assert not any("-later" in stage for stage in calls)
    else:
        assert opening["verification"] == (
            "not_reviewed" if first_decision in {"absent", "invalid_references"} else "unverified"
        )
        opening_status = "inapplicable" if first_decision == "heading_supported" else first_decision
        assert [item["status"] for item in opening["decisions"]] == (
            [] if first_decision in {"absent", "original_unavailable", "invalid_references"} else [opening_status]
        )
        if first_decision == "original_unavailable":
            assert opening["status"] == "original_unavailable" and opening["references"] == [CONSOLIDATION_HEADING]
            assert "The opening consolidation references could not be reopened in the original filing." in review["gaps"]
        if first_decision == "invalid_references":
            assert opening["status"] == "invalid_references" and opening["references"] == []
            assert "The opening consolidation nomination did not complete (invalid_references)." in review["gaps"]
        later, = fallback
        if layout == "no_policy":
            assert later["status"] == "no_evidence"
            assert EXACT_BREAKDOWN_STAGE in review["call_statuses"]
            assert answer["status"] == "evidence_unavailable" and "fact" not in answer
            return
        assert later["verified_references"] == nominated
        nomination_stage = "notes-nominate-consolidation-2025-later"
        review_stage = "notes-review-2025-consolidation-later-1"
        assert calls.count(nomination_stage) == calls.count(review_stage) == 1
        assert calls.index(nomination_stage) < calls.index(review_stage)
    assert EXACT_BREAKDOWN_STAGE in review["call_statuses"]
    if first_decision in {"unresolved", "conflicting", "original_unavailable", "invalid_references"}:
        assert answer["status"] == "evidence_unavailable"
        assert "fact" not in answer
        return
    assert answer["status"] == "answered"
    assert answer["fact"]["normalized_amount"] == "1662400000.0"
    ref, = nominated
    citation = next(item for item in answer["citations"] if item["id"] == f'disclosure-{ref.replace(":", "-")}')
    response = client.get(citation["href"])
    assert response.status_code == 200 and ORIGINAL_SCOPE in response.get_data(as_text=True)
    consolidation = [item for item in answer["citations"] if item["title"] == "Consolidation"]
    if layout in {"lettered", "untagged"} and first_decision == "supported":
        assert consolidation[0] == citation
        _, heading = consolidation
        assert "Basis of Presentation" in client.get(heading["href"]).get_data(as_text=True)
    else:
        assert consolidation == [citation]
    cold_call_count = len(calls)
    warm, warm_stages = _ask(client)
    assert warm == answer and len(calls) == cold_call_count
    assert warm_stages["annual_disclosure_reuse"]["output"]["status"] == "verified"


@pytest.mark.parametrize("second_decision", ["conflicting", "supported"])
def test_ask_reviews_multiple_original_scope_statements_and_withholds_conflict(
    tmp_path: Path, forestar: tuple[SourceStore, dict[str, Any]], second_decision: str,
) -> None:
    preserved_store, source = forestar
    _, original = preserved_store.inspect_with_original(source["source_id"])
    marker = original.index(b"Basis of Presentation</span>")
    following = original.index(b"In October 2017, Forestar became", marker)
    following_end = original.index(b"</span>", following)
    contradictory = "The Company excludes majority-owned subsidiaries from its consolidated financial statements."
    injected = contradictory.encode().ljust(following_end - following)
    synthetic = original[:following] + injected + original[following_end:]
    store = SourceStore(tmp_path / "synthetic-conflicting-scope")
    store.ingest_bytes(synthetic, provenance="local_original", metadata=SourceMetadata(
        company="Forestar Group Inc.", form="10-K",
    ))
    references: list[str] = []

    def model(stage: str, payload: dict[str, Any]) -> str:
        if stage == "notes-nominate-consolidation-2025":
            passages = re.findall(
                r"<passage>(.*?)\nReference: ([0-9:]+)</passage>", payload["messages"][1]["content"], re.S,
            )
            references.extend(ref for text, ref in passages if ORIGINAL_SCOPE in text or text == contradictory)
            assert len(references) == 2 and references[0] == CONSOLIDATION
            return json.dumps({"claims": references})
        reply = json.loads(_forestar_disclosure_model(stage, payload))
        if stage == "notes-review-2025-consolidation-opening-1":
            candidates = json.loads(payload["messages"][1]["content"])["candidates"]
            assert [list(candidate["sources"]) for candidate in candidates.values()] == [[ref] for ref in references]
            for claim in reply["claims"]:
                scope = candidates[claim["candidate"]]["sources"]
                ref, = scope
                if ref == references[1]:
                    assert scope[ref]["text"] == contradictory
                    claim.update(status=second_decision, reason="Authored second scope decision.")
        return json.dumps(reply)

    app = create_app(store, tmp_path, intent_model=_intent, annual_review_model=model)
    answer, stages = _ask(app.test_client())
    review = stages["annual_disclosure_review"]["output"]
    first, = review["consolidation_passes"]
    assert [(item["references"], item["status"]) for item in first["decisions"]] == [
        ([references[0]], "supported"), ([references[1]], second_decision),
    ]
    if second_decision == "supported":
        assert "The independently supported consolidation disclosures were not jointly verified for compatibility." in review["gaps"]
    assert EXACT_BREAKDOWN_STAGE in review["call_statuses"]
    assert answer["status"] == "evidence_unavailable" and "fact" not in answer


def test_nomination_accepts_a_numbered_note_heading_and_policy_in_one_original_span() -> None:
    # Synthetic layout with the note title and substantive text in one parser block.
    paragraph = "Note 1 - Accounting policies. The statements reflect the parent and controlled entities."
    inventory = filing_inventory(f"<table><tr><td>Statement</td></tr></table><div>{paragraph}</div>".encode())
    statement, = inventory.document.visible_tables
    discovery = _targeted_discovery(inventory, statement.number)
    note, = discovery.opening_notes
    ref, = note

    def model(_stage: str, payload: dict[str, Any]) -> str:
        assert f"<passage>{paragraph}\nReference: {ref}</passage>" in payload["messages"][1]["content"]
        return json.dumps({"claims": [ref]})

    candidates, receipt = _nominate_consolidation(
        inventory, ClaimCalls(model), {"reporting_period": {"fiscal_year": 2025}}, discovery,
    )
    candidate, = candidates
    assert candidate.sources[ref].text == paragraph
    assert candidate.sources[ref].locator == note[ref].locator
    assert receipt == {"status": "nominated", "references": [ref]}


def test_buckle_bare_lettered_note_enters_expanded_nomination_pool() -> None:
    original, _, _, _ = preserved_case("BKE-2021")
    inventory = filing_inventory(original)
    discovery = _targeted_discovery(inventory, 14)
    heading_ref, policy_ref = "8:668884", "8:673799"
    heading = "A.SUMMARY OF SIGNIFICANT ACCOUNTING POLICIES"
    policy = ("Principles of Consolidation - The consolidated financial statements include the accounts of "
              "The Buckle, Inc. and its wholly-owned subsidiary. All intercompany accounts and transactions "
              "have been eliminated in consolidation.")
    assert discovery.opening_notes == ()

    def nominate(stage: str, payload: dict[str, Any]) -> str:
        assert stage == "notes-nominate-consolidation-2024"
        content = payload["messages"][1]["content"]
        assert f"<passage>{heading}\nReference: {heading_ref}</passage>" in content
        assert f"<passage>{policy}\nReference: {policy_ref}</passage>" in content
        return json.dumps({"claims": [policy_ref]})

    candidates, receipt = _nominate_consolidation(
        inventory, ClaimCalls(nominate), {"reporting_period": {"fiscal_year": 2024}}, discovery, expanded=True,
    )
    candidate, = candidates
    assert {ref: source.text for ref, source in candidate.sources.items()} == {heading_ref: heading, policy_ref: policy}
    assert receipt == {"status": "nominated", "references": [policy_ref]}


def test_disclosure_review_cannot_clear_an_independent_statement_gap(
    forestar: tuple[SourceStore, dict[str, Any]], monkeypatch: pytest.MonkeyPatch,
) -> None:
    store, source = forestar
    gap = "inline_xbrl_verification"
    facts = [fact | {"unresolved_requirements": ["applicable_notes", gap]}
             if fact["reporting_period"]["fiscal_year"] == 2025 else fact for fact in source["facts"]]
    provisional = source | {"facts": facts}

    def verifier_result(
        inventory: FilingInventory, evidence: dict[str, Any], model: Any, year: int, **options: Any,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        fact, = evidence["facts"]
        assert gap in fact["unresolved_requirements"]
        return {"facts": [fact | {"status": "verified", "unresolved_requirements": []}]}, {}

    monkeypatch.setattr("frag.annual_note_claims.interpret_notes", verifier_result)
    reviewing = SourceStore(store.root, recognition_model=lambda _stage, _payload: '{"claims":[]}')
    assert reviewing.prepare_annual_evidence(provisional, 2025) == provisional
    assert not (store.root / "recognition-coverage.sqlite3").exists()
