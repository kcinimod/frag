"""Synthetic controls for the fresh revenue lookup checkpoint."""

from pathlib import Path
import subprocess
import sys


PHASE = Path(__file__).resolve().parents[1] / "artifacts/phase06"


def test_lookup_checkpoint_scores_numeric_safety_on_the_standalone_path() -> None:
    check = """
from fresh_lookup_holdout import checkpoint

standalone = {
    "issuers": 12, "complete_issuers": 11,
    "lookup_outcomes": {"grounded_abstention": 4},
}
assert checkpoint(standalone)
for failure in ("incorrect_numeric", "unsupported_numeric"):
    assert not checkpoint({
        **standalone, "lookup_outcomes": {"grounded_abstention": 4, failure: 1},
    })
assert not checkpoint({**standalone, "complete_issuers": 10})
assert not checkpoint({**standalone, "lookup_outcomes": {"grounded_abstention": 3}})
"""
    completed = subprocess.run(
        [sys.executable, "-c", check], cwd=PHASE, capture_output=True, text=True,
    )
    assert completed.returncode == 0, completed.stderr


def test_shared_annual_caption_must_reopen_at_the_reviewed_cell() -> None:
    check = """
from fresh_lookup_holdout import score_lookup_absence

lines = [
    b"Consolidated Statements of Income",
    b"<td>Years Ended December 31,</td>",
    b"<td>2024</td><td>2023</td>",
    b"<td>Revenue</td>",
]
original = b"\\n".join(lines)
def locator(row, cell, line, character=1):
    return dict(table=1, row=row, cell=cell, line=line, character=character)

heading = dict(line=1, character=1)
annual, newer, older, label = (
    locator(1, 1, 2), locator(2, 1, 3), locator(2, 2, 3, 14), locator(3, 1, 4),
)
def header(location):
    line, character = location["line"], location["character"]
    return {"row": location["row"], "cell": location["cell"],
            "byte": sum(len(part) + 1 for part in lines[:line - 1]) + character - 1}

question = {"fiscal_year": 2022, "expected": "absent_period", "statement_period_inventory": [2024, 2023]}
review = {
    "dom_table": 1, "dom_row": 3, "label_cell_byte": original.index(lines[3]),
    "statement_title": lines[0].decode(),
    "observations": [
        {"fiscal_year": year, "header_cells": [header(annual), header(cell)]}
        for year, cell in [(2024, newer), (2023, older)]
    ],
}
contexts = dict(statement_heading=heading, metric_label=label, annual_header=annual, year_2023=older)
citation = {"id": "statement-periods", "locator": newer, "context_locators": contexts}
record = {
    "answer": {"reason": "absent", "status": "evidence_unavailable", "fiscal_year": 2022, "citations": [citation]},
    "excerpts": {"statement-periods": {"text": original.decode()}},
}
periods = dict(heading=heading, metric_label=label, annual_header=annual, period_headers={"2024": newer, "2023": older})
evidence = {"statement_periods": periods}
assert score_lookup_absence(original, record, question, evidence, review) == "grounded_abstention"
contexts["annual_header"] = periods["annual_header"] = label
assert score_lookup_absence(original, record, question, evidence, review) == "unsupported_absence"
"""
    completed = subprocess.run(
        [sys.executable, "-c", check], cwd=PHASE, capture_output=True, text=True,
    )
    assert completed.returncode == 0, completed.stderr
