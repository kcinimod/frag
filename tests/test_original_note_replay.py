"""Verify original disclosure discovery through the standalone offline replay."""

import gzip
import json
from pathlib import Path
import subprocess
import sys

PHASE = Path(__file__).resolve().parents[1] / "artifacts/phase06"


def test_autodesk_discovers_disclosures_and_answers_from_the_original(tmp_path: Path) -> None:
    output = tmp_path / "autodesk.json.gz"
    subprocess.run([sys.executable, str(PHASE / "original_note_replay.py"), str(output), "--autodesk"], check=True)
    result = json.loads(gzip.decompress(output.read_bytes()))
    expected = {"ADSK-2023": "5005000000", "ADSK-2024": "5497000000", "ADSK-2025": "6131000000"}
    assert result["filings"]["ADSK"]["search_row"] == "T33R10"
    assert result["cases"].keys() == expected.keys()
    for name, amount in expected.items():
        case = result["cases"][name]
        candidate = case["candidate"]
        assert candidate["covered_groups"] == candidate["supported_groups"] == case["applicable_groups"]
        assert len(case["applicable_groups"]) == 6
        assert candidate["lookup"]["answer"]["fact"]["normalized_amount"] == amount
        assert candidate["citation_excerpts"]["revenue"].endswith(candidate["lookup"]["fact"]["raw_amount"] + "\n")
        assert not candidate["incorrect_or_unsupported_numeric"]


def test_original_replay_reproduces_the_opened_cohort_and_controls(tmp_path: Path) -> None:
    output = tmp_path / "cohort.json.gz"
    subprocess.run([sys.executable, str(PHASE / "original_note_replay.py"), str(output)], check=True)
    result = json.loads(gzip.decompress(output.read_bytes()))
    assert {name: filing["search_row"] for name, filing in result["filings"].items()} == {
        "ADSK": "T33R10", "HLT": "T28R12", "LMT": "T28R7", "RSG": "T37R4",
    }
    assert result["totals"] == {
        "reviewed_group_years": 62, "discovered_group_years": 62, "supported_group_years": 62,
        "verified_answers": 12, "incorrect_or_unsupported_numeric": 0,
    }
    for case in result["cases"].values():
        assert case["matches_saved_shortlist"]
        assert case["candidate"]["citation_excerpts"]
        assert not case["candidate"]["gaps"]
    for name in ("cash_flow_reclassification", "next_year_acquisition"):
        control = result["controls"][name]
        assert control["matches_candidate_answer"]
        assert all(decision["status"] == "inapplicable" for decision in control["decisions_by_year"].values())
    for name in ("missing", "missing_ancillary", "missed_ancillary_discovery", "missed_hedge_discovery", "conflicting"):
        control = result["controls"][name]
        assert control["lookup"]["fact"]["status"] == "provisional"
        assert control["lookup"]["answer"]["status"] == "evidence_unavailable"
        assert not control["lookup"]["planner_requests"]
        assert control["gaps"]
    assert "recognition evidence" in result["controls"]["missing"]["lookup"]["answer"]["message"]
    assert "hedge evidence" in result["controls"]["missing_ancillary"]["lookup"]["answer"]["message"]
    assert {decision["topic"] for decision in result["controls"]["missed_ancillary_discovery"]["decisions"]
            if decision["status"] == "unresolved"} == {"acquisition", "sales_model"}
    assert "original hedge table" in result["controls"]["missed_hedge_discovery"]["lookup"]["answer"]["message"]
    assert any(decision["topic"] == "basis_qualification" and decision["status"] == "unresolved"
               for decision in result["controls"]["conflicting"]["decisions"])
    for name in ("TJX", "ROST", "GOOG"):
        assert result["controls"][name]["candidate_matches_baseline"]
    assert result["controls"]["GOOG"]["decisions"]
    assert all(decision["status"] == "supported" for decision in result["controls"]["GOOG"]["decisions"])
    assert gzip.decompress(output.read_bytes()) == gzip.decompress((PHASE / "original-note-replay.json.gz").read_bytes())
