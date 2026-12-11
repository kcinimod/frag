"""Exercise the bounded disclosure pilot through the filing-scoped annual lookup."""

import gzip
import importlib
from io import BytesIO
import json
from typing import Any
from zipfile import ZipFile

import pytest

from frag.annual_note_claims import NoteDiscoveryCache
from test_model_periods import EVALUATION, PHASE


@pytest.mark.parametrize("control", ["supported", "conflicting", "invalid_locator", "budget", "missing_context"])
def test_bounded_review_preserves_the_annual_evidence_gate(
    monkeypatch: pytest.MonkeyPatch, control: str,
) -> None:
    pytest.importorskip("langgraph")
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("compare_bounded_disclosure_review")
    lookup = importlib.import_module("compare_annual_gap_recovery")
    replay = importlib.import_module("lookup_model_periods")
    cohort = EVALUATION / "bounded-disclosure-review/baseline.zip"
    case_id = "AVT-2025"
    with ZipFile(cohort) as history, ZipFile(EVALUATION / "custody.zip") as custody:
        existing = json.loads(gzip.decompress(history.read(f"candidate/{case_id}.json.gz")))["case"]
        inputs = custody.read("runner/inputs.zip")
    with ZipFile(BytesIO(inputs)) as archive:
        (source, original, question), = [
            (source, original, question) for source, original, questions in runner.file_inputs(archive)
            for question in questions if question["case_id"] == case_id
        ]
    heading = "71:2414"
    nomination = "71:9306"

    def reply(_: str, stage: str, request: dict[str, Any]) -> str:
        if not stage.startswith("notes-review-graph-"):
            return str(replay.replay_case(existing, stage, request))
        payload = json.loads(request["messages"][1]["content"])
        assert list(payload["nomination"]) == [nomination]
        assert payload["observation"]["normalized_amount"] == "22200754000"
        assert payload["available"].get(heading) == "heading" or heading in payload["opened"]
        claim: dict[str, Any]
        if control == "invalid_locator":
            claim = {"action": "open", "kind": "heading", "locator": "1:1"}
        elif control == "missing_context":
            claim = {"action": "decide", "status": "inapplicable", "reason": "Internal monitoring.",
                     "sources": [nomination]}
        elif not payload["opened"]:
            claim = {"action": "open", "kind": "heading", "locator": heading}
        elif control == "budget":
            second = next(iter(payload["available"]), heading)
            claim = {"action": "open", "kind": "adjacent_paragraph", "locator": second}
        else:
            assert payload["opened"][heading]["text"] == "16. Segment information"
            claim = {"action": "decide", "status": "conflicting" if control == "conflicting" else "inapplicable",
                     "reason": "The segment note describes measurements used for internal decisions.",
                     "sources": [nomination, heading]}
        return json.dumps({"claims": [claim]})

    result = lookup.candidate_lookup(source, original, question, reply, NoteDiscoveryCache(),
                                     lookup.PLANNER_ALIAS, **runner.OPTIONS)
    notes = result["notes_interpretation"]
    review, = notes["bounded_reviews"]
    if control == "supported":
        assert result["lookup"]["fact"]["status"] == "verified"
        assert result["lookup"]["fact"]["normalized_amount"] == "22200754000"
        assert result["lookup"]["answer"]["status"] == "answered"
        assert review["decision"]["status"] == "inapplicable"
        assert review["decision"]["sources"] == [nomination, heading]
        assert review["steps"][0]["returned"][heading]["start"] == {"line": 71, "character": 2414}
    else:
        assert result["lookup"]["fact"]["status"] == "provisional"
        assert "applicable_notes" in result["lookup"]["fact"]["unresolved_requirements"]
        assert result["lookup"]["answer"]["status"] == "evidence_unavailable"
        if control == "budget":
            assert "budget is exhausted" in review["decision"]["reason"]
            assert sum(bool(step.get("returned")) for step in review["steps"]) == 2
        elif control == "invalid_locator":
            assert "invalid original context locator" in review["decision"]["reason"]
            assert "returned" not in review["steps"][0]
        elif control == "missing_context":
            assert "lacks cited original context" in review["decision"]["reason"]
        else:
            assert review["decision"]["status"] == "conflicting"
