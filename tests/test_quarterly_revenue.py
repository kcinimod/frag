from decimal import Decimal
import gzip
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest

from frag.citations import citation_text
from frag.quarterly_revenue import quarterly_cover_matches, verify_quarterly_revenue


def _synthetic(
    *, form: str = "10-Q", focus: str = "Q2", duration: str = "Three Months Ended", date_label: str = "June 30, 2024",
    quarter_start: str = "2024-04-01", quarter_end: str = "2024-06-30", scale: str = "6", context: str = "quarter",
    notes: bool = True, duplicate: bool = False, dimension: str = "", metric: str = "Revenue",
) -> bytes:
    """Synthetic control, never used as a reviewed original."""
    note_html = """
      <div>Notes to Condensed Consolidated Financial Statements</div>
      <div>Note 1 - Summary of Significant Accounting Policies</div>
      <div>Basis of Presentation</div>
      <div>These interim financial statements were prepared in accordance with accounting principles generally accepted
           in the United States.</div>
    """ if notes else ""
    revenue = f"""
      <tr><td>{metric}</td>
          <td><ix:nonfraction name="us-gaap:Revenues" contextref="{context}" unitref="usd"
               format="ixt:num-dot-decimal" scale="{scale}">1,200</ix:nonfraction></td>
          <td><ix:nonfraction name="us-gaap:Revenues" contextref="ytd" unitref="usd"
               format="ixt:num-dot-decimal" scale="6">2,100</ix:nonfraction></td></tr>
    """
    statement = f"""
      <div>Condensed Consolidated Statements of Operations</div>
      <div>(In millions)</div>
      <table>
        <tr><td></td><th>{duration}</th><th>Six Months Ended</th></tr>
        <tr><td></td><th>{date_label}</th><th>{quarter_end}</th></tr>
        {revenue}
        <tr><td>Net Income</td><td>70</td><td>100</td></tr>
      </table>
    """
    return f"""
      <html><body>
      <ix:nonnumeric name="dei:EntityCentralIndexKey">0001234567</ix:nonnumeric>
      <ix:nonnumeric name="dei:EntityRegistrantName">Example Company</ix:nonnumeric>
      <ix:nonnumeric name="dei:TradingSymbol">EXM</ix:nonnumeric>
      <ix:nonnumeric name="dei:DocumentType">{form}</ix:nonnumeric>
      <ix:nonnumeric name="dei:DocumentPeriodEndDate">{quarter_end}</ix:nonnumeric>
      <ix:hidden>
      <ix:nonnumeric name="dei:DocumentFiscalYearFocus" contextref="ytd">2024</ix:nonnumeric>
      <ix:nonnumeric name="dei:DocumentFiscalPeriodFocus" contextref="ytd">{focus}</ix:nonnumeric>
      <xbrli:context id="ytd">
        <xbrli:entity><xbrli:identifier scheme="http://www.sec.gov/CIK">0001234567</xbrli:identifier></xbrli:entity>
        <xbrli:period><xbrli:startDate>2024-01-01</xbrli:startDate><xbrli:endDate>{quarter_end}</xbrli:endDate></xbrli:period>
      </xbrli:context>
      <xbrli:context id="quarter">
        <xbrli:entity><xbrli:identifier scheme="http://www.sec.gov/CIK">0001234567</xbrli:identifier>{dimension}</xbrli:entity>
        <xbrli:period><xbrli:startDate>{quarter_start}</xbrli:startDate><xbrli:endDate>{quarter_end}</xbrli:endDate></xbrli:period>
      </xbrli:context>
      <xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>
      </ix:hidden>
      {statement}
      {statement if duplicate else ""}
      {note_html}
      </body></html>
    """.encode()


def _verify(
    original: bytes, *, issuer: str = "EXM", year: int = 2024, quarter: int = 2, cik: str = "1234567",
) -> dict[str, Any]:
    source_hash = sha256(original).hexdigest()
    return verify_quarterly_revenue(original, source_hash=source_hash, issuer=issuer,
                                    fiscal_year=year, fiscal_quarter=quarter, cik=cik)


def test_exact_standalone_quarter_and_reopened_original() -> None:
    original = _synthetic()
    result = _verify(original)
    assert result["status"] == "answered"
    assert result["issuer"] == "Example Company" and result["cik"] == "1234567"
    assert result["fact"]["normalized_amount"] == "1200000000"
    assert result["fact"]["reporting_period"] == {
        "kind": "quarterly", "fiscal_year": 2024, "fiscal_quarter": 2, "start": "2024-04-01", "end": "2024-06-30",
    }
    assert result["periods"][1]["disposition"] == "year_to_date_or_annual"
    excerpt = citation_text(original, sha256(original).hexdigest(), result["citations"][0])
    assert "1,200" in excerpt and "2,100" not in excerpt
    assert "Three Months Ended" in excerpt and "2024-04-01" in excerpt and "iso4217:USD" in excerpt


def _grouped_quarter_statement() -> bytes:
    """Synthetic split headers with an adjacent year and a year-to-date column."""
    original = _synthetic().replace(
        b'<div>(In millions)</div>',
        b'',
    ).replace(
        b'<tr><td></td><th>Three Months Ended</th><th>Six Months Ended</th></tr>',
        b'<tr><td></td><th colspan="2">Three Months Ended June 30,</th><th>Six Months Ended June 30,</th></tr>'
        b'<tr><td></td><td colspan="3">(In millions)</td></tr>',
    ).replace(
        b'<tr><td></td><th>June 30, 2024</th><th>2024-06-30</th></tr>',
        b'<tr><td></td><th>2024</th><th>2023</th><th>2024</th></tr>',
    ).replace(
        b'<xbrli:unit id="usd">',
        b'<xbrli:context id="comparative">'
        b'<xbrli:entity><xbrli:identifier scheme="http://www.sec.gov/CIK">0001234567</xbrli:identifier></xbrli:entity>'
        b'<xbrli:period><xbrli:startDate>2023-04-01</xbrli:startDate><xbrli:endDate>2023-06-30</xbrli:endDate>'
        b'</xbrli:period></xbrli:context><xbrli:unit id="usd">',
    ).replace(
        b'<td><ix:nonfraction name="us-gaap:Revenues" contextref="ytd"',
        b'<td><ix:nonfraction name="us-gaap:Revenues" contextref="comparative" unitref="usd"'
        b' format="ixt:num-dot-decimal" scale="6">1,050</ix:nonfraction></td>'
        b'<td><ix:nonfraction name="us-gaap:Revenues" contextref="ytd"',
    )
    return original.replace(b'<td>70</td><td>100</td>', b'<td>70</td><td>50</td><td>100</td>')


def test_original_grouped_quarter_header_spans_the_individual_year_and_reopens_both() -> None:
    original = _grouped_quarter_statement()
    result = _verify(original)
    assert result["status"] == "answered"
    assert [
        (period["header"], period["disposition"], period["inline_start"]) for period in result["periods"]
    ] == [
        ("Three Months Ended June 30, 2024", "requested_quarter", "2024-04-01"),
        ("Three Months Ended June 30, 2023", "other_reporting_end", "2023-04-01"),
        ("Six Months Ended June 30, 2024", "year_to_date_or_annual", "2024-01-01"),
    ]
    assert result["fact"]["locators"]["unit_header"]["cell"] == 2
    excerpt = citation_text(original, sha256(original).hexdigest(), result["citations"][0])
    assert "Three Months Ended June 30,\n2024" in excerpt and "(In millions)" in excerpt
    assert "2024-04-01\n2024-06-30" in excerpt and "1,200" in excerpt
    assert "1,050" not in excerpt and "2,100" not in excerpt


@pytest.mark.parametrize("context", [b"comparative", b"ytd"])
def test_grouped_quarter_header_cannot_override_conflicting_inline_interval(context: bytes) -> None:
    original = _grouped_quarter_statement().replace(b'contextref="quarter"', b'contextref="' + context + b'"')
    result = _verify(original)
    assert result["status"] == "evidence_unavailable"
    assert result["reason"] == "quarter_verification"
    assert result["fact"]["status"] == "provisional"
    assert result["fact"]["reporting_period"]["start"] is None


def test_quarter_does_not_borrow_a_year_spanning_another_duration() -> None:
    original = _grouped_quarter_statement().replace(
        b"<th>2024</th><th>2023</th><th>2024</th>",
        b'<th></th><th colspan="2">2024</th>',
    )
    result = _verify(original)
    assert result["reason"] == "direct_quarter_unavailable"
    assert all(period["disposition"] != "requested_quarter" for period in result["periods"])


@pytest.mark.parametrize(
    ("kwargs", "reason", "fact"),
    [
        ({"duration": "Six Months Ended"}, "direct_quarter_unavailable", False),
        ({"duration": "Three or Six Months Ended"}, "direct_quarter_unavailable", False),
        ({"duration": "First Quarter Three Months Ended"}, "direct_quarter_unavailable", False),
        ({"date_label": "June 30, 2023"}, "direct_quarter_unavailable", False),
        ({"date_label": "June 30, 2024 and June 30, 2023"}, "direct_quarter_unavailable", False),
        ({"duration": "Three Months Ended and Six Months Ended"}, "direct_quarter_unavailable", False),
        ({"duplicate": True}, "ambiguous_quarter", False),
        ({"context": "ytd"}, "quarter_verification", True),
        ({"quarter_start": "2024-04-02"}, "quarter_verification", True),
        ({"dimension": "<xbrli:segment>Business line</xbrli:segment>"}, "quarter_verification", True),
        ({"scale": "3"}, "quarter_verification", True),
        ({"notes": False}, "quarter_verification", True),
        ({"metric": "Revenue (Note 2)"}, "quarter_verification", True),
    ],
)
def test_evidence_gaps_preserve_supported_original_evidence(kwargs: dict[str, Any], reason: str, fact: bool) -> None:
    original = _synthetic(**kwargs)
    result = _verify(original)
    assert result["status"] == "evidence_unavailable"
    assert result["reason"] == reason
    assert ("fact" in result) is fact
    if fact:
        assert result["fact"]["status"] == "provisional"
    assert result["citations"]
    assert all(citation_text(original, sha256(original).hexdigest(), c) for c in result["citations"])


def test_original_cover_year_quarter_issuer_and_hash_must_agree() -> None:
    original = _synthetic()
    assert quarterly_cover_matches(original, fiscal_year=2024, fiscal_quarter=2, cik="1234567")
    invalid_requests: list[dict[str, Any]] = [
        {"issuer": "SOME OTHER ISSUER"}, {"year": 2025}, {"quarter": 3}, {"cik": "7654321"},
    ]
    for bad in invalid_requests:
        assert _verify(original, **bad)["reason"] == "fiscal_cover"
    assert verify_quarterly_revenue(original, source_hash="bad", issuer="EXM",
                                    fiscal_year=2024, fiscal_quarter=2)["reason"] == "original_identity"


def test_week_based_quarter_uses_actual_interval() -> None:
    original = _synthetic(duration="Fourteen Weeks Ended", date_label="August 4, 2024",
                          quarter_start="2024-04-29", quarter_end="2024-08-04")
    result = _verify(original)
    assert result["status"] == "answered"
    assert result["fact"]["reporting_period"]["start"] == "2024-04-29"
    assert result["fact"]["reporting_period"]["end"] == "2024-08-04"


def test_annual_totals_do_not_become_q4_by_subtraction() -> None:
    original = _synthetic(form="10-K", focus="FY", duration="Year Ended", date_label="December 31, 2024",
                          quarter_start="2024-01-01", quarter_end="2024-12-31")
    assert quarterly_cover_matches(original, fiscal_year=2024, fiscal_quarter=4, cik="1234567")
    result = _verify(original, quarter=4)
    assert result["reason"] == "direct_quarter_unavailable"
    assert "directly reported fourth-quarter" in result["message"]
    assert "fact" not in result
    assert result["citations"]


def test_preserved_nvidia_annual_filing_has_no_direct_fy2025_fourth_quarter() -> None:
    original = gzip.decompress(Path("artifacts/phase06/originals/nvda-20250126.htm.gz").read_bytes())
    result = _verify(original, issuer="NVIDIA", year=2025, quarter=4, cik="1045810")
    assert result["status"] == "evidence_unavailable"
    assert result["reason"] == "direct_quarter_unavailable"
    assert any("annual" in period["disposition"] or period["inline_end"] == "2025-01-26"
               for period in result["periods"])


def test_preserved_badger_meter_quarter_binds_the_original_net_sales_cell_and_notes() -> None:
    original = gzip.decompress(Path("tests/fixtures/bmi-20240930.htm.gz").read_bytes())
    source_hash = sha256(original).hexdigest()
    assert source_hash == "a90f65f71b129d3170cc601b1ff625c6081053f92e281b468c8c6b2787c16953"
    result = _verify(original, issuer="BMI", year=2024, quarter=3, cik="9092")
    assert result["status"] == "answered"
    fact = result["fact"]
    assert (fact["metric_label"], fact["raw_amount"], fact["normalized_amount"], fact["currency"], fact["scale"]) == (
        "Net sales", "208,438", "208438000", "USD", 1000,
    )
    assert (fact["reporting_period"]["start"], fact["reporting_period"]["end"]) == ("2024-07-01", "2024-09-30")
    assert fact["inline_xbrl"]["fact_element_id"] == "F_288a9cd5-c34f-4cfd-af91-c1f94d1a1a02"
    assert fact["inline_xbrl"]["context_id"] == "C_3c751f2b-a5a5-40bb-98e2-c1bf0138eac8"
    assert result["periods"][1]["disposition"] == "other_reporting_end"
    assert result["periods"][2]["disposition"] == "year_to_date_or_annual"
    cell, *notes = [citation_text(original, source_hash, item) for item in result["citations"]]
    assert "Three Months Ended September 30,\n2024" in cell
    assert "(In thousands except share and per share amounts)" in cell
    assert "2024-07-01\n2024-09-30" in cell and "208,438" in cell
    assert "186,193" not in cell and "621,376" not in cell
    assert any("Note 1 Basis of Presentation" in text and "generally accepted accounting principles" in text
               for text in notes)
    assert any("Note 9 Revenue Recognition" in text and "software as a service" in text
               and "sale of utility and flow instrumentation products" in text for text in notes)


@pytest.mark.parametrize(
    ("file", "source_hash", "issuer", "cik", "year", "quarter", "published", "normalized", "start", "end"),
    [
        ("nvda-20230730.htm.gz", "758308f64946008b2e4e0fc8bec25d1bcd31cd4f85fc08b3597aa42a3d2a73fa",
         "NVIDIA", "1045810", 2024, 2, "13,507", "13507000000", "2023-05-01", "2023-07-30"),
        ("c402-20201231x10k.htm.gz", "0f956165ee5a5f0a445150cbbb47a0af47e70d490550d138aa7d49fb1b8509ed",
         "Graybar Electric Company, Inc.", "205402", 2020, 4, "1,851.6", "1851600000", "2020-10-01", "2020-12-31"),
    ],
)
def test_preserved_sec_originals_report_quarter_with_reopenable_statement_and_notes(
    file: str, source_hash: str, issuer: str, cik: str, year: int, quarter: int, published: str,
    normalized: str, start: str, end: str,
) -> None:
    original = gzip.decompress(Path("artifacts/phase06/quarterly-ask", file).read_bytes())
    assert sha256(original).hexdigest() == source_hash
    result = _verify(original, issuer=issuer, year=year, quarter=quarter, cik=cik)
    assert result["status"] == "answered"
    fact = result["fact"]
    assert (fact["raw_amount"], Decimal(fact["normalized_amount"]), fact["currency"], fact["scale"]) == (
        published, Decimal(normalized), "USD", 1000000,
    )
    assert (fact["reporting_period"]["start"], fact["reporting_period"]["end"]) == (start, end)
    assert any(period["disposition"] == "other_reporting_end" for period in result["periods"])
    excerpts = [citation_text(original, source_hash, item) for item in result["citations"]]
    assert all(text in excerpts[0] for text in (published, "million", "iso4217:USD", start, end))
    assert len(excerpts) > 2
    if issuer == "NVIDIA":
        assert "20,699" not in excerpts[0]
        assert "Three Months Ended" in excerpts[0]
        assert "13-week quarters" in "\n".join(excerpts)
        assert any(period["disposition"] == "year_to_date_or_annual"
                   and period["inline_start"] == "2023-01-30" for period in result["periods"])
    else:
        assert "For the Quarter Ended" in excerpts[0]
        assert "Sales revenue is recognized" in "\n".join(excerpts)
