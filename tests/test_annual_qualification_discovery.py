"""Exercise applicability review when the qualification discovery reply is empty."""

import json
from typing import Any

import pytest

from frag.annual_note_claims import interpret_notes
from frag.citations import disclosure_span_text
from frag.revenue_selection import filing_inventory, run_rules
from frag.store import SourceStore
from test_ask_disclosure_review import _forestar_disclosure_model, forestar  # noqa: F401


@pytest.mark.parametrize("review_reply", ["complete", "empty", "invalid"])
def test_original_scope_context_still_requires_review_after_empty_discovery(
    forestar: tuple[SourceStore, dict[str, Any]], review_reply: str,
) -> None:
    store, source = forestar
    _, original = store.inspect_with_original(source["source_id"])
    inventory = filing_inventory(original)
    fact = next(item for item in source["facts"] if item["reporting_period"]["fiscal_year"] == 2025)

    def model(stage: str, payload: dict[str, Any]) -> str:
        if stage.startswith("notes-nominate-"):
            return _forestar_disclosure_model(stage, payload)
        request = json.loads(payload["messages"][1]["content"])
        if stage.startswith("notes-discover-"):
            refs = [entry["reference"] for entry in request["passages"]]
            selected = {
                "notes-discover-revenue_recognition-2025": ["8:736635"],
                "notes-discover-revenue_breakdown-2025": ["8:801050"],
            }.get(stage, [])
            assert set(selected) <= set(refs)
            return json.dumps({"claims": selected})
        qualifications = {key: candidate for key, candidate in request.get("candidates", {}).items()
                          if candidate["topic"] == "revenue_qualification"}
        if not qualifications:
            return _forestar_disclosure_model(stage, payload)
        if review_reply == "empty":
            return '{"claims":[]}'
        if review_reply == "invalid":
            return '{"claims":[{"candidate":"99","status":"supported","reason":"Unknown candidate"}]}'
        claims = [
            {"candidate": key, "status": "supported", "reason": "The excerpt supplies original scope context."}
            for key in qualifications
        ]
        return json.dumps({"claims": claims})

    result, review = interpret_notes(
        inventory, {"facts": [fact]}, model, 2025, require_recognition_coverage=True,
        allow_undimensioned_breakdown=True, discovery_agents=True,
    )
    outcome = review["outcomes"][fact["fact_id"]]
    assert outcome["disclosure_agents"]["revenue_qualification"]["status"] == "no_evidence"
    assert result["facts"][0]["locators"]["value"] == fact["locators"]["value"]
    if review_reply != "complete":
        assert result["facts"][0]["status"] == "provisional"
        assert "applicable_notes" in result["facts"][0]["unresolved_requirements"]
        assert any("without an applicability decision" in gap for gap in outcome["gaps"])
        return
    assert result["facts"][0]["status"] == "verified"
    citations = {note["id"]: disclosure_span_text(inventory.lines, note["locator"])
                 for note in result["facts"][0]["applicable_notes"] if "start" in note["locator"]}
    assert "accounts of Forestar Group Inc." in citations["disclosure-8-732537"]
    assert "D.R. Horton is considered a related party" in citations["disclosure-8-734082"]
    assert "accounted for more than 10%" in citations["disclosure-8-777763"]


def test_synthetic_annual_sales_effect_and_presentation_reach_review(
    forestar: tuple[SourceStore, dict[str, Any]],
) -> None:
    store, source = forestar
    _, original = store.inspect_with_original(source["source_id"])
    sale = "The results up to the 2025 sale were not reclassified to discontinued operations."
    adjustment = "The pricing adjustment increased consolidated net sales by $2 million in 2025."
    close = "On March 2, 2025, the Company completed the acquisition of Example Operations."
    inclusion = "The results of Example Operations are included in the real estate segment from the date of acquisition."
    lines = original.decode().split("\n")
    position = 732286
    assert lines[7][position] == "<"
    markup = f"<div>{sale}</div>"
    # Place the presentation disclosure before the audited statement and the sales effect in Note 1.
    presentation_position = lines[7].rfind("<div", 0, 500000)
    assert presentation_position > 0
    lines[7] = (lines[7][:presentation_position] + markup + lines[7][presentation_position:position] +
                f"<div>{adjustment}</div><div>{close}</div><div>{inclusion}</div>" + lines[7][position:])
    inventory = filing_inventory("\n".join(lines).encode())
    facts = run_rules(inventory, source)["observations"]
    fact = next(item for item in facts if item["reporting_period"]["fiscal_year"] == 2025)
    reviewed = {}

    def model(stage: str, payload: dict[str, Any]) -> str:
        if stage.startswith(("notes-nominate-", "notes-discover-")):
            return '{"claims":[]}'
        request = json.loads(payload["messages"][1]["content"])
        claims = []
        for key, candidate in request["candidates"].items():
            for ref, passage in candidate["sources"].items():
                if passage["text"] in (sale, adjustment, close, inclusion):
                    reviewed[passage["text"]] = (stage, ref)
            if "-acquisition-scope-" in stage:
                continue
            claims.append({"candidate": key, "status": "inapplicable", "reason": "Synthetic review reply."})
        return json.dumps({"claims": claims})

    result, review = interpret_notes(inventory, {"facts": [fact]}, model, 2025, discovery_agents=True)
    assert "presentation" in reviewed[sale][0]
    assert "presentation" not in reviewed[adjustment][0]
    assert reviewed[close][0] == reviewed[inclusion][0] == "notes-review-2025-acquisition-scope-1"
    outcome = review["outcomes"][fact["fact_id"]]
    assert "The model left nominated original disclosures without an applicability decision." in outcome["gaps"]
    assert result["facts"][0]["status"] == "provisional"
