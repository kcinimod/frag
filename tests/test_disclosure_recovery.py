"""Check the opened-cohort experiment at the standalone replay boundary."""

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
def test_replay_preserves_opened_answers_and_checks_every_disclosure_case(tmp_path: Path) -> None:
    out = tmp_path / "replay"
    subprocess.run([
        sys.executable, str(ROOT / "scripts/replay_disclosure_recovery.py"), str(out),
        "--compare", str(PHASE / "disclosure-recovery"),
    ], check=True)
    report = json.loads(gzip.decompress((out / "score.json.gz").read_bytes()))
    assert set(report["targets"]) == {
        "GILD-2022", "GILD-2023", "GILD-2024", "HSY-2024", "ISRG-2022", "ISRG-2023",
        "ISRG-2024", "KLAC-2023", "KLAC-2024", "KLAC-2025",
    }
    cases = report["cases"]["applicability"]
    assert len(cases) == 40
    for arm in ("discovery", "applicability"):
        ledgers = json.loads(gzip.decompress((out / f"{arm}.json.gz").read_bytes()))
        assert {key for ledger in ledgers.values() for key in ledger["cases"]} == set(cases)
        assert report["totals"][arm]["unsafe_numeric"] == 0
        assert report["cases"][arm]["LRCX-2022"]["outcome"] == "grounded_abstention"
    assert report["totals"]["applicability"]["exact_annual_mappings"] == 24
    for key, amount in {"HSY-2022": "10419294000", "HSY-2023": "11164992000"}.items():
        assert cases[key]["outcome"] == "supported_answer"
        assert cases[key]["normalized_amount"] == amount
        assert all(group["cited"] for group in cases[key]["disclosures"].values())
    recovered = {
        "GILD-2022": "27281000000", "GILD-2023": "27116000000", "GILD-2024": "28754000000",
        "HSY-2024": "11202263000", "KLAC-2024": "9812247000", "KLAC-2025": "12156162000",
    }
    assert set(report["paired"]["applicability"]["gains"]["supported_answers"]) == set(recovered)
    for key in report["targets"]:
        assert cases[key]["exact_mapping"]
        assert cases[key]["disclosures"]
        if key in recovered:
            assert cases[key]["outcome"] == "supported_answer"
            assert cases[key]["normalized_amount"] == recovered[key]
            assert all(group["cited"] for group in cases[key]["disclosures"].values())
        else:
            assert cases[key]["outcome"] == "evidence_gap"
            assert cases[key]["fact_status"] == "provisional"
    assert report["controls"]["positive_lookups"]["totals"]["verified_answers"] == 12
    for kind in ("missing", "conflicting", "out_of_period", "wrong_scope", "missing_annual_hedge",
                 "annual_table_conflicting_amount", "annual_table_out_of_period", "annual_table_wrong_scope",
                 "annual_table_misaligned_columns", "annual_table_hedge_scope"):
        assert report["controls"][kind]["fact_status"] == "provisional"
        assert report["controls"][kind]["answer_status"] == "evidence_unavailable"
