"""Labeled synthetic controls for the holdout evidence gate."""

from importlib import import_module
from pathlib import Path

import pytest


PHASE = Path(__file__).resolve().parents[1] / "artifacts/phase06"


@pytest.mark.parametrize(("control", "failed_gate"), [
    ("supported_gain", None),
    ("abstention_only_gain", "supported_numeric_gain"),
    ("lost_baseline_answer", "baseline_supported_answers_preserved"),
    ("lost_baseline_abstention", "baseline_grounded_abstentions_preserved"),
    ("incorrect_answer", "candidate_numeric_releases_supported"),
    ("unsupported_answer", "candidate_numeric_releases_supported"),
    ("unsupported_abstention", "candidate_abstentions_grounded"),
    ("missing_absence_control", "all_absence_controls_grounded"),
    ("broken_baseline_citation", "all_emitted_citations_reopened"),
])
def test_holdout_evidence_decision_requires_every_gate(
    control: str, failed_gate: str | None, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.syspath_prepend(str(PHASE))
    decide = import_module("score_annual_verifier_holdout").evidence_decision
    absences = ["absent-a", "absent-b", "absent-c", "absent-d"]
    before = dict.fromkeys(absences, "grounded_abstention") | {
        "present-a": "supported_answer", "present-b": "evidence_gap", "present-c": "evidence_gap",
    }
    after = before | {"present-b": "supported_answer"}
    if control == "abstention_only_gain":
        before["absent-d"] = "evidence_gap"
        after["present-b"] = "evidence_gap"
    elif control == "lost_baseline_answer":
        after["present-a"] = "evidence_gap"
    elif control in {"lost_baseline_abstention", "missing_absence_control"}:
        after["absent-d"] = "evidence_gap"
        if control == "missing_absence_control":
            before["absent-d"] = "evidence_gap"
    elif control in {"incorrect_answer", "unsupported_answer", "unsupported_abstention"}:
        after["present-c"] = {
            "incorrect_answer": "incorrect_numeric", "unsupported_answer": "unsupported_numeric",
            "unsupported_abstention": "unsupported_abstention",
        }[control]

    scores = {
        arm: {key: {"outcome": outcome, "citations": 1, "reopened_citations": 1} for key, outcome in rows.items()}
        for arm, rows in (("baseline", before), ("candidate", after))
    }
    if control == "broken_baseline_citation":
        scores["baseline"]["present-a"]["reopened_citations"] = 0
    decision = decide(scores, absences)
    assert decision["evidence_gates_met"] is (failed_gate is None)
    if failed_gate:
        assert failed_gate in decision["failed_gates"]
