"""Exercise question-driven SEC acquisition with labeled synthetic HTTP responses."""

import gzip
import json
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest

from frag import sec
from frag.filing_acquisition import FilingAcquisitionError, acquire_annual_filing
from frag.store import SourceStore
from frag.web import create_app

CIK = "0001045810"
ACCESSION = "0001045810-24-000017"
SUBMISSIONS = f"{sec.SUBMISSIONS_URL}/CIK{CIK}.json"
URL = f"{sec.ARCHIVES_URL}/1045810/000104581024000017/nvda-synthetic.htm"
AGENT = "FRAG controlled acquisition test contact@example.invalid"


def _synthetic_cover(fiscal_year: int, *, cik: str = CIK) -> bytes:
    return f"""<!doctype html>
<html><body>
<ix:nonnumeric name="dei:DocumentType">10-K</ix:nonnumeric>
<ix:nonnumeric name="dei:EntityRegistrantName">NVIDIA CORP</ix:nonnumeric>
<ix:nonnumeric name="dei:EntityCentralIndexKey">{cik}</ix:nonnumeric>
<ix:nonnumeric name="dei:TradingSymbol">NVDA</ix:nonnumeric>
<ix:nonnumeric name="dei:DocumentPeriodEndDate">2024-01-28</ix:nonnumeric>
<ix:nonnumeric name="dei:DocumentFiscalYearFocus" contextRef="fiscal">{fiscal_year}</ix:nonnumeric>
<xbrli:context id="fiscal">
  <xbrli:entity><xbrli:identifier scheme="https://www.sec.gov/CIK">{cik}</xbrli:identifier></xbrli:entity>
  <xbrli:period><xbrli:startDate>2023-01-30</xbrli:startDate><xbrli:endDate>2024-01-28</xbrli:endDate></xbrli:period>
</xbrli:context>
</body></html>""".encode()


def _submissions(*, report_date: str = "2024-01-28", form: str = "10-K") -> dict[str, Any]:
    return {"name": "NVIDIA CORP", "filings": {"recent": {
        "form": [form], "filingDate": ["2024-02-21"], "reportDate": [report_date],
        "accessionNumber": [ACCESSION], "primaryDocument": ["nvda-synthetic.htm"],
    }}}


def _routes(original: bytes, submissions: dict[str, Any] | None = None) -> dict[str, bytes]:
    return {
        sec.TICKER_INDEX_URL: json.dumps({
            "0": {"ticker": "NVDA", "title": "NVIDIA CORP", "cik_str": 1045810},
        }).encode(),
        SUBMISSIONS: json.dumps(_submissions() if submissions is None else submissions).encode(),
        URL: original,
    }


def _serve(monkeypatch: pytest.MonkeyPatch, routes: dict[str, bytes]) -> list[str]:
    calls = []

    def fetch(url: str, agent: str, content_types: frozenset[str]) -> bytes:
        assert agent == AGENT
        assert content_types == (sec.HTML_TYPES if url.startswith(sec.ARCHIVES_URL) else sec.JSON_TYPES)
        calls.append(url)
        return routes[url]

    monkeypatch.setattr(sec, "_fetch_response", fetch)
    return calls


def test_nvidia_lookup_uses_cover_fiscal_year_then_reuses_original_offline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # FY2023 deliberately closes in January 2024 in this synthetic control.
    original = _synthetic_cover(2023)
    requests = _serve(monkeypatch, _routes(original))
    store = SourceStore(tmp_path / "store")

    first = acquire_annual_filing(store, "NVIDIA", 2023, AGENT)
    assert requests == [sec.TICKER_INDEX_URL, SUBMISSIONS, URL]
    assert first["accession"] == ACCESSION
    assert first["source_hash"] == sha256(original).hexdigest()
    assert first["provenance"]["kind"] == "sec_download"
    assert store.inspect_with_original(first["source_id"])[1] == original

    def offline(*args: object) -> bytes:
        raise AssertionError("A cached filing must require no network call.")

    monkeypatch.setattr(sec, "_fetch_response", offline)
    assert acquire_annual_filing(store, "NVDA", 2023, None) == first
    assert len(store.inspect_sources()) == 1


def test_collection_route_downloads_after_intent_validation_and_reuses_the_same_original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = _synthetic_cover(2023)
    requests = _serve(monkeypatch, _routes(original))
    monkeypatch.setenv("SEC_USER_AGENT", AGENT)
    store = SourceStore(tmp_path / "store")

    def interpret(payload: dict[str, Any]) -> str:
        question = payload["messages"][-1]["content"]
        if "FY2023" not in question:
            return json.dumps({
                "operation": "clarify", "issuer": None, "years": [], "equal_length": False,
                "clarification": "year",
            })
        return json.dumps({
            "operation": "lookup", "issuer": "NVDA" if "NVDA" in question else "NVIDIA",
            "years": [2023], "equal_length": False, "clarification": None,
        })

    client = create_app(store, tmp_path, intent_model=interpret).test_client()

    def ask(question: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        response = client.post("/api/collection/lookup", json={"question": question, "trace": "stream"},
                               headers={"X-Frag-Ask": "1"})
        assert response.status_code == 200
        assert response.mimetype == "application/x-ndjson"
        events = [json.loads(line) for line in response.get_data(as_text=True).splitlines()]
        outcome: dict[str, Any] = events[-1]["outcome"]
        return outcome, [event["stage"] for event in events if event["type"] == "stage-finish"]

    clarify, stages = ask("NVIDIA revenue")
    assert clarify["status"] == "clarify"
    assert all(stage["kind"] != "acquire_filing" for stage in stages)
    assert requests == []
    assert not store.root.exists()

    cold, stages = ask("NVIDIA FY2023 revenue")
    assert [stage["kind"] for stage in stages[:4]] == [
        "resolve_request", "acquire_filing", "prepare_annual_evidence", "load_scope",
    ]
    assert stages[1]["output"]["status"] == "downloaded"
    assert cold["request"]["fiscal_year"] == 2023
    # The synthetic cover has no revenue statement. Acquisition alone must not release an amount.
    assert cold["status"] == "evidence_unavailable"
    assert requests == [sec.TICKER_INDEX_URL, SUBMISSIONS, URL]
    sources = store.inspect_sources()
    assert len(sources) == 1
    assert sources[0]["source_hash"] == sha256(original).hexdigest()

    requests.clear()
    monkeypatch.delenv("SEC_USER_AGENT")
    warm, stages = ask("What did NVDA report in revenue for FY2023?")
    assert warm == cold
    assert stages[1]["output"]["status"] == "reused"
    assert requests == []


def test_explicit_original_fiscal_year_precedes_conflicting_inline_cover_focus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    naming = (
        b"<p>Our fiscal years ended January 28, 2024 and January 29, 2023, are "
        b"referred to herein as fiscal 2024 and fiscal 2023, respectively.</p>"
    )
    original = _synthetic_cover(2023).replace(b"</body>", naming + b"</body>")
    _serve(monkeypatch, _routes(original))
    store = SourceStore(tmp_path / "store")

    with pytest.raises(FilingAcquisitionError, match="Could not verify an original SEC 10-K"):
        acquire_annual_filing(store, "NVIDIA", 2023, AGENT)
    assert not store.root.exists()
    acquired = acquire_annual_filing(store, "NVIDIA", 2024, AGENT)
    assert acquired["accession"] == ACCESSION
    assert acquire_annual_filing(store, "NVIDIA", 2024, None) == acquired


@pytest.mark.parametrize(("fiscal_year", "cik", "report_date"), [
    (2024, CIK, "2024-01-28"),
    (2023, "0000000001", "2024-01-28"),
    (2023, CIK, "2024-01-29"),
])
def test_cannot_acquire_cover_for_wrong_year_issuer_or_report_date(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fiscal_year: int, cik: str, report_date: str,
) -> None:
    _serve(monkeypatch, _routes(_synthetic_cover(fiscal_year, cik=cik), _submissions(report_date=report_date)))
    store = SourceStore(tmp_path / "store")
    with pytest.raises(FilingAcquisitionError, match="Could not verify an original SEC 10-K") as error:
        acquire_annual_filing(store, "NVIDIA", 2023, AGENT)
    assert error.value.status == "evidence_unavailable"
    assert not store.root.exists()


def test_ambiguous_issuer_stops_before_submissions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    requests = _serve(monkeypatch, {sec.TICKER_INDEX_URL: json.dumps({
        "0": {"ticker": "NVDA", "title": "NVIDIA CORP", "cik_str": 1045810},
        "1": {"ticker": "TEST", "title": "NVIDIA LTD", "cik_str": 42},
    }).encode()})
    with pytest.raises(FilingAcquisitionError, match="More than one SEC issuer") as error:
        acquire_annual_filing(SourceStore(tmp_path / "store"), "NVIDIA", 2023, AGENT)
    assert error.value.status == "clarify"
    assert requests == [sec.TICKER_INDEX_URL]


def test_competing_annual_filings_require_an_explicit_selection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    second_accession = "0001045810-24-000018"
    second_url = f"{sec.ARCHIVES_URL}/1045810/000104581024000018/nvda-alternate.htm"
    submissions = _submissions()
    rows = submissions["filings"]["recent"]
    for key, value in {
        "form": "10-K", "filingDate": "2024-02-22", "reportDate": "2024-01-28",
        "accessionNumber": second_accession, "primaryDocument": "nvda-alternate.htm",
    }.items():
        rows[key].append(value)
    routes = _routes(_synthetic_cover(2023), submissions)
    routes[second_url] = _synthetic_cover(2023) + b"<!-- separate synthetic report -->"
    _serve(monkeypatch, routes)
    store = SourceStore(tmp_path / "store")
    with pytest.raises(FilingAcquisitionError, match="More than one SEC 10-K") as error:
        acquire_annual_filing(store, "NVIDIA", 2023, AGENT)
    assert error.value.status == "clarify"
    assert not store.root.exists()


def test_verified_comparative_in_an_existing_original_can_be_reused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = Path(__file__).resolve().parents[1] / "artifacts/phase06/originals/nvda-20250126.htm.gz"
    store = SourceStore(tmp_path / "store")
    comparative = store.ingest_bytes(gzip.decompress(path.read_bytes()), provenance="local_original")
    requests = _serve(monkeypatch, {})
    assert acquire_annual_filing(store, "NVIDIA", 2023, None)["source_id"] == comparative["source_id"]
    assert not requests


def test_only_annual_forms_can_be_acquired(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    requests = _serve(monkeypatch, _routes(_synthetic_cover(2023), _submissions(form="10-Q")))
    with pytest.raises(FilingAcquisitionError, match="Could not verify an original SEC 10-K"):
        acquire_annual_filing(SourceStore(tmp_path / "store"), "NVIDIA", 2023, AGENT)
    assert requests == [sec.TICKER_INDEX_URL, SUBMISSIONS]


def test_edgar_transport_failure_surfaces_as_evidence_gap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    original_routes = _routes(_synthetic_cover(2023))

    def fetch(url: str, agent: str, content_types: frozenset[str]) -> bytes:
        if url == URL:
            raise OSError("Controlled EDGAR transport failure")
        return original_routes[url]

    monkeypatch.setattr(sec, "_fetch_response", fetch)
    store = SourceStore(tmp_path / "store")
    with pytest.raises(FilingAcquisitionError, match="Controlled EDGAR transport failure") as error:
        acquire_annual_filing(store, "NVIDIA", 2023, AGENT)
    assert error.value.status == "evidence_unavailable"
    assert not store.root.exists()

def test_new_annual_selection_offers_original_cover_identity_and_period(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = _synthetic_cover(2023)
    _serve(monkeypatch, _routes(original))
    store = SourceStore(tmp_path / "store")
    store.discovery_agents = True

    def model(stage: str, payload: dict[str, Any]) -> str:
        assert stage == "ask-discover-filing"
        data = json.loads(payload["messages"][-1]["content"])
        source_id, = data["candidates"]
        candidate = data["candidates"][source_id]
        assert source_id == f"sha256:{sha256(original).hexdigest()}"
        assert candidate["cik"] == CIK
        assert candidate["issuer"] == "NVIDIA CORP"
        assert candidate["trading_symbols"] == ["nvda"]
        assert candidate["period_end"] == "2024-01-28"
        assert candidate["checked_fiscal_year"] == 2023
        return json.dumps({"claims": [source_id]})

    store.annual_review_model = model
    assert acquire_annual_filing(store, "NVIDIA", 2023, AGENT)["source_hash"] == sha256(original).hexdigest()


@pytest.mark.parametrize("confirm", [True, False])
def test_filing_agent_reviews_checked_fiscal_name_after_calendar_year_rejection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, confirm: bool,
) -> None:
    original = _synthetic_cover(2023)
    _serve(monkeypatch, _routes(original))
    store = SourceStore(tmp_path / "store")
    store.discovery_agents = True
    stages = []

    def model(stage: str, payload: dict[str, Any]) -> str:
        stages.append(stage)
        if stage == "ask-discover-filing":
            return '{"claims": []}'
        assert stage == "ask-discover-filing-fiscal-name"
        data = json.loads(payload["messages"][-1]["content"])
        source_id, = data["candidates"]
        candidate = data["candidates"][source_id]
        assert candidate["period_end"] == "2024-01-28"
        assert candidate["checked_fiscal_year"] == data["request"]["fiscal_year"] == 2023
        return json.dumps({"claims": [source_id] if confirm else []})

    store.annual_review_model = model
    if confirm:
        assert acquire_annual_filing(store, "NVIDIA", 2023, AGENT)["source_hash"] == sha256(original).hexdigest()
    else:
        with pytest.raises(FilingAcquisitionError, match="could not select the verified original"):
            acquire_annual_filing(store, "NVIDIA", 2023, AGENT)
    assert stages == ["ask-discover-filing", "ask-discover-filing-fiscal-name"]
