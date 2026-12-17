"""Test recognition applicability with synthetic accounting-policy excerpts."""

import json
from typing import Any

import pytest

from frag.annual_note_claims import POLICY_REVIEW, NoteCandidate, NoteDiscovery, NoteSource, _targeted_review
from frag.filing_claims import ClaimCalls
from frag.revenue_selection import filing_inventory


@pytest.mark.parametrize("discovery_agents", [True, False])
def test_recognition_applicability_preserves_a_conflict_for_the_same_transactions(discovery_agents: bool) -> None:
    fact = {
        "fact_id": "synthetic-revenue", "company": "Synthetic Issuer", "scope": "consolidated",
        "reporting_period": {"fiscal_year": 2024, "end": "2024-12-31"}, "currency": "USD",
        "normalized_amount": "100", "locators": {"value": {}},
    }
    texts = {
        "1:1": "Sheet product revenue is recognized when shipments leave our warehouses.",
        "2:1": "Warehouse installation contract revenue is recognized over time as work is completed.",
        "3:1": "Sheet product revenue is recognized only on delivery, after shipment, for the same sales.",
    }
    discovery = NoteDiscovery({}, {}, {}, (), (), {}, [], additional_candidates=tuple(
        NoteCandidate("revenue_recognition", {ref: NoteSource(text, {"line": index, "character": 1})})
        for index, (ref, text) in enumerate(texts.items(), 1)
    ))

    def reviewer(stage: str, request: dict[str, Any]) -> str:
        assert stage == "notes-review-2024-1"
        system, user = request["messages"]
        if discovery_agents:
            assert "each candidate's own transaction class" in system["content"]
            assert "same transactions" in system["content"]
            assert "separate coverage review checks the whole stream" in system["content"]
            assert "Never split a single candidate into multiple claims" in system["content"]
            assert "consolidated operating subsidiary context" in system["content"]
        else:
            assert system["content"] == POLICY_REVIEW
        candidates = json.loads(user["content"])["candidates"]
        assert {ref: item["text"] for candidate in candidates.values()
                for ref, item in candidate["sources"].items()} == texts
        return json.dumps({"claims": [
            {"candidate": key, "status": "conflicting" if "3:1" in candidate["sources"] else "supported",
             "reason": "The same sheet sales have contradictory timing." if "3:1" in candidate["sources"]
             else next(iter(candidate["sources"].values()))["text"]}
            for key, candidate in candidates.items()
        ]})

    decisions, gaps, _ = _targeted_review(
        filing_inventory(b"<html></html>"), ClaimCalls(reviewer), fact, discovery,
        agent_receipts={} if discovery_agents else None,
    )

    assert {decision["sources"][0]: decision["status"] for decision in decisions} == {
        "1:1": "supported", "2:1": "supported", "3:1": "conflicting",
    }
    assert gaps == ["The same sheet sales have contradictory timing."]
