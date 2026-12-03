"""Exercise original-cell extraction with explicitly synthetic statement HTML."""

import json
from pathlib import Path
import subprocess
import sys
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHECK = """
import json
import sys
sys.path.insert(0, 'artifacts/phase06')
from frag.revenue_selection import filing_inventory
from question_driven_search import open_evidence

inventory = filing_inventory(sys.stdin.buffer.read())
evidence, gap = open_evidence(inventory, "T1R5", 2023, {
    "statement": "earnings", "concepts": ["us-gaap:Revenues"],
})
print(json.dumps({"evidence": evidence, "gap": gap}))
"""


def synthetic_statement() -> str:
    return """<!doctype html>
<ix:nonNumeric name="dei:EntityRegistrantName">Example Corporation</ix:nonNumeric>
<ix:nonNumeric name="dei:EntityCentralIndexKey">0000000123</ix:nonNumeric>
<ix:nonNumeric name="dei:DocumentPeriodEndDate">2024-02-03</ix:nonNumeric>
<ix:nonNumeric name="dei:DocumentFiscalYearFocus" contextRef="current">2023</ix:nonNumeric>
<xbrli:context id="current"><xbrli:entity>
<xbrli:identifier scheme="http://www.sec.gov/CIK">0000000123</xbrli:identifier>
</xbrli:entity><xbrli:period><xbrli:startDate>2023-01-29</xbrli:startDate>
<xbrli:endDate>2024-02-03</xbrli:endDate></xbrli:period></xbrli:context>
<xbrli:context id="prior"><xbrli:entity>
<xbrli:identifier scheme="http://www.sec.gov/CIK">0000000123</xbrli:identifier>
</xbrli:entity><xbrli:period><xbrli:startDate>2022-01-30</xbrli:startDate>
<xbrli:endDate>2023-01-28</xbrli:endDate></xbrli:period></xbrli:context>
<xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>
<h2>Consolidated Statements of Income</h2>
<table>
<tr><td></td><td colspan="2">Fiscal Years Ending</td></tr>
<tr><td></td><td>February 3,</td><td>January 28,</td></tr>
<tr><td></td><td>2024</td><td>2023</td></tr>
<tr><td>(In millions)</td><td></td><td></td></tr>
<tr><td>Total revenue</td>
<td><ix:nonFraction name="us-gaap:Revenues" contextRef="current" id="current-revenue"
    unitRef="usd" format="ixt:num-dot-decimal" scale="6">12</ix:nonFraction></td>
<td><ix:nonFraction name="us-gaap:Revenues" contextRef="prior" id="prior-revenue"
    unitRef="usd" format="ixt:num-dot-decimal" scale="6">9</ix:nonFraction></td></tr>
<tr><td>Net income</td><td>3</td><td>2</td></tr>
</table>"""


def check_statement(original: str) -> dict[str, Any]:
    process = subprocess.run(
        [sys.executable, "-c", CHECK], cwd=ROOT, input=original,
        text=True, capture_output=True, check=True,
    )
    result: dict[str, Any] = json.loads(process.stdout)
    return result


@pytest.mark.parametrize(("header", "prefix_row"), [
    ("<td>February 3,</td><td>January 28,</td></tr>\n<tr><td></td><td>2024</td><td>2023</td>", 2),
    ("<td></td><td></td></tr>\n<tr><td></td><td>February 3, 2024</td><td>January 28, 2023</td>", None),
    ("<td></td><td></td></tr>\n<tr><td></td><td>Year ended February 3 2024</td><td>Year ended January 28 2023</td>", None),
    ("<td>Fiscal</td><td>Fiscal</td></tr>\n<tr><td></td><td>2023</td><td>2022</td>", 2),
    ("<td></td><td></td></tr>\n<tr><td></td><td>FY2023</td><td>FY2022</td>", None),
])
def test_original_cell_reopens_fiscal_year_across_calendar_rollover(
    header: str, prefix_row: int | None,
) -> None:
    original = synthetic_statement().replace(
        "<td>February 3,</td><td>January 28,</td></tr>\n<tr><td></td><td>2024</td><td>2023</td>",
        header,
    )
    result = check_statement(original)
    assert result["gap"] is None
    evidence = result["evidence"]
    assert (evidence["normalized"], evidence["start"], evidence["end"], evidence["inline_id"]) == (
        "12000000", "2023-01-29", "2024-02-03", "current-revenue",
    )
    assert (evidence["value"]["row"], evidence["value"]["cell"]) == (5, 2)
    assert evidence["header"]["row"] == 3
    assert (evidence.get("header_prefix") or {}).get("row") == prefix_row
    assert evidence["annual"]["row"] == 1
    assert evidence["fiscal_year_focus"]["line"] > 0


def test_original_cells_with_bare_fiscal_year_headers_are_corroborated_by_annual_tags() -> None:
    original = synthetic_statement().replace("Fiscal Years Ending", "").replace(
        "<td>February 3,</td><td>January 28,</td></tr>\n<tr><td></td><td>2024</td><td>2023</td>",
        "<td></td><td></td></tr>\n<tr><td></td><td>2023</td><td>2022</td>",
    )
    result = check_statement(original)
    assert result["gap"] is None
    assert result["evidence"]["inline_id"] == "current-revenue"


@pytest.mark.parametrize(("before", "after", "gap"), [
    ("February 3,</td>", "February 2,</td>", "tagged duration"),
    ("<table>", "<table><caption>Three Months Ended</caption>", "annual caption is ambiguous"),
    ("<table>", "<table><caption>Three Months Ending</caption>", "annual caption is ambiguous"),
    ("<table>", "<table><caption>Fiscal Years 2024 and 2023</caption>", "annual caption is ambiguous"),
    ("<tr><td>(In millions)</td><td></td><td></td></tr>",
     "<tr><td></td><td>2024</td><td>2023</td></tr>", "one column per value"),
    ("<tr><td>(In millions)</td><td></td><td></td></tr>",
     "<tr><td>(In millions)</td><td>Year ended February 2 2024</td><td>Year ended January 27 2023</td></tr>",
     "conflicting date"),
    ("<tr><td>(In millions)</td><td></td><td></td></tr>",
     "<tr><td>(In millions)</td><td>(52 weeks)</td><td>(53 weeks)</td></tr>",
     "week count disagrees"),
    ("<td>February 3,</td><td>January 28,</td>",
     '<td colspan="2">February 3,</td><td>January 28,</td>', "cross columns"),
    ('contextRef="current" id="current-revenue"', 'contextRef="prior" id="current-revenue"', "tagged duration"),
    ("<xbrli:startDate>2023-01-29</xbrli:startDate>",
     "<xbrli:startDate>2023-11-01</xbrli:startDate>", "consolidated annual statement"),
    ('scheme="http://www.sec.gov/CIK">0000000123</xbrli:identifier>\n</xbrli:entity><xbrli:period>'
     '<xbrli:startDate>2022-01-30',
     'scheme="http://www.sec.gov/CIK">0000000124</xbrli:identifier>\n</xbrli:entity><xbrli:period>'
     '<xbrli:startDate>2022-01-30', "consolidated annual statement"),
    ('<td>February 3,</td><td>January 28,</td></tr>\n<tr><td></td><td>2024</td><td>2023</td>',
     '<td>February 3, 2024</td><td>January 28, 2023</td></tr>\n<tr><td></td><td>FY2024</td><td>FY2023</td>',
     "fiscal year focus"),
    ('format="ixt:num-dot-decimal" scale="6">12</ix:nonFraction>',
     'scale="6">1,002</ix:nonFraction>', "format is unresolved"),
])
def test_original_cell_withholds_conflicting_annual_evidence(before: str, after: str, gap: str) -> None:
    original = synthetic_statement()
    assert before in original
    result = check_statement(original.replace(before, after, 1))
    assert result["evidence"] is None
    assert gap in result["gap"]


def test_original_cell_does_not_reinterpret_explicit_fiscal_labels_as_calendar_years() -> None:
    original = (
        synthetic_statement().replace("Fiscal Years Ending", "Fiscal Years Ended February 3")
        .replace("<td>February 3,</td><td>January 28,</td>", "<td>Fiscal</td><td>Fiscal</td>")
        .replace("2023-01-29", "2023-02-04").replace("2023-01-28", "2023-02-03").replace("2022-01-30", "2022-02-04")
    )
    result = check_statement(original)
    assert result["evidence"] is None
    assert "conflicting date or fiscal labels" in result["gap"]
