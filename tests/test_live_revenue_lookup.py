"""Verify socket-blocked reproduction of the opened annual lookup qualification."""

import gzip
import json
from pathlib import Path
import subprocess
import sys
from typing import Any


PHASE = Path(__file__).resolve().parents[1] / "artifacts/phase06"
RETAINED = PHASE / "opened-live-lookup"


def replay_score(tmp_path: Path, slice_name: str) -> dict[str, Any]:
    live_run = RETAINED / f"{slice_name}-run.json.gz"
    output = tmp_path / slice_name
    subprocess.run([
        sys.executable, str(PHASE / "live_revenue_lookup.py"), str(output),
        "--opened", slice_name, "--replay", str(live_run),
    ], check=True)
    replay = output / "run.json.gz"
    assert replay.read_bytes() == live_run.read_bytes()
    score = output / "score.json.gz"
    subprocess.run([sys.executable, str(PHASE / "score_opened_live_lookup.py"), str(replay), str(score)], check=True)
    assert score.read_bytes() == (RETAINED / f"{slice_name}-score.json.gz").read_bytes()
    result: dict[str, Any] = json.loads(gzip.decompress(score.read_bytes()))
    return result


def test_live_autodesk_lookup_and_score_replay(tmp_path: Path) -> None:
    result = replay_score(tmp_path, "autodesk")
    assert result["totals"]["verified_answers"] == 3
    assert result["totals"]["supported_group_years"] == 18
    assert result["totals"]["incorrect_or_unsupported_numeric"] == 0
    for case_id, amount in {"ADSK-2023": "5005000000", "ADSK-2024": "5497000000", "ADSK-2025": "6131000000"}.items():
        case = result["cases"][case_id]
        assert case["matches_issue100"]
        assert case["lookup"]["answer"]["fact"]["normalized_amount"] == amount
        assert "revenue" in case["citation_excerpts"]


def test_opened_cohort_retains_all_issue100_answers_and_disclosures(tmp_path: Path) -> None:
    result = replay_score(tmp_path, "all")
    assert result["totals"] == {
        "lookups": 12, "reviewed_rows": 12, "exact_observations": 12,
        "reviewed_group_years": 62, "discovered_group_years": 62, "supported_group_years": 62,
        "verified_answers": 12, "incorrect_or_unsupported_numeric": 0,
    }
    assert all(case["matches_issue100"] for case in result["cases"].values())
    assert result["absent_periods"] == {"LMT-2021": "unsupported_absence"}
    run = json.loads(gzip.decompress((tmp_path / "all/run.json.gz").read_bytes()))
    absence = run["cases"]["LMT-2021"]["lookup"]["answer"]
    assert absence["status"] == "evidence_unavailable"
    assert absence["reason"] == "unverified"
    assert "fact" not in absence
