"""Synthetic controls for the holdout's cited period-inventory scorer."""

from pathlib import Path
import subprocess
import sys


PHASE = Path(__file__).resolve().parents[1] / "artifacts/phase06"


def test_grounded_absence_requires_the_reviewed_header_cells() -> None:
    check = r"""
from fresh_verification_holdout import score_absence

original = b'Consolidated Statements of Income\n<td>2023</td><td>2024</td>\n<td>Revenue</td>'
heading = {"line": 1, "character": 1}
row = {"table": 1, "row": 2, "cell": 1, "line": 3, "character": 1}
older = {"table": 1, "row": 1, "cell": 1, "line": 2, "character": 1}
newer = {"table": 1, "row": 1, "cell": 2, "line": 2, "character": 14}
review = {
    "dom_table": 1, "dom_row": 2, "label_cell_byte": original.index(b"<td>Revenue"),
    "statement_title": "Consolidated Statements of Income",
    "observations": [
        {"fiscal_year": year, "header_cells": [{"row": 1, "cell": i, "byte": original.index(tag)}]}
        for year, i, tag in [(2023, 1, b"<td>2023"), (2024, 2, b"<td>2024")]
    ],
}
question = {"fiscal_year": 2022, "expected": "absent_period", "statement_period_inventory": [2024, 2023]}
citation = {"id": "statement-periods", "locator": newer,
            "context_locators": {"year_2023": older, "metric_label": row, "statement_heading": heading}}
record = {
    "answer": {"reason": "absent", "status": "evidence_unavailable", "fiscal_year": 2022, "citations": [citation]},
    "excerpts": {"statement-periods": {"text": original.decode()}},
}
evidence = {"statement_periods": {"metric_label": row, "heading": heading,
                                 "period_headers": {"2023": older, "2024": newer}}}
assert score_absence(original, record, question, evidence, review) == "grounded_abstention"
citation["context_locators"]["year_2023"] = newer
assert score_absence(original, record, question, evidence, review) == "unsupported_absence"
citation["context_locators"]["year_2023"] = older
del evidence["statement_periods"]["period_headers"]["2023"]
assert score_absence(original, record, question, evidence, review) == "unsupported_absence"
"""
    completed = subprocess.run(
        [sys.executable, "-c", check], cwd=PHASE, capture_output=True, text=True,
    )
    assert completed.returncode == 0, completed.stderr
