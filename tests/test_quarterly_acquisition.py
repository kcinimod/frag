"""Exercise quarterly acquisition with labeled synthetic SEC responses."""

import json
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from typing import Any

import pytest

from frag import sec
from frag.filing_acquisition import FilingAcquisitionError
from frag.quarterly_acquisition import acquire_quarterly_filing
from frag.store import SourceStore
from frag.trace import QuestionTrace

CIK = "0001045810"
ACCESSION = "0001045810-23-000175"
SUBMISSIONS = f"{sec.SUBMISSIONS_URL}/CIK{CIK}.json"
DOCUMENT = "nvidia-synthetic-quarter.htm"
URL = f"{sec.ARCHIVES_URL}/1045810/000104581023000175/{DOCUMENT}"
AGENT = "FRAG controlled quarterly acquisition test contact@example.invalid"


def _synthetic_cover(
    *, fiscal_year: int = 2024, focus: str = "Q2", cik: str = CIK, form: str = "10-Q", end: str = "2023-07-30",
) -> bytes:
    return f"""<!doctype html>
<html><body>
<p>Synthetic acquisition fixture</p>
<div style="display:none"><ix:header><ix:hidden>
<ix:nonnumeric name="dei:EntityCentralIndexKey" contextRef="fiscal">{cik}</ix:nonnumeric>
<ix:nonnumeric name="dei:DocumentFiscalYearFocus" contextRef="fiscal">{fiscal_year}</ix:nonnumeric>
<ix:nonnumeric name="dei:DocumentFiscalPeriodFocus" contextRef="fiscal">{focus}</ix:nonnumeric>
</ix:hidden><ix:resources>
<xbrli:context id="fiscal">
  <xbrli:entity><xbrli:identifier scheme="http://www.sec.gov/CIK">{cik}</xbrli:identifier></xbrli:entity>
  <xbrli:period><xbrli:startDate>2023-01-30</xbrli:startDate><xbrli:endDate>{end}</xbrli:endDate></xbrli:period>
</xbrli:context>
</ix:resources></ix:header></div>
<p>FORM <ix:nonnumeric name="dei:DocumentType" contextRef="fiscal">{form}</ix:nonnumeric></p>
<p>For the reporting period ended <ix:nonnumeric name="dei:DocumentPeriodEndDate" contextRef="fiscal">{end}</ix:nonnumeric></p>
<p><ix:nonnumeric name="dei:EntityRegistrantName" contextRef="fiscal">NVIDIA CORP</ix:nonnumeric></p>
<p><ix:nonnumeric name="dei:TradingSymbol" contextRef="fiscal">NVDA</ix:nonnumeric></p>
</body></html>""".encode()


def _filing_row(
    *, form: str = "10-Q", report_date: str = "2023-07-30", filing_date: str = "2023-08-28",
    accession: str = ACCESSION, document: str = DOCUMENT,
) -> dict[str, str]:
    return {
        "form": form, "filingDate": filing_date, "reportDate": report_date,
        "accessionNumber": accession, "primaryDocument": document,
    }


def _column_records(*rows: dict[str, str]) -> dict[str, list[str]]:
    return {key: [row[key] for row in rows] for key in _filing_row()}


def _routes(original: bytes, *, rows: tuple[dict[str, str], ...] | None = None) -> dict[str, bytes]:
    filing_rows = (_filing_row(),) if rows is None else rows
    recent = _column_records(*filing_rows)
    return {
        sec.TICKER_INDEX_URL: json.dumps({
            "0": {"ticker": "NVDA", "title": "NVIDIA CORP", "cik_str": 1045810},
        }).encode(),
        SUBMISSIONS: json.dumps({"name": "NVIDIA CORP", "filings": {"recent": recent}}).encode(),
        URL: original,
    }


def _serve(monkeypatch: pytest.MonkeyPatch, routes: dict[str, bytes]) -> list[str]:
    calls: list[str] = []

    def fetch(url: str, agent: str, content_types: frozenset[str]) -> bytes:
        assert agent == AGENT
        assert content_types == (sec.HTML_TYPES if url.startswith(sec.ARCHIVES_URL) else sec.JSON_TYPES)
        calls.append(url)
        return routes[url]

    monkeypatch.setattr(sec, "_fetch_response", fetch)
    return calls


def test_cold_noncalendar_quarter_and_offline_reuse_have_same_preserved_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = _synthetic_cover()
    calls = _serve(monkeypatch, _routes(original))
    store = SourceStore(tmp_path / "store")
    events: list[dict[str, Any]] = []
    trace = QuestionTrace(events.append, perf_counter, question="NVIDIA Q2 FY2024 revenue", scope="collection", mode="test")

    cold = acquire_quarterly_filing(store, "NVIDIA", 2024, 2, user_agent=AGENT, trace=trace)

    assert calls == [sec.TICKER_INDEX_URL, SUBMISSIONS, URL]
    assert cold["source_hash"] == sha256(original).hexdigest()
    assert cold["accession"] == ACCESSION
    assert cold["cik"] == CIK
    assert cold["provenance"]["kind"] == "sec_download"
    assert store.inspect_with_original(cold["source_id"])[1] == original

    calls = _serve(monkeypatch, {})
    assert acquire_quarterly_filing(store, "NVDA", 2024, 2, trace=trace) == cold
    assert acquire_quarterly_filing(store, "1045810", 2024, 2) == cold
    assert acquire_quarterly_filing(store, "NVIDIA Corporation", 2024, 2) == cold
    assert calls == []
    assert len(store.inspect_sources()) == 1
    started = [event["stage"]["input"] for event in events if event["type"] == "stage-start"]
    assert started[0] == {"issuer": "NVIDIA", "fiscal_year": 2024, "fiscal_quarter": 2}
    finished = [event["stage"]["output"] for event in events if event["type"] == "stage-finish"]
    assert [output["status"] for output in finished] == ["downloaded", "reused"]
    assert all(output["source_id"] == cold["source_id"] for output in finished)
    assert all(output["cik"] == CIK for output in finished)


@pytest.mark.parametrize(("year", "focus", "cik", "form", "report_date"), [
    (2023, "Q2", CIK, "10-Q", "2023-07-30"),
    (2024, "Q3", CIK, "10-Q", "2023-07-30"),
    (2024, "", CIK, "10-Q", "2023-07-30"),
    (2024, "Q2", "0000000042", "10-Q", "2023-07-30"),
    (2024, "Q2", CIK, "10-K", "2023-07-30"),
    (2024, "Q2", CIK, "10-Q", "2023-07-31"),
])
def test_nearby_edgar_candidates_require_a_matching_original_cover(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, year: int, focus: str, cik: str, form: str, report_date: str,
) -> None:
    original = _synthetic_cover(fiscal_year=year, focus=focus, cik=cik, form=form)
    calls = _serve(monkeypatch, _routes(original, rows=(_filing_row(report_date=report_date),)))
    store = SourceStore(tmp_path / "store")

    with pytest.raises(FilingAcquisitionError, match="Could not verify an original SEC 10-Q") as error:
        acquire_quarterly_filing(store, "NVIDIA", 2024, 2, user_agent=AGENT)

    assert error.value.status == "evidence_unavailable"
    assert calls == [sec.TICKER_INDEX_URL, SUBMISSIONS, URL]
    assert not store.root.exists()


def test_fourth_quarter_can_preserve_an_annual_original_without_revenue_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = _synthetic_cover(form="10-K", focus="FY", end="2024-01-28")
    calls = _serve(monkeypatch, _routes(original, rows=(
        _filing_row(form="10-K", report_date="2024-01-28", filing_date="2024-02-21"),
        _filing_row(accession="0001045810-23-000176", document="another-synthetic-quarter.htm"),
    )))
    store = SourceStore(tmp_path / "store")

    source = acquire_quarterly_filing(store, "1045810", 2024, 4, user_agent=AGENT)

    assert calls == [SUBMISSIONS, URL]
    assert source["form"] == "10-K"
    assert source["facts"] == []
    assert store.inspect_with_original(source["source_id"])[1] == original


def test_competing_matching_filings_require_clarification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = _synthetic_cover()
    alternative_document = "alternate-synthetic-quarter.htm"
    routes = _routes(original, rows=(
        _filing_row(), _filing_row(accession="0001045810-23-000176", document=alternative_document),
    ))
    routes[f"{sec.ARCHIVES_URL}/1045810/000104581023000176/{alternative_document}"] = original + b"<!-- alternate -->"
    _serve(monkeypatch, routes)
    store = SourceStore(tmp_path / "store")

    with pytest.raises(FilingAcquisitionError, match="More than one SEC filing") as error:
        acquire_quarterly_filing(store, "NVIDIA", 2024, 2, user_agent=AGENT)

    assert error.value.status == "clarify"
    assert not store.root.exists()


def test_archived_submission_is_checked_against_the_original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = _synthetic_cover()
    history = f"CIK{CIK}-submissions-001.json"
    routes = _routes(original, rows=())
    submissions = json.loads(routes[SUBMISSIONS])
    submissions["filings"]["files"] = [{"name": history, "filingFrom": "2010-01-01", "filingTo": "2023-12-31"}]
    routes[SUBMISSIONS] = json.dumps(submissions).encode()
    history_url = f"{sec.SUBMISSIONS_URL}/{history}"
    routes[history_url] = json.dumps(_column_records(_filing_row())).encode()
    calls = _serve(monkeypatch, routes)

    source = acquire_quarterly_filing(SourceStore(tmp_path / "store"), "NVIDIA", 2024, 2, user_agent=AGENT)

    assert source["source_hash"] == sha256(original).hexdigest()
    assert calls == [sec.TICKER_INDEX_URL, SUBMISSIONS, history_url, URL]


def test_invalid_quarter_stops_before_acquisition(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _serve(monkeypatch, {})
    store = SourceStore(tmp_path / "store")

    with pytest.raises(FilingAcquisitionError, match="quarter from Q1 to Q4") as error:
        acquire_quarterly_filing(store, "NVDA", 2024, 0, user_agent=AGENT)

    assert error.value.status == "clarify"
    assert not calls
    assert not store.root.exists()
