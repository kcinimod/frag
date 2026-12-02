"""Check the public offline experiment against the independently reviewed cases."""

import gzip
import json
from pathlib import Path
import subprocess
import sys


PHASE = Path(__file__).resolve().parents[1] / "artifacts/phase06"


def test_discovery_replay_reopens_reviewed_policies_and_preserves_abstention(tmp_path: Path) -> None:
    output = tmp_path / "experiment.json.gz"
    subprocess.run([sys.executable, str(PHASE / "applicable_note_experiment.py"), str(output)], check=True)
    result = json.loads(gzip.decompress(output.read_bytes()))

    assert len(result["cases"]) == 12
    assert sum(len(case["applicable_groups"]) for case in result["cases"].values()) == 62
    for case in result["cases"].values():
        assert case["baseline"]["covered_groups"] == []
        assert case["candidate"]["covered_groups"] == ["consolidation", "recognition"]
        for arm in ("baseline", "candidate"):
            verdict = case[arm]
            assert verdict["supported_groups"] == []
            assert verdict["exact_observation"] is True
            assert verdict["verified_fact"] is False
            assert verdict["incorrect_or_unsupported_numeric"] is False
            assert verdict["lookup"]["fact"]["unresolved_requirements"] == ["applicable_notes"]
            assert verdict["lookup"]["answer"]["status"] == "evidence_unavailable"
            assert verdict["lookup"]["planner_requests"] == []

    assert result["controls"]["cash_flow_only"]["covered"] is False
    assert result["controls"]["missing"]["candidate_policy_check"]["recognition_candidates"] == 0
    assert result["controls"]["conflicting"]["candidate_policy_check"]["qualified_years"] == [2023]
    for name in ("missing", "conflicting"):
        lookup = result["controls"][name]["lookup"]
        assert "applicable_notes" in lookup["fact"]["unresolved_requirements"]
        assert lookup["answer"]["status"] == "evidence_unavailable"
        assert lookup["planner_requests"] == []
    assert result["controls"]["GOOG"]["candidate_policy_check"]["outcome"] == "policy_checks_passed"
    for name in ("TJX", "ROST", "GOOG"):
        control = result["controls"][name]
        assert control["lookup"]["fact"]["status"] == "verified"
        assert control["lookup"]["answer"]["citations"]
        assert all(control["citation_excerpts"])
    expected = (PHASE / "applicable-note-experiment.json.gz").read_bytes()
    assert gzip.decompress(output.read_bytes()) == gzip.decompress(expected)


def test_expanded_replay_covers_all_reviewed_disclosure_groups(tmp_path: Path) -> None:
    output = tmp_path / "expanded.json.gz"
    subprocess.run([sys.executable, str(PHASE / "expanded_note_discovery.py"), str(output)], check=True)
    payload = gzip.decompress(output.read_bytes())
    result = json.loads(payload)

    assert len(result["cases"]) == 12
    assert sum(len(case["applicable_groups"]) for case in result["cases"].values()) == 62
    for case in result["cases"].values():
        assert case["ordinary"] == []
        assert case["core_only"] == ["consolidation", "recognition"]
        assert case["expanded"] == case["applicable_groups"]
        assert case["missing_ancillary_locations"] == {}
        assert case["supported_applicability"] == []
        assert case["verified_fact"] is False
        assert case["numeric_answer"] is False
    assert "acquisitions" in result["cases"]["HLT-2024"]["expanded"]
    assert "acquisitions" not in result["cases"]["HLT-2023"]["expanded"]
    assert "terran_orbital" in result["cases"]["LMT-2024"]["expanded"]
    assert "terran_orbital" not in result["cases"]["LMT-2023"]["expanded"]
    for year, detail in ((2022, 1684836), (2023, 1615899), (2024, 1528456)):
        locations = result["cases"][f"LMT-{year}"]["reviewed_ancillary_locations"]["disaggregation"]
        assert {site[2] for site in locations} == {1450130, 1512452, detail}
    honors = result["cases"]["HLT-2024"]["reviewed_ancillary_locations"]["honors"]
    assert {site[2] for site in honors} == {1520958, 1574447, 1580370, 1580923}
    rollout = result["cases"]["ADSK-2023"]["reviewed_ancillary_locations"]["transaction_model"]
    assert {site[2] for site in rollout} == {695483, 696239}
    acquisitions = result["cases"]["RSG-2024"]["reviewed_ancillary_locations"]["acquisitions_and_divestitures"]
    assert {site[2] for site in acquisitions} == {1783179, 1823360, 760696}
    assert result["controls"]["cash_flow_reclassification"]["retrieved"] is False
    assert result["controls"]["next_year_acquisition"]["retrieved"] is False
    expected = (PHASE / "expanded-note-discovery.json.gz").read_bytes()
    assert payload == gzip.decompress(expected)
