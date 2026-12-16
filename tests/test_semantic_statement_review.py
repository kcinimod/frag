"""Semantic review controls through the filing-scoped annual lookup."""

from hashlib import sha256
from importlib import import_module
from io import BytesIO
import json
from pathlib import Path
import re
from typing import Any
from zipfile import ZipFile

import pytest

from frag.annual_statement_claims import _matches_statement_title


ROOT = Path(__file__).resolve().parents[1]
TITLE = "Consolidated and Combined Statements of Income (Loss)"


def filing_archive(original: bytes) -> bytes:
    source: dict[str, Any] = {
        "accession": "synthetic", "path": "original.htm", "ticker": "SYN", "issuer": "Synthetic Co.",
        "file_sha256": {"original.htm": sha256(original).hexdigest()},
    }
    manifest = {"sources": [source], "questions": [{
        "accession": "synthetic", "case_id": "SYN-2024", "fiscal_year": 2024,
        "question": "What was reported consolidated revenue in fiscal year 2024?",
    }]}
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        archive.writestr("manifest.json", json.dumps(manifest))
        archive.writestr(source["path"], original)
    return output.getvalue()


def statement_original(title: str) -> bytes:
    # Synthetic filing with one original annual period and a qualifying earnings row.
    return f"""<ix:header>
<ix:nonnumeric name="dei:DocumentType">10-K</ix:nonnumeric>
<ix:nonnumeric name="dei:DocumentPeriodEndDate">2024-12-31</ix:nonnumeric>
<ix:nonnumeric name="dei:EntityCentralIndexKey">0001234567</ix:nonnumeric>
<xbrli:context id="annual"><xbrli:entity>
<xbrli:identifier scheme="http://www.sec.gov/CIK">0001234567</xbrli:identifier>
</xbrli:entity><xbrli:period><xbrli:startdate>2024-01-01</xbrli:startdate>
<xbrli:enddate>2024-12-31</xbrli:enddate></xbrli:period></xbrli:context>
</ix:header>
<h2>{title}</h2>
<table>
<tr><td>Year ended December 31, 2024</td><td>2024</td></tr>
<tr><td>Revenue</td><td><ix:nonfraction name="us-gaap:Revenues" contextref="annual">100</ix:nonfraction></td></tr>
<tr><td>Operating income</td><td><ix:nonfraction name="us-gaap:OperatingIncomeLoss" contextref="annual">30</ix:nonfraction></td></tr>
<tr><td>Income before income taxes</td><td><ix:nonfraction name="us-gaap:IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest" contextref="annual">25</ix:nonfraction></td></tr>
<tr><td>Net (loss) income</td><td><ix:nonfraction name="us-gaap:NetIncomeLoss" contextref="annual">20</ix:nonfraction></td></tr>
</table>
""".encode()


def lookup(
    monkeypatch: pytest.MonkeyPatch, original: bytes, title: str = TITLE,
    *, heading: str = "table-1/heading-1", revenue: str = "table-1/row-2", earnings: str = "table-1/row-5",
    unresolved_candidate: bool = False, correction: str | None = None,
) -> dict[str, Any]:
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    runner = import_module("lookup_model_periods")

    def reply(_case: str, stage: str, request: dict[str, Any]) -> str:
        claims = []
        if stage == "statement-1":
            claims = [{"kind": "consolidated_annual_revenue", "row": "table-1/row-2",
                       "title": title, "label": "Revenue"}]
        elif stage == "statement-review-1":
            claims = [{"heading_id": heading, "revenue_row_id": revenue, "earnings_row_id": earnings}]
        elif stage == "statement-earnings-correction-1" and correction:
            claims = [{"heading_id": heading, "revenue_row_id": revenue, "earnings_row_id": correction}]
        elif stage == "statement-2" and unresolved_candidate:
            raise TimeoutError("Synthetic unresolved statement nomination.")
        return json.dumps({"claims": claims})

    result: dict[str, Any] = runner.run(
        filing_archive(original), reply, model_statements=True, validate_primary_statement=True,
        include_selection_evidence=True,
    )["SYN-2024"]
    return result


def parent_attribution_original() -> bytes:
    original = statement_original(TITLE).replace(b"NetIncomeLoss", b"ProfitLoss")
    return original.replace(
        b"</table>",
        b'<tr><td>Net income attributable to Synthetic Co.</td><td>'
        b'<ix:nonfraction name="us-gaap:NetIncomeLoss" contextref="annual">18</ix:nonfraction></td></tr>\n</table>',
    )


@pytest.mark.parametrize("consolidated_label", ["Net (loss) income", "Net income from consolidated operations"])
@pytest.mark.parametrize(("correction", "accepted"), [
    ("table-1/row-5", True),
    ("table-1/row-6", False),
    ("table-2/row-5", False),
    (None, False),
])
def test_parent_attribution_requires_an_explicit_corrected_consolidated_earnings_citation(
    monkeypatch: pytest.MonkeyPatch, correction: str | None, accepted: bool, consolidated_label: str,
) -> None:
    original = parent_attribution_original().replace(b"Net (loss) income", consolidated_label.encode())
    result = lookup(monkeypatch, original, earnings="table-1/row-6", correction=correction)
    calls = result["search"]["calls"]
    assert "statement-earnings-correction-1" in calls
    assert json.loads(calls["statement-review-1"]["reply"])["claims"][0]["earnings_row_id"] == "table-1/row-6"
    schema = calls["statement-earnings-correction-1"]["request"]["response_format"]["schema"]
    assert schema["properties"]["claims"]["items"]["properties"]["earnings_row_id"]["enum"] == ["table-1/row-5"]
    assert result["lookup"]["answer"]["status"] == "evidence_unavailable"
    if accepted:
        selected = result["search"]["selected"]["earnings"]["label"]
        assert selected["row"] == 5
        line = original.splitlines()[selected["line"] - 1].decode()[selected["character"] - 1:]
        assert line.startswith(f"<td>{consolidated_label}</td>")
    else:
        assert result["selection_stop"] == "unsupported_scope"
        assert result["selection"] is None


def test_parent_attribution_without_consolidated_earnings_stops_without_a_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = parent_attribution_original().replace(b'us-gaap:ProfitLoss', b'us-gaap:CostOfRevenue')
    result = lookup(monkeypatch, original, earnings="table-1/row-6", correction="table-1/row-5")
    assert result["selection_stop"] == "unsupported_scope"
    assert "statement-earnings-correction-1" not in result["search"]["calls"]


def test_combined_statement_title_binds_original_adjacent_unit_text() -> None:
    title = "CONSOLIDATED STATEMENTS OF OPERATIONS"
    unit = "(In millions, except per share data)"
    assert _matches_statement_title(title + unit, title + " " + unit)
    assert not _matches_statement_title(title + unit, title + " (In thousands, except per share data)")
    assert not _matches_statement_title("SEGMENT RESULTS" + unit, "SEGMENT RESULTS " + unit)


def test_statement_remains_governing_after_a_combined_dollar_and_share_caption(monkeypatch: pytest.MonkeyPatch) -> None:
    original = statement_original(TITLE).replace(
        b"\n<table>", b"\n<div>(dollar and share data amounts in thousands, except per share data)</div>\n<table>",
    )
    result = lookup(monkeypatch, original)
    assert result["search"]["selected"]["earnings"]["label"]["row"] == 5


@pytest.mark.parametrize("neighbor", ["Fiscal Years Ended May 31,", "Supplemental Segment Results"])
def test_statement_title_can_share_a_row_with_its_period_heading(
    monkeypatch: pytest.MonkeyPatch, neighbor: str,
) -> None:
    title = "Consolidated Statements of Income"
    original = statement_original(title).replace(f"<h2>{title}</h2>\n".encode(), b"").replace(
        b"<td>Year ended December 31, 2024</td><td>2024</td>", f"<td>{title}</td><td>{neighbor}</td>".encode(),
    )
    result = lookup(monkeypatch, original, title, heading="table-1/heading-1-1")
    if neighbor.startswith("Fiscal Years"):
        locator = result["search"]["selected"]["title"]
        line = original.splitlines()[locator["line"] - 1].decode()[locator["character"] - 1:]
        assert line.startswith(f"<td>{title}</td>")
    else:
        assert result["selection"] is None


@pytest.mark.parametrize("label", [
    "Net Earnings of the Group", "Net income (loss) including non-controlling interests",
    "Net earnings before noncontrolling interests",
])
def test_explicit_group_earnings_require_consolidated_inline_evidence(
    monkeypatch: pytest.MonkeyPatch, label: str,
) -> None:
    original = statement_original(TITLE).replace(b"Net (loss) income", label.encode())
    wrong_scope = lookup(monkeypatch, original)
    correct_scope = lookup(monkeypatch, original.replace(b"us-gaap:NetIncomeLoss", b"us-gaap:ProfitLoss"))
    assert wrong_scope["selection"] is None
    assert correct_scope["search"]["selected"]["earnings"]["label"]["row"] == 5


@pytest.mark.parametrize("has_discontinued", [False, True])
def test_continuing_subtotal_requires_a_model_confirmed_final_earnings_correction(
    monkeypatch: pytest.MonkeyPatch, has_discontinued: bool,
) -> None:
    original = statement_original(TITLE).replace(
        b"<tr><td>Net (loss) income",
        b'<tr><td>Income from continuing operations</td><td>'
        b'<ix:nonfraction name="us-gaap:IncomeLossFromContinuingOperations" contextref="annual">20</ix:nonfraction></td></tr>\n'
        b'<tr><td>Income from discontinued operations, net of tax</td><td>'
        b'<ix:nonfraction name="us-gaap:IncomeLossFromDiscontinuedOperationsNetOfTax" contextref="annual">1'
        b"</ix:nonfraction></td></tr>\n<tr><td>Net (loss) income",
    )
    if not has_discontinued:
        original = original.replace(b"us-gaap:IncomeLossFromDiscontinuedOperationsNetOfTax", b"us-gaap:IncomeTaxExpenseBenefit")
    result = lookup(monkeypatch, original, earnings="table-1/row-5", correction="table-1/row-7")
    if has_discontinued:
        assert result["search"]["selected"]["earnings"]["label"]["row"] == 7
    else:
        assert result["selection"] is None
        assert "statement-earnings-correction-1" not in result["search"]["calls"]


@pytest.mark.parametrize("earnings_label", [
    "Net (loss) income", "Net Income for Fiscal 2024", "Profit/(Loss) for the Year", "Net earnings (deficit)",
])
def test_combined_statement_cites_original_final_earnings(
    monkeypatch: pytest.MonkeyPatch, earnings_label: str,
) -> None:
    original = statement_original(TITLE).replace(b"Net (loss) income", earnings_label.encode())
    result = lookup(monkeypatch, original)
    assert result["selection"] == {"table_id": "table-1", "row_id": "table-1/row-2"}
    assert result["lookup"]["answer"]["status"] == "evidence_unavailable"
    selected = result["search"]["selected"]
    for locator, expected in ((selected["title"], TITLE), (selected["label"], "Revenue"),
                              (selected["earnings"]["label"], earnings_label)):
        line = original.splitlines()[locator["line"] - 1].decode()[locator["character"] - 1:]
        assert line.split(">", 1)[1].startswith(expected + "<")


@pytest.mark.parametrize(("field", "identifier", "reason"), [
    ("earnings", "table-1/row-99", "evidence outside the nominated statement"),
    ("heading", "table-2/heading-1", "evidence outside the nominated statement"),
    ("revenue", "table-1/row-3", "evidence outside the nominated statement"),
    ("earnings", "table-1/row-2", "must follow its revenue row"),
    ("earnings", "table-1/row-4", "does not name final after-tax earnings"),
])
def test_semantic_claim_references_must_resolve_to_the_right_original_evidence(
    monkeypatch: pytest.MonkeyPatch, field: str, identifier: str, reason: str,
) -> None:
    original = statement_original(TITLE)
    other_table = re.search(rb"<h2>.*</table>", original, re.DOTALL)
    assert other_table is not None
    result = lookup(
        monkeypatch, original + other_table[0],
        heading=identifier if field == "heading" else "table-1/heading-1",
        revenue=identifier if field == "revenue" else "table-1/row-2",
        earnings=identifier if field == "earnings" else "table-1/row-5",
    )
    assert result["selection_stop"] == "unsupported_scope"
    assert result["selection"] is None
    assert reason in result["search"]["rejected_nominations"]["table-1"]
    assert "statement-earnings-correction-1" not in result["search"]["calls"]


@pytest.mark.parametrize(("control", "reason"), [
    ("wrong_interval", "different annual period"),
    ("dimensioned_earnings", "incompatible inline evidence"),
    ("wrong_concept", "incompatible inline evidence"),
    ("qualified_untagged_earnings", "does not name final after-tax earnings"),
])
def test_earnings_must_agree_with_original_label_issuer_period_and_concept(
    monkeypatch: pytest.MonkeyPatch, control: str, reason: str,
) -> None:
    original = statement_original(TITLE)
    if control in {"wrong_interval", "dimensioned_earnings"}:
        match = re.search(rb"<xbrli:context .*?</xbrli:context>", original, re.DOTALL)
        assert match is not None
        alternate = match[0].replace(b'id="annual"', b'id="alternative"')
        if control == "wrong_interval":
            alternate = alternate.replace(b"2024-", b"2023-")
        else:
            alternate = alternate.replace(
                b"</xbrli:entity>",
                b'<xbrli:segment><xbrldi:explicitmember dimension="example:SegmentAxis">'
                b"example:NorthAmerica</xbrldi:explicitmember></xbrli:segment></xbrli:entity>",
            )
        original = original.replace(match[0], match[0] + alternate)
        original = original.replace(b'NetIncomeLoss" contextref="annual"', b'NetIncomeLoss" contextref="alternative"')
    elif control == "wrong_concept":
        original = original.replace(b"us-gaap:NetIncomeLoss", b"us-gaap:Revenues")
    else:
        original = original.replace(
            b'Net (loss) income</td><td><ix:nonfraction name="us-gaap:NetIncomeLoss" contextref="annual">20</ix:nonfraction>',
            b"Net income from continuing operations</td><td>20",
        )
    result = lookup(monkeypatch, original)
    assert result["selection_stop"] == "unsupported_scope"
    assert reason in result["search"]["rejected_nominations"]["table-1"]


@pytest.mark.parametrize("title", [
    "Results by segment", "Results by geographic area", "Selected Consolidated Financial Data",
    "Financial Highlights", "Management’s Discussion and Analysis of Financial Condition and Results of Operations",
])
def test_disclosure_scope_blocks_real_earnings(
    monkeypatch: pytest.MonkeyPatch, title: str,
) -> None:
    result = lookup(monkeypatch, statement_original(title), title)
    assert result["selection_stop"] == "unsupported_scope"
    assert "identifies a disclosure" in result["search"]["rejected_nominations"]["table-1"]


@pytest.mark.parametrize("scope", [b"Results by geographic area", b"Quarterly results"])
def test_scope_label_with_year_in_same_row_blocks_statement(
    monkeypatch: pytest.MonkeyPatch, scope: bytes,
) -> None:
    original = statement_original(TITLE).replace(b"Year ended December 31, 2024", scope)
    result = lookup(monkeypatch, original)
    assert result["selection_stop"] == "unsupported_scope"
    assert "under a disclosure or nonannual subsection" in result["search"]["rejected_nominations"]["table-1"]


def test_new_period_header_blocks_inheritance_for_untagged_earnings(monkeypatch: pytest.MonkeyPatch) -> None:
    original = statement_original(TITLE).replace(
        b'<tr><td>Net (loss) income</td><td><ix:nonfraction name="us-gaap:NetIncomeLoss" contextref="annual">20</ix:nonfraction>',
        b"<tr><td>Year ended December 31, 2023</td><td>2023</td></tr>\n<tr><td>Net (loss) income</td><td>20",
    )
    result = lookup(monkeypatch, original, earnings="table-1/row-6")
    assert result["selection_stop"] == "unsupported_scope"
    assert "separate reporting header" in result["search"]["rejected_nominations"]["table-1"]


@pytest.mark.parametrize(("label", "context", "aligned", "accepted"), [
    (b"Equity in net income of unconsolidated affiliates", b"annual", True, True),
    (b"Equity in net income of unconsolidated affiliates", b"missing-context", True, False),
    (b"Unconsolidated results", b"annual", True, False),
    (b"Equity in net income of unconsolidated affiliates", b"annual", False, False),
])
def test_equity_method_line_does_not_change_statement_scope(
    monkeypatch: pytest.MonkeyPatch, label: bytes, context: bytes, aligned: bool, accepted: bool,
) -> None:
    spacer = b"" if aligned else b"<td></td>"
    original = statement_original(TITLE).replace(
        b"<tr><td>Net (loss) income",
        b"<tr><td>" + label + b"</td>" + spacer + b'<td><ix:nonfraction '
        b'name="us-gaap:IncomeLossFromEquityMethodInvestments" contextref="' + context + b'">5</ix:nonfraction></td></tr>\n'
        b"<tr><td>Net (loss) income",
    )
    result = lookup(monkeypatch, original, earnings="table-1/row-6")
    if accepted:
        assert result["selection"] == {"table_id": "table-1", "row_id": "table-1/row-2"}
    else:
        assert result["selection_stop"] == "unsupported_scope"
        assert "under a disclosure or nonannual subsection" in result["search"]["rejected_nominations"]["table-1"]


@pytest.mark.parametrize("format_attr", [b' format="ixt:fixed-zero"', b""])
def test_equity_method_zero_dash_requires_inline_transformation(
    monkeypatch: pytest.MonkeyPatch, format_attr: bytes,
) -> None:
    original = statement_original(TITLE).replace(
        b"<tr><td>Net (loss) income",
        b'<tr><td>Equity in earnings of unconsolidated ventures</td><td><ix:nonfraction '
        b'name="us-gaap:IncomeLossFromEquityMethodInvestments" contextref="annual"' + format_attr
        + b">&mdash;</ix:nonfraction></td></tr>\n<tr><td>Net (loss) income",
    )
    result = lookup(monkeypatch, original, earnings="table-1/row-6")
    assert (result["selection"] is not None) == bool(format_attr)


def test_nearer_original_heading_prevents_borrowed_statement_heading(monkeypatch: pytest.MonkeyPatch) -> None:
    original = statement_original(TITLE).replace(b"<table>", b"<h2>Other financial data</h2>\n<table>")
    result = lookup(monkeypatch, original)
    assert result["selection_stop"] == "unsupported_scope"
    assert "intervening original heading" in result["search"]["rejected_nominations"]["table-1"]


def test_unique_verified_statement_survives_an_unresolved_candidate(monkeypatch: pytest.MonkeyPatch) -> None:
    original = statement_original(TITLE)
    other = re.search(rb"<h2>.*</table>", original, re.DOTALL)
    assert other is not None
    result = lookup(monkeypatch, original + other[0], unresolved_candidate=True)
    assert result["selection"]["table_id"] == "table-1"
    assert "Filing interpretation failed" in result["search"]["rejected_nominations"]["table-2"]
