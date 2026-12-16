"""Ask regression against the original Forestar FY2025 10-K from issue #219."""

import gzip
import json
from pathlib import Path
from typing import Any

import pytest

from frag.annual_note_claims import _targeted_discovery
from frag.collection import ask_collection, replay_collection
from frag.filing_acquisition import acquire_annual_filing
from frag.local_model import ModelUnavailable
from frag.lookup import ask_revenue, replay_revenue
from frag.revenue_selection import FilingInventory
from frag.store import SourceMetadata, SourceStore
from frag.web import create_app

QUESTION = "What revenue did Forestar Group Inc. report in FY2025?"
ORIGINAL_HASH = "42b1cb3f22631ce55631bc079f657cafa25fc6b7e81d37aaa84da4c6affbe4c4"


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


def test_forestar_exact_provisional_reaches_native_review_during_model_outage(
    tmp_path: Path, forestar: tuple[SourceStore, dict[str, Any]],
) -> None:
    store, source = forestar
    calls = []
    observations = []

    def unavailable(stage: str, payload: dict[str, Any]) -> str:
        calls.append(stage)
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
        assert options == {"require_recognition_coverage": True, "adjudicate_disclosure_scope": True}
        reviews.append(fiscal_year)
        discovery = _targeted_discovery(inventory, fact["locators"]["value"]["table"])
        note = next(item for item in discovery.passages.values() if "revenue" in item.text.lower())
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
    for citation in answered["citations"]:
        assert client.get(citation["href"]).status_code == 200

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
