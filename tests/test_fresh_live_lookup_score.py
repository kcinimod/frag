"""Exercise the fresh lookup acceptance gate with synthetic case scores."""

import json
from pathlib import Path
import subprocess
import sys
from typing import Any


PHASE = Path(__file__).resolve().parents[1] / "artifacts/phase06"


def test_acceptance_requires_complete_issuers_and_safe_answers() -> None:
    code = """
import json
from score_fresh_live_lookup import summarize
cases = {}
for issuer in range(12):
    for year in range(3):
        cases[f"{issuer}-{year}"] = {
            "accession": str(issuer), "expected": "present",
            "exact_mapping": issuer < 11, "outcome": "supported_answer" if issuer < 11 else "evidence_gap",
            "table_selected": True, "row_selected": True, "verified_fact": issuer < 11,
            "disclosures": {}, "first_gap": None,
        }
for issuer in range(4):
    cases[f"{issuer}-absent"] = {
        "accession": str(issuer), "expected": "absent_period", "outcome": "grounded_abstention",
        "table_selected": True, "row_selected": True, "verified_fact": False,
        "disclosures": {}, "first_gap": None,
    }
at_threshold = summarize(cases)["passed"]
cases["0-0"]["outcome"] = "unsupported_numeric"
unsafe = summarize(cases)["passed"]
cases["0-0"]["outcome"] = "evidence_gap"
cases["11-0"]["outcome"] = "supported_answer"
fragmented = summarize(cases)["passed"]
print(json.dumps([at_threshold, unsafe, fragmented]))
"""
    result = subprocess.check_output([sys.executable, "-c", code], cwd=PHASE)
    observed: list[Any] = json.loads(result)
    assert observed == [True, False, False]
