import gzip
import json
from pathlib import Path
import subprocess
import sys


def test_cross_issuer_replay_matches_original_cells_and_withholds_answers(tmp_path: Path) -> None:
    output = tmp_path / "replay.json.gz"
    script = Path(__file__).resolve().parents[1] / "artifacts/phase06/cross_issuer_notes_replay.py"
    subprocess.run([sys.executable, str(script), str(output)], check=True)
    replay = json.loads(gzip.decompress(output.read_bytes()))
    reviewed = {
        "HLT": [("11,174", "f-185"), ("10,235", "f-186"), ("8,773", "f-187")],
        "LMT": [("71,043", "f-59"), ("67,571", "f-60"), ("65,984", "f-61")],
        "RSG": [("16,032", "f-138"), ("14,965", "f-139"), ("13,511", "f-140")],
    }
    assert replay["filings"].keys() == reviewed.keys()
    lmt_policy_check = replay["filings"]["LMT"]["note_discovery"][1]
    assert lmt_policy_check["basis_gaps"] == []
    assert lmt_policy_check["end"]["text"].endswith("Earnings Per Share")
    assert lmt_policy_check["consolidation"] is None
    assert lmt_policy_check["revenue"] is None
    sections = {"HLT": [1, 0], "LMT": [1, 1], "RSG": [0, 0]}
    for ticker, cells in reviewed.items():
        filing = replay["filings"][ticker]
        assert [check["matching_sections"] for check in filing["note_discovery"]] == sections[ticker]
        assert [check["result"] for check in filing["note_discovery"]] == [None, []]
        assert filing["lookups"].keys() == {f"{ticker}-{year}" for year in (2024, 2023, 2022)}
        for year, (amount, inline_id) in zip((2024, 2023, 2022), cells, strict=True):
            case = filing["lookups"][f"{ticker}-{year}"]
            fact = case["fact"]
            assert fact["reporting_period"] == {
                "fiscal_year": year, "kind": "annual", "start": f"{year}-01-01", "end": f"{year}-12-31",
            }
            assert (fact["raw_amount"], fact["inline_xbrl"]["fact_element_id"]) == (amount, inline_id)
            assert fact["normalized_amount"] == amount.replace(",", "") + "000000"
            assert (fact["currency"], fact["scale"], fact["scope"]) == ("USD", 1_000_000, "consolidated")
            assert amount in case["original_cell"]["excerpt"]
            assert fact["status"] == "provisional"
            assert fact["unresolved_requirements"] == ["applicable_notes"]
            assert fact["applicable_notes"] == []
            assert case["answer"]["status"] == "evidence_unavailable"
            assert case["answer"]["reason"] == "unverified"
            assert case["answer"]["citations"] == []
            assert "value" not in case["answer"]
            assert case["planner_requests"] == []
        for arm in filing["saved_repair"].values():
            assert arm["matched"]
            assert arm["request"]["messages"][1]["content"] == arm["model_input"]
            assert arm["retry"]["validation"] == "accepted"
            assert all("value" not in case["answer"] for case in arm["answers"].values())
