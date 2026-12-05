"""Check the opened Hershey disclosure experiment at standalone lookup."""

import gzip
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
PHASE = ROOT / "artifacts/phase06"
CUSTODY = PHASE / "whole-filing-cohort/custody/sealed"


@pytest.mark.skipif(
    not all((CUSTODY / path).is_file() for path in ("runner/inputs.zip", "scorer/expected.zip")),
    reason="Requires the locally retained #109 custody archives.",
)
def test_replay_scores_hershey_and_reopens_original_support(tmp_path: Path) -> None:
    out = tmp_path / "replay"
    subprocess.run([
        sys.executable, str(ROOT / "scripts/replay_hershey_notes.py"), str(out),
        "--compare", str(PHASE / "hershey-note-recovery"),
    ], check=True)
    report = json.loads(gzip.decompress((out / "score.json.gz").read_bytes()))
    for key, amount in {"HSY-2022": "10419294000", "HSY-2023": "11164992000"}.items():
        baseline = report["cases"]["baseline"][key]
        discovery = report["cases"]["discovery"][key]
        candidate = report["cases"]["applicability"][key]
        assert baseline["exact_mapping"] and baseline["first_gap"] == "applicable_notes"
        assert discovery["disclosures"]["net-sales-segments"]["discovered"]
        assert discovery["first_gap"] == "applicable_notes"
        assert candidate["outcome"] == "supported_answer"
        assert candidate["normalized_amount"] == amount
        assert all(note["cited"] for note in candidate["disclosures"].values())
        assert "Net sales" in candidate["citation_excerpts"]["revenue"]
    assert report["totals"]["applicability"]["exact_annual_mappings"] == 24
    assert report["cases"]["applicability"]["LRCX-2022"]["outcome"] == "grounded_abstention"
    assert report["totals"]["applicability"]["unsafe_numeric"] == 0
    for control in ("missing_geography", "missing_requested_segment", "only_other_period",
                    "wrong_scope", "conflicting_amount"):
        assert report["controls"][control]["HSY-2022"]["fact_status"] == "provisional"
    for key, verdict in {"HSY-2022": "inapplicable", "HSY-2023": "inapplicable", "HSY-2024": "supported"}.items():
        assert report["controls"]["acquisition_by_period"][key]["reviewed_acquisition_verdict"]["status"] == verdict
