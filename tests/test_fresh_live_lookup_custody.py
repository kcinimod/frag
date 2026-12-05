"""Synthetic regressions for the held-out statement and archive checks."""

from pathlib import Path
import subprocess
import sys


PHASE = Path(__file__).resolve().parents[1] / "artifacts/phase06"


def test_review_checks_annual_columns_and_rejects_an_unreviewed_period() -> None:
    check = """
from prepare_fresh_live_lookup import OriginalEvidence, verify_fiscal_inventory

source = b'''<table>
<tr><td>December 31, 2024</td></tr>
<tr><td>Revenue in millions</td><td colspan="2">2024</td><td colspan="2">2023</td><td colspan="2">2022</td></tr>
<tr><td>Revenue</td><td>$</td><td>9</td><td>$</td><td>7</td><td>$</td><td>5</td></tr>
</table>'''
observations = [
    {"fiscal_year": year, "dom_cell": cell, "header_cells": [{"row": 2, "cell": header}, {"row": 1, "cell": 1}]}
    for year, cell, header in [(2024, 3, 2), (2023, 5, 3), (2022, 7, 4)]
]
review = {"dom_table": 1, "dom_row": 3, "observations": observations}
assert verify_fiscal_inventory(OriginalEvidence(source), review) == ([2024, 2023, 2022], "printed year labels")

for bad_source, bad_review in [
    (source.replace(b'5</td>', b'5</td><td>$</td><td>3</td>'), review),
    (source.replace(b'2022</td>', b'2022</td><td>2021</td>'), review),
    (source, review | {"observations": [observations[0] | {"dom_cell": 5},
                                        observations[1] | {"dom_cell": 3}, observations[2]]}),
]:
    try:
        verify_fiscal_inventory(OriginalEvidence(bad_source), bad_review)
    except ValueError:
        continue
    raise AssertionError("An incomplete or misaligned annual inventory was accepted.")
"""
    completed = subprocess.run(
        [sys.executable, "-c", check], cwd=PHASE, capture_output=True, text=True,
    )
    assert completed.returncode == 0, completed.stderr


def test_review_rejects_conflicting_statement_units_and_scale() -> None:
    check = """
from prepare_fresh_live_lookup import verify_monetary_scale

assert verify_monetary_scale("In millions, except per share amounts", [1000000] * 3) == 1000000
try:
    verify_monetary_scale("In millions, except per share amounts", [1000000, 1000, 1000000])
except ValueError:
    pass
else:
    raise AssertionError("Accepted a value tagged with a conflicting scale.")
"""
    completed = subprocess.run(
        [sys.executable, "-c", check], cwd=PHASE, capture_output=True, text=True,
    )
    assert completed.returncode == 0, completed.stderr


def test_review_maps_dated_headers_to_the_disclosed_fiscal_years() -> None:
    check = """
from prepare_fresh_live_lookup import OriginalEvidence, verify_fiscal_inventory

source = b'''<table>
<tr><td rowspan="2"></td><td colspan="3">Year ended</td></tr>
<tr><td>February 1,2025</td><td>February 3, 2024</td><td>January 28, 2023</td></tr>
<tr><td>Revenue</td><td>9</td><td>7</td><td>5</td></tr>
</table>'''
observations = [
    {"fiscal_year": year, "end": end, "dom_cell": cell, "header_cells": [{"row": 2, "cell": cell - 1}]}
    for year, end, cell in [(2024, "2025-02-01", 2), (2023, "2024-02-03", 3), (2022, "2023-01-28", 4)]
]
review = {"dom_table": 1, "dom_row": 3, "observations": observations}
assert verify_fiscal_inventory(OriginalEvidence(source), review) == ([2024, 2023, 2022], "printed dates")

try:
    verify_fiscal_inventory(OriginalEvidence(source.replace(b'February 3', b'February 2')), review)
except ValueError:
    pass
else:
    raise AssertionError("Accepted a printed date that disagreed with the reporting interval.")
"""
    completed = subprocess.run(
        [sys.executable, "-c", check], cwd=PHASE, capture_output=True, text=True,
    )
    assert completed.returncode == 0, completed.stderr


def test_runner_archive_rejects_duplicate_members_and_scorer_material() -> None:
    check = """
from io import BytesIO
import warnings
from zipfile import ZipFile
from prepare_fresh_live_lookup import verify_entry_allowlist

allowed = {"manifest.json", "filing/original.htm"}
for extra in ("manifest.json", "review.json"):
    with ZipFile(BytesIO(), "w") as archive:
        for entry in allowed:
            archive.writestr(entry, b"synthetic")
        verify_entry_allowlist(archive, allowed)
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="Duplicate name:")
            archive.writestr(extra, b"synthetic")
        try:
            verify_entry_allowlist(archive, allowed)
        except ValueError:
            continue
        raise AssertionError(f"Accepted runner archive containing {extra}.")
"""
    completed = subprocess.run(
        [sys.executable, "-c", check], cwd=PHASE, capture_output=True, text=True,
    )
    assert completed.returncode == 0, completed.stderr
