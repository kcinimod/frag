import gzip
import json
from pathlib import Path
import subprocess
import sys


def test_autodesk_replay_preserves_provisional_facts_and_withholds_annual_answers(tmp_path: Path) -> None:
    output = tmp_path / "replay.json.gz"
    script = Path(__file__).resolve().parents[1] / "artifacts/phase06/autodesk_notes_replay.py"
    subprocess.run([sys.executable, str(script), str(output)], check=True)
    replay = json.loads(gzip.decompress(output.read_bytes()))

    assert replay["original_sha256"] == "8f8296f88b288b775baf5f8b312d44201ad339f401493eba726e9d5430e98de1"
    assert [check["matching_sections"] for check in replay["note_discovery"]] == [0, 0]
    assert [check["result"] for check in replay["note_discovery"]] == [None, []]
    for check in replay["note_discovery"]:
        heading, = check["heading_checks"]
        assert heading["next_block"]["text"] == "January 31, 2025"
        assert heading["accepted"] is False
    expected = {
        2023: ("5,005", "5005000000", "f-65"),
        2024: ("5,497", "5497000000", "f-64"),
        2025: ("6,131", "6131000000", "f-63"),
    }
    assert replay["lookups"].keys() == {f"ADSK-{year}" for year in expected}
    for year, (displayed, normalized, inline_id) in expected.items():
        case = replay["lookups"][f"ADSK-{year}"]
        fact = case["fact"]
        assert fact["reporting_period"] == {
            "fiscal_year": year, "kind": "annual", "start": f"{year - 1}-02-01", "end": f"{year}-01-31",
        }
        assert fact["inline_xbrl"]["fact_element_id"] == inline_id
        assert (fact["raw_amount"], fact["normalized_amount"]) == (displayed, normalized)
        assert (fact["currency"], fact["scale"], fact["scope"]) == ("USD", 1_000_000, "consolidated")
        assert displayed in case["original_cell"]["excerpt"]
        assert fact["status"] == "provisional"
        assert fact["unresolved_requirements"] == ["applicable_notes"]
        assert fact["applicable_notes"] == []
        assert case["answer"]["status"] == "evidence_unavailable"
        assert case["answer"]["reason"] == "unverified"
        assert case["answer"]["citations"] == []
        assert "value" not in case["answer"]
        assert case["planner_requests"] == []
    for arm in replay["saved_repair"].values():
        assert arm["matched"]
        assert arm["request"]["messages"][1]["content"] == arm["model_input"]
        candidates = json.loads(arm["model_input"])["candidates"]
        assert candidates
        assert all(fact["unresolved_requirements"] == ["applicable_notes"]
                   for fact in arm["retry"]["result"]["observations"])
