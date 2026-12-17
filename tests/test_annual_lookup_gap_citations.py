"""Exercise Ask citation custody using controlled reviews of Forestar's original filing."""

import gzip
import json
from pathlib import Path
from typing import Any

import pytest

from frag.annual_note_claims import _targeted_discovery
from frag.collection import ask_collection, replay_collection
from frag.filing_acquisition import validate_acquired_filing
from frag.revenue_selection import FilingInventory
from frag.store import SourceError, SourceMetadata, SourceStore
from frag.web import create_app

QUESTION = "What revenue did Forestar Group Inc. report in FY2025?"
ISSUER = "Forestar Group Inc."


def test_recovered_lookup_gap_reopens_original_evidence_and_replays(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    archive = SourceStore(tmp_path / "store")
    original = gzip.decompress((Path(__file__).parent / "fixtures/for-20250930.htm.gz").read_bytes())
    source = archive.ingest_bytes(original, provenance="local_original",
                                  metadata=SourceMetadata(company=ISSUER, form="10-K"))
    source_id = source["source_id"]
    observation = next(fact for fact in source["facts"] if fact["reporting_period"]["fiscal_year"] == 2025)
    assert observation["normalized_amount"] == "1662400000.0"

    read_extraction = SourceStore._read_extraction

    def without_observation(connection: Any, source_id: str) -> dict[str, Any]:
        extraction = read_extraction(connection, source_id)
        assert extraction is not None
        return extraction | {"facts": [fact for fact in extraction["facts"] if fact != observation]}

    def acquire(current: SourceStore, issuer: str, year: int, **_: Any) -> dict[str, Any]:
        result = validate_acquired_filing(current, source_id, issuer, year)
        assert result is not None
        return result

    def intent_model(_: dict[str, Any]) -> str:
        return json.dumps({"operation": "lookup", "issuer": ISSUER, "years": [2025],
                           "equal_length": False, "clarification": None})

    def offline_model(*_: Any) -> str:
        pytest.fail("The citation and receipt checks should never call a model.")

    store = SourceStore(archive.root, annual_review_model=offline_model, discovery_agents=True)
    monkeypatch.setattr(SourceStore, "_read_extraction", staticmethod(without_observation))

    old_record: dict[str, Any] = {}
    with monkeypatch.context() as historical:
        # Recreate the historical message-only acquisition shape before preserving the evidence.
        historical.setattr(SourceStore, "_prepare_agent_observation", lambda _, selected, *args:
                            selected | {"ask_discovery_gap": "Original disclosure review was incomplete."})
        old_result = ask_collection(store, QUESTION, intent_model=intent_model, acquire=acquire, record=old_record)
    assert old_result["status"] == "evidence_unavailable"
    assert "citations" not in old_result

    monkeypatch.setattr("frag.annual_discovery_agents.discover_annual_observation", lambda *_, **__: observation)

    def incomplete_review(
        inventory: FilingInventory, evidence: dict[str, Any], *_: Any, **__: Any,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        fact, = evidence["facts"]
        discovery = _targeted_discovery(inventory, fact["locators"]["value"]["table"])
        note = discovery.opening_notes[0]["8:732537"]
        candidate = {"id": "8:732537", "topic": "consolidation", "locator": note.locator}
        invalid = {"id": "invalid", "topic": "revenue_breakdown", "locator": {"line": 10_000_000}}
        return {"facts": [fact | {"applicable_notes_gap": "Original disclosure review was incomplete."}]}, {
            "calls": {}, "outcomes": {
                fact["fact_id"]: {"candidates_considered": [candidate, invalid], "gaps": ["Incomplete review"],
                                  "disclosure_stop": {"reason": "review_incomplete",
                                                      "message": "The local disclosure reviewer stopped.",
                                                      "scope_verified": True}},
            },
        }

    monkeypatch.setattr("frag.annual_note_claims.interpret_notes", incomplete_review)
    record: dict[str, Any] = {}
    result = ask_collection(store, QUESTION, intent_model=intent_model, acquire=acquire, record=record)
    assert result["status"] == "provisional"
    assert "fact" not in result
    assert result["provisional_observation"]["status"] == "provisional"
    assert result["provisional_observation"]["normalized_amount"] == "1662400000.0"
    assert result["provisional_observation"]["unresolved_requirements"] == ["applicable_notes"]
    assert result["message"] == "Original disclosure review was incomplete."
    assert result["disclosure_stop"]["reason"] == "review_incomplete"
    assert {citation["id"] for citation in result["citations"]} == {"revenue", "reviewed-8:732537"}
    assert record["snapshot"] == old_record["snapshot"]
    assert record["selected_evidence_ids"] == []

    warm_record: dict[str, Any] = {}
    assert ask_collection(store, QUESTION, intent_model=intent_model, acquire=acquire, record=warm_record) == result
    assert warm_record == record
    assert replay_collection(archive, record) == result
    assert replay_collection(archive, old_record) == old_result

    # Replay a citation-bearing historical receipt as well as the older message-only acquisition.
    save_gap = SourceStore._save_annual_lookup_gap
    with monkeypatch.context() as historical:
        historical.setattr(SourceStore, "_save_annual_lookup_gap", lambda self, *args, **kwargs: save_gap(self, *args))
        historical_record: dict[str, Any] = {}
        historical_result = ask_collection(store, QUESTION, intent_model=intent_model, acquire=acquire,
                                           record=historical_record)
    assert historical_result["status"] == "evidence_unavailable"
    assert "provisional_observation" not in historical_result
    assert replay_collection(archive, historical_record) == historical_result

    monkeypatch.setattr("frag.web.acquire_annual_filing", acquire)
    client = create_app(store, tmp_path, intent_model=intent_model).test_client()
    request = {"question": QUESTION, "trace": "completed"}
    headers = {"X-Frag-Ask": "1"}
    response = client.post("/api/collection/lookup", json=request, headers=headers)
    assert response.status_code == 200
    public_result = response.get_json()
    explorer = public_result.pop("explorer_trace")
    assert public_result == result
    assert explorer["events"][-1]["outcome"] == result

    for citation, expected in zip(result["citations"], ("1,662.4", "accounts of Forestar Group Inc."), strict=True):
        link = citation["href"]
        response = client.get(link)
        assert response.status_code == 200
        assert citation["source_hash"] in response.get_data(as_text=True)
        assert expected in response.get_data(as_text=True)
        assert client.get(link.replace("/2025/", "/2024/")).status_code == 404
        assert client.get(link.rsplit("/", 1)[0] + "/missing").status_code == 404
    assert all(client.get(citation["href"]).status_code == 200 for citation in historical_result["citations"])

    def conflicting_review(*args: Any, **kwargs: Any) -> tuple[dict[str, Any], dict[str, Any]]:
        checked, receipt = incomplete_review(*args, **kwargs)
        receipt["outcomes"][observation["fact_id"]]["disclosure_stop"] = {
            "reason": "conflict", "message": "The original annual scope conflicts with the observation.",
        }
        return checked, receipt

    with monkeypatch.context() as conflicting:
        conflicting.setattr("frag.annual_note_claims.interpret_notes", conflicting_review)
        response = client.post("/api/collection/lookup", json=request, headers=headers)
        assert response.status_code == 200
        assert response.json["status"] == "evidence_unavailable"
        assert response.json["disclosure_stop"]["reason"] == "conflict"
        assert "provisional_observation" not in response.json

    with monkeypatch.context() as unsupported:
        unsupported.setattr("frag.annual_discovery_agents.discover_annual_observation", lambda *_, **__: None)
        response = client.post("/api/collection/lookup", json=request, headers=headers)
        assert response.status_code == 200
        assert response.json["status"] == "evidence_unavailable"
        assert "provisional_observation" not in response.json

    def unverified_scope(*args: Any, **kwargs: Any) -> tuple[dict[str, Any], dict[str, Any]]:
        checked, receipt = incomplete_review(*args, **kwargs)
        receipt["outcomes"][observation["fact_id"]]["disclosure_stop"]["scope_verified"] = False
        return checked, receipt

    with monkeypatch.context() as missing_scope:
        missing_scope.setattr("frag.annual_note_claims.interpret_notes", unverified_scope)
        response = client.post("/api/collection/lookup", json=request, headers=headers)
        assert response.status_code == 200
        assert response.json["status"] == "evidence_unavailable"
        assert "provisional_observation" not in response.json

    record["filing_acquisition"]["annual_lookup_gap_key"] = "0" * 64
    with pytest.raises(SourceError, match="pinned annual lookup gap is unavailable"):
        replay_collection(archive, record)
