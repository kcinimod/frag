"""Exercise original-cell extraction with explicitly synthetic statement HTML."""

import json
from pathlib import Path
import subprocess
import sys
from typing import Any

import pytest
from frag.citations import citation_text, revenue_cell_citation
from frag.revenue_selection import Selection, extract_selection, filing_inventory, run_rules

from test_revenue_selection import SYNTHETIC_SOURCE

ROOT = Path(__file__).resolve().parents[1]
CHECK = """
import json
import sys
sys.path.insert(0, 'artifacts/phase06')
from frag.revenue_selection import filing_inventory
from question_driven_search import open_evidence, scoped_monetary_caption
from functools import partial

inventory = filing_inventory(sys.stdin.buffer.read())
locator = json.loads(sys.argv[1])
checker = partial(scoped_monetary_caption, proposed=locator) if locator else None
table = inventory.document.visible_tables[-1].number
evidence, gap = open_evidence(inventory, f"T{table}R{sys.argv[2]}", 2023, {
    "statement": "earnings", "concepts": ["us-gaap:Revenues"],
}, caption_check=checker)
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


def check_statement(original: str, locator: dict[str, int] | None = None, row: int = 5) -> dict[str, Any]:
    process = subprocess.run(
        [sys.executable, "-c", CHECK, json.dumps(locator), str(row)], cwd=ROOT, input=original,
        text=True, capture_output=True, check=True,
    )
    result: dict[str, Any] = json.loads(process.stdout)
    return result


MIXED_CAPTION = "(Dollars in millions, except share amounts which are reflected in thousands, and per share amounts)"


def standalone_statement(caption: str) -> str:
    return synthetic_statement().replace(
        "<table>", f"{caption}\n<table>", 1,
    ).replace("<td>(In millions)</td>", "<td></td>").replace(
        '<ix:nonNumeric name="dei:EntityRegistrantName">', '<ix:nonNumeric name="dei:DocumentType">10-K</ix:nonNumeric>\n'
        '<ix:nonNumeric name="dei:EntityRegistrantName">',
    )


@pytest.mark.parametrize("placement", ["preamble", "caption", "stub"])
def test_standalone_lookup_maps_money_independently_of_share_scale(placement: str) -> None:
    original = standalone_statement(f"<div>{MIXED_CAPTION}</div>" if placement == "preamble" else "")
    if placement == "caption":
        original = original.replace("<table>", f"<table><caption>{MIXED_CAPTION}</caption>", 1)
    elif placement == "stub":
        original = original.replace("<tr><td></td><td></td><td></td></tr>", f"<tr><td>{MIXED_CAPTION}</td></tr>")
    inventory = filing_inventory(original.encode())
    result = run_rules(inventory, SYNTHETIC_SOURCE)
    assert result["observations"] == extract_selection(
        inventory, SYNTHETIC_SOURCE, Selection(**result["selected"]),
    )["observations"]
    assert [(fact["raw_amount"], fact["normalized_amount"], fact["scale"], fact["currency"], fact["status"])
            for fact in result["observations"]] == [
        ("9", "9000000", 1_000_000, "USD", "provisional"), ("12", "12000000", 1_000_000, "USD", "provisional"),
    ]
    fact = result["observations"][-1]
    citation = revenue_cell_citation(fact, "revenue", include_inline_concept=True)
    excerpt = citation_text(original.encode(), inventory.original_sha256, citation)
    assert MIXED_CAPTION in excerpt
    assert "iso4217:USD" in excerpt


@pytest.mark.parametrize(("caption", "before", "after", "gap"), [
    ("<div>(Shares in millions)</div>", "", "", "scale only for shares"),
    (f"<div>{MIXED_CAPTION}</div>", "<table>", "<table><caption>(In thousands)</caption>",
     "Conflicting monetary declarations"),
    (f"<div>{MIXED_CAPTION}</div>", "<table>", "<table><caption>euros in millions</caption>",
     "conflicts with USD currency"),
    (f"<div>{MIXED_CAPTION}</div>", "<table>", "<table><tr><td>Other table</td></tr></table>\n"
     "<h2>Consolidated Statements of Income</h2>\n<table>", "monetary scale"),
    ("", "<tr><td></td><td></td><td></td></tr>",
     f'<tr><th scope="col">{MIXED_CAPTION}</th><td></td><td></td></tr>', "table and column"),
    ("", "<tr><td></td><td></td><td></td></tr>",
     f"<tr><th>{MIXED_CAPTION}</th><td>45</td><td>37</td></tr>", "table and column"),
    ("<div>(In millions, except for per share data)</div>", "", "", "visible statement currency"),
    (f"<div>{MIXED_CAPTION}</div>", "iso4217:USD", "iso4217:CAD", "USD inline XBRL unit"),
    (f"<div>{MIXED_CAPTION}</div>", 'scale="6">12', 'scale="3">12', "Inline XBRL scale"),
    (f"<div>{MIXED_CAPTION}</div>", 'scale="6">12', 'scale="6" sign="-">12', "amount or sign"),
    (f"<div>{MIXED_CAPTION}</div>", 'scale="6">12</ix:nonFraction>', 'scale="6">1</ix:nonFraction>2', "amount or sign"),
])
def test_standalone_lookup_withholds_amounts_for_invalid_monetary_evidence(
    caption: str, before: str, after: str, gap: str,
) -> None:
    original = standalone_statement(caption)
    assert before in original
    result = run_rules(filing_inventory(original.replace(before, after, 1).encode()), SYNTHETIC_SOURCE)
    expected_years = [2022] if before.startswith('scale="6">12') else []
    assert [fact["reporting_period"]["fiscal_year"] for fact in result["observations"]] == expected_years
    assert any(gap in diagnostic["message"] and diagnostic.get("fiscal_year", 2023) == 2023
               for diagnostic in result["diagnostics"])


def test_standalone_lookup_does_not_inherit_another_fiscal_columns_caption() -> None:
    original = standalone_statement("").replace(
        "<tr><td></td><td></td><td></td></tr>",
        '<tr><td></td><th scope="col">(Dollars in millions, except per share data)</th><td></td></tr>',
    )
    result = run_rules(filing_inventory(original.encode()), SYNTHETIC_SOURCE)
    assert [fact["reporting_period"]["fiscal_year"] for fact in result["observations"]] == [2023]
    assert "table and column" in result["diagnostics"][0]["message"]
    assert result["diagnostics"][0]["fiscal_year"] == 2022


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


@pytest.mark.parametrize("caption", [
    "(In millions, except share and per share data)",
    "(Dollars in millions, except share and per share data)",
    "(In millions of U.S. dollars, except share and per share data)",
    "(Amounts in millions except shares and per-share amounts)",
    "(In millions, except number of shares which are reflected in thousands and per share data)",
    "(Dollars in millions, except per share amounts; shares in thousands)",
])
def test_original_cell_uses_monetary_scale_from_caption_with_share_exceptions(caption: str) -> None:
    original = synthetic_statement().replace("(In millions)", caption)
    result = check_statement(original)
    assert result["gap"] is None
    evidence = result["evidence"]
    assert (evidence["raw"], evidence["normalized"], evidence["scale"], evidence["currency"]) == (
        "12", "12000000", 1_000_000, "USD",
    )
    locator = evidence["unit_caption"]
    assert original.splitlines()[locator["line"] - 1][locator["character"] - 1:].startswith(f"<td>{caption}")


@pytest.mark.parametrize(("before", "after", "gap"), [
    ("<table>", "<table><caption>(In thousands)</caption>", "monetary scale is missing or ambiguous"),
    ("<table>", "<table><caption>(In thousands, except share and per share data)</caption>",
     "monetary scale is missing or ambiguous"),
    ("<table>", "<table><caption>(Dollars in thousands, except share and per share data)</caption>",
     "monetary scale is missing or ambiguous"),
    ("<table>", "<table><caption>All amounts are in Canadian dollars except per-share data</caption>",
     "statement currency conflicts"),
    ("<table>", "<table><caption>(In millions of Canadian dollars, except share and per share data)</caption>",
     "statement currency conflicts"),
    ('scale="6">12', 'scale="3">12', "Inline currency, scale"),
    ("iso4217:USD", "iso4217:CAD", "Inline currency, scale"),
    ("iso4217:USD", "xbrli:shares", "Inline currency, scale"),
    ("<xbrli:measure>iso4217:USD</xbrli:measure>",
     "<xbrli:divide><xbrli:unitNumerator><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unitNumerator>"
     "<xbrli:unitDenominator><xbrli:measure>xbrli:shares</xbrli:measure></xbrli:unitDenominator></xbrli:divide>",
     "Inline currency, scale"),
    ('scale="6">12', 'scale="6" sign="-">12', "visible amount disagrees with the signed tag"),
])
def test_original_cell_withholds_conflicting_monetary_evidence(before: str, after: str, gap: str) -> None:
    original = synthetic_statement().replace(
        "(In millions)", "(In millions, except number of shares which are reflected in thousands and per share data)",
    )
    assert before in original
    result = check_statement(original.replace(before, after, 1))
    assert result["evidence"] is None
    assert gap in result["gap"]


@pytest.mark.parametrize("boundary", ["<h2>Consolidated Statements of Income</h2>", "<table>"])
def test_original_cell_ignores_a_share_exception_caption_in_the_notes(boundary: str) -> None:
    original = synthetic_statement().replace(
        boundary,
        "<h2>Notes to Consolidated Financial Statements</h2>\n"
        f"<div>(In millions, except share and per share data)</div>\n{boundary}",
    ).replace("<td>(In millions)</td>", "<td></td>")
    result = check_statement(original)
    assert result["evidence"] is None
    assert "monetary scale is missing" in result["gap"]


def test_original_cell_does_not_read_an_eps_header_as_a_currency() -> None:
    original = synthetic_statement().replace(
        "<td>(In millions)</td><td></td>", "<td>(In millions, except share and per share data)</td><td>EPS</td>",
    )
    result = check_statement(original)
    assert result["gap"] is None
    assert result["evidence"]["normalized"] == "12000000"


@pytest.mark.parametrize(("between", "proposed", "gap"), [
    ("", "(In millions)", None),
    ("<h3>Notes to Consolidated Financial Statements</h3>", "(In millions)", "caption scope"),
    ("<div>Segment Information</div>", "(In millions)", "caption scope"),
    ("<section><span>Segment Information</span></section>", "(In millions)", "caption scope"),
    ("<h3>Consolidated Balance Sheets</h3>", "(In millions)", "caption scope"),
    ("<table><tr><td>Other information</td></tr></table>", "(In millions)", "primary statement heading"),
    ("<div>(In thousands)</div>", "(In millions)", "conflict"),
    ("", "missing locator", "caption scope"),
])
def test_original_cell_reopens_the_nominated_caption_in_its_statement(
    between: str, proposed: str, gap: str | None,
) -> None:
    original = synthetic_statement().replace("<td>(In millions)</td>", "<td></td>").replace(
        "<table>",
        f"<div>Example Corporation and Subsidiaries</div>\n<div>Years Ended February 3</div>\n"
        f"{between}\n<div>(In millions)</div>\n<table>",
        1,
    )
    locator = {"line": next((n for n, line in enumerate(original.splitlines(), 1)
                             if line == f"<div>{proposed}</div>"), 999), "character": 1}
    result = check_statement(original, locator)
    if gap:
        assert result["evidence"] is None
        assert gap in result["gap"]
    else:
        assert result["gap"] is None
        assert result["evidence"]["unit_caption"] == locator
        heading = result["evidence"]["statement_heading"]
        assert original.splitlines()[heading["line"] - 1] == "<h2>Consolidated Statements of Income</h2>"


@pytest.mark.parametrize(("caption_cell", "applies"), [(2, True), (3, False)])
def test_original_cell_checks_which_value_column_an_in_table_caption_covers(
    caption_cell: int, applies: bool,
) -> None:
    cells = ["<td></td>"] * 3
    cells[caption_cell - 1] = "<td>(In millions)</td>"
    header = "<tr>" + "".join(cells) + "</tr>"
    original = synthetic_statement().replace("<tr><td>(In millions)</td><td></td><td></td></tr>", header)
    line = original.splitlines().index(header) + 1
    result = check_statement(original, {"line": line, "character": header.index("<td>(In millions)") + 1})
    if applies:
        assert result["evidence"]["normalized"] == "12000000"
    else:
        assert result["evidence"] is None
        assert "caption scope" in result["gap"]


@pytest.mark.parametrize(("heading", "declaration", "gap"), [
    ("<tr><td>Consolidated Statements of Operations</td><td></td></tr>",
     "<div>(In millions)</div>", "caption scope"),
    ("<tr><td>Segment Information</td><td>Company segment</td></tr>",
     "<div>(In millions)</div>", "caption scope"),
    ("<tr><td>Consolidated Statements of Income</td><td></td></tr>",
     '<caption>(In millions)</caption>', None),
    ("", '<th scope="col">(In millions)</th>', "caption scope"),
    ("", '<th scope="colgroup" colspan="2">(In millions)</th>', "caption scope"),
])
def test_original_cell_binds_the_caption_to_the_table_heading_and_value(
    heading: str, declaration: str, gap: str | None,
) -> None:
    original = synthetic_statement().replace("<td>(In millions)</td>", "<td></td>")
    if declaration.startswith("<div>"):
        original = original.replace("<table>\n", f"{declaration}\n<table>\n", 1)
        original = original.replace("<tr><td></td><td></td><td></td></tr>", heading, 1)
    elif declaration.startswith("<caption>"):
        original = original.replace("<h2>Consolidated Statements of Income</h2>\n", "")
        original = original.replace("<table>\n", f"<table>\n{declaration}\n", 1)
        original = original.replace("<tr><td></td><td></td><td></td></tr>", heading, 1)
    else:
        # Put the current year in column 3, outside the caption's explicit scope.
        original = original.replace(
            "<td>February 3,</td><td>January 28,</td>",
            "<td>January 28,</td><td>February 3,</td>",
        ).replace("<td>2024</td><td>2023</td>", "<td>2023</td><td>2024</td>")
        current_start = original.index('<td><ix:nonFraction name="us-gaap:Revenues"')
        prior_start = original.index('<td><ix:nonFraction name="us-gaap:Revenues"', current_start + 1)
        prior_end = original.index("</tr>", prior_start)
        original = original[:current_start] + original[prior_start:prior_end] + "\n" + (
            original[current_start:prior_start].rstrip() + original[prior_end:]
        )
        empty_cells = "<td></td>" * (1 if "colspan" in declaration else 2)
        original = original.replace("<tr><td></td><td></td><td></td></tr>", f"<tr>{declaration}{empty_cells}</tr>")
    line, character = next((number, text.index(declaration) + 1)
                           for number, text in enumerate(original.splitlines(), 1) if declaration in text)
    result = check_statement(original, {"line": line, "character": character})
    if gap:
        assert result["evidence"] is None
        assert gap in result["gap"]
    else:
        assert result["gap"] is None
        assert result["evidence"]["normalized"] == "12000000"


def test_original_cell_detects_a_segment_heading_after_a_tagged_row() -> None:
    declaration = "<div>(In millions)</div>"
    original = synthetic_statement().replace("<td>(In millions)</td>", "<td></td>").replace(
        "<table>\n", f"{declaration}\n<table>\n", 1,
    )
    start = original.index("<tr><td>Total revenue</td>")
    end = original.index("</tr>", start) + len("</tr>")
    component = original[start:end].replace("Total revenue", "Product sales").replace('revenue"', 'product"')
    section = "<tr><td>Segment Information</td><td>Company segment</td></tr>"
    original = "\n".join([original[:start], component, section, original[start:]])
    line = original.splitlines().index(declaration) + 1
    result = check_statement(original, {"line": line, "character": 1}, row=7)
    assert result["evidence"] is None
    assert "caption scope" in result["gap"]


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
