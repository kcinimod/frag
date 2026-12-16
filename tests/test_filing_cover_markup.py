"""Replay two original covers from the opened #211 SEC capture."""

import gzip
import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from typing import Any

import pytest

from frag import sec
from frag.filing_acquisition import FilingAcquisitionError, acquire_annual_filing
from frag.income_html import InlineFact, StatementHTML
from frag.quarterly_acquisition import acquire_quarterly_filing
from frag.store import SourceStore
from frag.trace import QuestionTrace

AGENT = "FRAG controlled cover acquisition test contact@example.invalid"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
CHEMED = sec.FilingMatch(
    "19584", "CHEMED CORP", "0001562762-25-000038", "10-K", "2025-02-28", "2024-12-31",
    f"{sec.ARCHIVES_URL}/19584/000156276225000038/che-20241231x10k.htm",
)
BADGER_METER = sec.FilingMatch(
    "9092", "BADGER METER INC", "0000950170-24-115576", "10-Q", "2024-10-18", "2024-09-30",
    f"{sec.ARCHIVES_URL}/9092/000095017024115576/bmi-20240930.htm",
)


def _submissions_url(match: sec.FilingMatch) -> str:
    return f"{sec.SUBMISSIONS_URL}/CIK{match.cik.zfill(10)}.json"


def _serve_filing(
    monkeypatch: pytest.MonkeyPatch, match: sec.FilingMatch, ticker: str, original: bytes,
) -> list[str]:
    # Controlled SEC metadata contains only the captured candidate under test.
    routes = {
        sec.TICKER_INDEX_URL: json.dumps({
            "0": {"ticker": ticker, "title": match.company, "cik_str": int(match.cik)},
        }).encode(),
        _submissions_url(match): json.dumps({
            "name": match.company,
            "filings": {"recent": {
                "form": [match.form],
                "filingDate": [match.filing_date],
                "reportDate": [match.report_date],
                "accessionNumber": [match.accession],
                "primaryDocument": [match.source_url.rsplit("/", 1)[-1]],
            }},
        }).encode(),
        match.source_url: original,
    }
    calls: list[str] = []

    def fetch(url: str, agent: str, content_types: frozenset[str]) -> bytes:
        assert agent == AGENT
        assert content_types == (sec.HTML_TYPES if url == match.source_url else sec.JSON_TYPES)
        calls.append(url)
        return routes[url]

    monkeypatch.setattr(sec, "_fetch_response", fetch)
    return calls


@pytest.mark.parametrize(("match", "issuer", "ticker", "quarter", "digest"), [
    pytest.param(
        CHEMED, "Chemed", "CHE", None, "0b3f68ea38695dca9e48caf7f4c4c1f9d44245570e6b2ff570510695fe96440b",
        id="chemed-fy2024-split-date",
    ),
    pytest.param(
        BADGER_METER, "Badger Meter", "BMI", 3, "a90f65f71b129d3170cc601b1ff625c6081053f92e281b468c8c6b2787c16953",
        id="badger-meter-q3-fy2024-nested-focus",
    ),
])
def test_captured_cover_acquisition_and_offline_reuse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, match: sec.FilingMatch, issuer: str,
    ticker: str, quarter: int | None, digest: str,
) -> None:
    # Gzipped originals come from expanded/runner/payloads/ in #211 capture.zip.
    name = match.source_url.rsplit("/", 1)[-1]
    original = gzip.decompress((FIXTURES / f"{name}.gz").read_bytes())
    assert sha256(original).hexdigest() == digest
    calls = _serve_filing(monkeypatch, match, ticker, original)
    store = SourceStore(tmp_path / "store")
    events: list[dict[str, Any]] = []
    trace = QuestionTrace(events.append, perf_counter, question=f"{issuer} revenue", scope="collection", mode="test")

    def acquire(agent: str | None) -> dict[str, Any]:
        if quarter is None:
            return acquire_annual_filing(store, issuer, 2024, agent, trace=trace)
        return acquire_quarterly_filing(store, issuer, 2024, quarter, user_agent=agent, trace=trace)

    cold = acquire(AGENT)
    assert calls == [sec.TICKER_INDEX_URL, _submissions_url(match), match.source_url]
    assert cold["source_hash"] == digest
    assert cold["source_url"] == match.source_url
    assert cold["accession"] == match.accession
    assert cold["form"] == match.form
    assert cold["provenance"]["kind"] == "sec_download"
    assert store.inspect_with_original(cold["source_id"])[1] == original

    calls.clear()
    assert acquire(None) == cold
    assert calls == []
    assert len(store.inspect_sources()) == 1
    outputs = [event["stage"]["output"] for event in events if event["type"] == "stage-finish"]
    assert [(output["status"], output["source_id"]) for output in outputs] == [
        ("downloaded", cold["source_id"]), ("reused", cold["source_id"]),
    ]


def test_nested_fiscal_year_keeps_its_own_attributes_and_the_outer_date_text() -> None:
    document = StatementHTML(inventory=True)
    document.feed(
        '<p><ix:nonnumeric name="dei:DocumentPeriodEndDate" id="date" contextRef="cover">'
        'September 30, <span><ix:nonnumeric name="dei:DocumentFiscalYearFocus" id="year" '
        'contextRef="focus">2024</ix:nonnumeric></span></ix:nonnumeric></p>'
    )
    document.close()
    [period] = document.cover_facts["dei:documentperiodenddate"]
    [focus] = document.cover_facts["dei:documentfiscalyearfocus"]
    assert period.text == "September 30, 2024"
    assert focus.text == "2024"
    assert isinstance(focus, InlineFact)
    assert (focus.attrs["id"], focus.attrs["contextref"]) == ("year", "focus")
    assert period.position < focus.position


YEAR_FRAGMENT = '<ix:continuation id="year"><span>, 20</span><span>24</span></ix:continuation>'
SYNTHETIC = sec.FilingMatch(
    "1045810", "SYNTHETIC ISSUER", "0001045810-25-000001", "10-K", "2025-02-28", "2024-12-31",
    f"{sec.ARCHIVES_URL}/1045810/000104581025000001/synthetic-cover.htm",
)


def _synthetic_split_cover(
    continuation: str, context_end: str, *, form: str = "10-K", focus: str = "FY",
) -> bytes:
    return f"""<!doctype html>
<html><body>
<div style="display:none"><ix:header><ix:hidden>
<ix:nonnumeric name="dei:EntityCentralIndexKey" contextRef="fiscal">0001045810</ix:nonnumeric>
<ix:nonnumeric name="dei:DocumentFiscalYearFocus" contextRef="fiscal">2024</ix:nonnumeric>
<ix:nonnumeric name="dei:DocumentFiscalPeriodFocus" contextRef="fiscal">{focus}</ix:nonnumeric>
</ix:hidden><ix:resources><xbrli:context id="fiscal">
<xbrli:entity><xbrli:identifier scheme="http://www.sec.gov/CIK">0001045810</xbrli:identifier></xbrli:entity>
<xbrli:period><xbrli:startDate>2024-01-01</xbrli:startDate><xbrli:endDate>{context_end}</xbrli:endDate></xbrli:period>
</xbrli:context></ix:resources></ix:header></div>
<p><ix:nonnumeric name="dei:DocumentType" contextRef="fiscal">{form}</ix:nonnumeric></p>
<p><ix:nonnumeric name="dei:EntityRegistrantName" contextRef="fiscal">SYNTHETIC ISSUER</ix:nonnumeric></p>
<p>For the reporting period ended <ix:nonnumeric name="dei:DocumentPeriodEndDate" contextRef="fiscal"
   format="ixt:datemonthdayyearen" continuedAt="year"><span>December 31</span></ix:nonnumeric>{continuation}</p>
</body></html>""".encode()


@pytest.mark.parametrize(("continuation", "context_end", "report_date"), [
    pytest.param("", "2024-12-31", "2024-12-31", id="missing-continuation"),
    pytest.param(f"<span hidden>{YEAR_FRAGMENT}</span>", "2024-12-31", "2024-12-31", id="hidden-continuation"),
    pytest.param(YEAR_FRAGMENT * 2, "2024-12-31", "2024-12-31", id="ambiguous-continuation-id"),
    pytest.param(YEAR_FRAGMENT, "2024-12-30", "2024-12-31", id="conflicting-fiscal-context"),
    pytest.param(YEAR_FRAGMENT, "2024-12-31", "2024-12-30", id="conflicting-edgar-report-date"),
])
def test_annual_acquisition_rejects_unsubstantiated_split_cover_date(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, continuation: str, context_end: str, report_date: str,
) -> None:
    match = replace(SYNTHETIC, report_date=report_date)
    calls = _serve_filing(monkeypatch, match, "SYN", _synthetic_split_cover(continuation, context_end))
    store = SourceStore(tmp_path / "store")

    with pytest.raises(FilingAcquisitionError, match="Could not verify an original SEC 10-K") as error:
        acquire_annual_filing(store, "SYN", 2024, AGENT)

    assert error.value.status == "evidence_unavailable"
    assert calls == [sec.TICKER_INDEX_URL, _submissions_url(match), match.source_url]
    assert not store.root.exists()


def test_annual_acquisition_accepts_matching_synthetic_split_cover(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = _synthetic_split_cover(YEAR_FRAGMENT, "2024-12-31")
    _serve_filing(monkeypatch, SYNTHETIC, "SYN", original)
    store = SourceStore(tmp_path / "store")

    source = acquire_annual_filing(store, "SYN", 2024, AGENT)

    assert store.inspect_with_original(source["source_id"])[1] == original


def test_quarterly_acquisition_rejects_unlinked_year_in_the_same_cover_block(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    unlinked_year = YEAR_FRAGMENT.replace('id="year"', 'id="different-year"')
    original = _synthetic_split_cover(unlinked_year, "2024-12-31", form="10-Q", focus="Q3")
    match = replace(SYNTHETIC, form="10-Q")
    calls = _serve_filing(monkeypatch, match, "SYN", original)
    store = SourceStore(tmp_path / "store")

    with pytest.raises(FilingAcquisitionError, match="Could not verify an original SEC 10-Q") as error:
        acquire_quarterly_filing(store, "SYN", 2024, 3, user_agent=AGENT)

    assert error.value.status == "evidence_unavailable"
    assert calls == [sec.TICKER_INDEX_URL, _submissions_url(match), match.source_url]
    assert not store.root.exists()
