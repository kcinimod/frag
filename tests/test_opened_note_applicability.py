"""Exercise applicable disclosures through the standalone offline lookup."""

import gzip
import json
from pathlib import Path
import subprocess
import sys

PHASE = Path(__file__).resolve().parents[1] / "artifacts/phase06"


def test_autodesk_lookup_verifies_as_filed_revenue(tmp_path: Path) -> None:
    output = tmp_path / "autodesk.json.gz"
    subprocess.run([sys.executable, str(PHASE / "opened_note_replay.py"), str(output), "--autodesk"], check=True)
    result = json.loads(gzip.decompress(output.read_bytes()))
    expected = {"ADSK-2023": "5005000000", "ADSK-2024": "5497000000", "ADSK-2025": "6131000000"}
    assert result["cases"].keys() == expected.keys()
    for name, amount in expected.items():
        candidate = result["cases"][name]["candidate"]
        assert candidate["verified_fact"]
        assert candidate["lookup"]["answer"]["fact"]["normalized_amount"] == amount
        assert len(candidate["supported_groups"]) == 6
        assert not candidate["incorrect_or_unsupported_numeric"]
        assert candidate["citation_excerpts"]["revenue"].endswith(
            candidate["lookup"]["fact"]["raw_amount"] + "\n"
        )


def test_opened_cohort_and_controls_replay_offline(tmp_path: Path) -> None:
    output = tmp_path / "cohort.json.gz"
    subprocess.run([sys.executable, str(PHASE / "opened_note_replay.py"), str(output)], check=True)
    result = json.loads(gzip.decompress(output.read_bytes()))
    expected = {
        "ADSK-2023": "5005000000", "ADSK-2024": "5497000000", "ADSK-2025": "6131000000",
        "HLT-2022": "8773000000", "HLT-2023": "10235000000", "HLT-2024": "11174000000",
        "LMT-2022": "65984000000", "LMT-2023": "67571000000", "LMT-2024": "71043000000",
        "RSG-2022": "13511000000", "RSG-2023": "14965000000", "RSG-2024": "16032000000",
    }
    assert result["cases"].keys() == expected.keys()
    assert sum(len(case["applicable_groups"]) for case in result["cases"].values()) == 62
    for case_id, case in result["cases"].items():
        assert case["baseline"]["lookup"]["answer"]["status"] == "evidence_unavailable"
        candidate = case["candidate"]
        assert candidate["covered_groups"] == candidate["supported_groups"] == case["applicable_groups"]
        assert candidate["lookup"]["answer"]["fact"]["normalized_amount"] == expected[case_id]
        assert not candidate["incorrect_or_unsupported_numeric"]

    for name in ("cash_flow_reclassification", "next_year_acquisition"):
        control = result["controls"][name]
        assert control["added_decision"]["status"] == "inapplicable"
        assert control["matches_candidate_answer"]
    for name in ("missing", "missing_ancillary", "conflicting"):
        control = result["controls"][name]
        lookup = control["lookup"]
        assert lookup["fact"]["status"] == "provisional"
        assert lookup["answer"]["status"] == "evidence_unavailable"
        assert lookup["answer"]["reason"] != "absent"
        assert not lookup["planner_requests"]
    assert "recognition evidence" in result["controls"]["missing"]["lookup"]["answer"]["message"]
    assert "hedge evidence" in result["controls"]["missing_ancillary"]["lookup"]["answer"]["message"]
    assert any(decision["topic"] == "basis_qualification" and decision["status"] == "unresolved"
               for decision in result["controls"]["conflicting"]["decisions"])
    for name in ("TJX", "ROST", "GOOG"):
        control = result["controls"][name]
        assert control["candidate_matches_baseline"]
        assert control["lookup"]["answer"]["status"] == "answered"
        assert all(control["citation_excerpts"])
    retained = PHASE / "opened-note-applicability.json.gz"
    assert gzip.decompress(output.read_bytes()) == gzip.decompress(retained.read_bytes())
