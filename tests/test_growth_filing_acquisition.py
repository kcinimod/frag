"""Exercise collection growth acquisition against controlled SEC responses."""

import json
from copy import deepcopy
from functools import partial
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest
from test_filing_acquisition import AGENT, CIK, SUBMISSIONS, _serve, _synthetic_cover
from test_nvidia_revenue import original_bytes

from frag import cli, sec
from frag.collection import ask_collection, replay_collection
from frag.filing_acquisition import acquire_annual_filing
from frag.store import SourceError, SourceStore
from frag.web import create_app

NEW_DOCUMENT = "nvda-20250126.htm"
NEW_ACCESSION = "0001045810-25-000023"
NEW_URL = f"{sec.ARCHIVES_URL}/1045810/000104581025000023/{NEW_DOCUMENT}"
OLD_DOCUMENT = "nvda-synthetic-2010.htm"
OLD_ACCESSION = "0001045810-10-000015"
OLD_URL = f"{sec.ARCHIVES_URL}/1045810/000104581010000015/{OLD_DOCUMENT}"


def _question(prior: int, current: int = 2025) -> str:
    return f"What was NVIDIA's reported consolidated revenue growth from FY{prior} to FY{current}?"


def _model(prior: int, current: int = 2025) -> Any:
    def interpret(_: dict[str, Any]) -> str:
        return json.dumps({"operation": "growth", "issuer": "NVIDIA", "years": [prior, current],
                           "equal_length": False, "clarification": None})

    return interpret


def _old_cover() -> bytes:
    return (_synthetic_cover(2010).replace(b"2024-01-28", b"2010-01-31")
            .replace(b"2023-01-30", b"2009-02-02").replace(b"<body>", b"<body><!-- Synthetic fixture -->"))


def _routes(newer: bytes, older: bytes | None = None) -> dict[str, bytes]:
    columns = {
        "form": ["10-K"], "filingDate": ["2025-02-26"], "reportDate": ["2025-01-26"],
        "accessionNumber": [NEW_ACCESSION], "primaryDocument": [NEW_DOCUMENT],
    }
    routes = {NEW_URL: newer}
    if older is not None:
        for key, value in zip(columns, ("10-K", "2010-02-28", "2010-01-31", OLD_ACCESSION, OLD_DOCUMENT), strict=True):
            columns[key].append(value)
        routes[OLD_URL] = older
    routes[sec.TICKER_INDEX_URL] = json.dumps({
        "0": {"ticker": "NVDA", "title": "NVIDIA CORP", "cik_str": int(CIK)},
    }).encode()
    routes[SUBMISSIONS] = json.dumps({"name": "NVIDIA CORP", "filings": {"recent": columns}}).encode()
    return routes


def _block_sec(monkeypatch: pytest.MonkeyPatch) -> None:
    def offline(*_: object) -> bytes:
        pytest.fail("An offline growth request contacted SEC.")

    monkeypatch.setattr(sec, "_fetch_response", offline)


def _assert_nvda_growth(result: dict[str, Any], original: bytes) -> None:
    assert result["status"] == "calculated", result
    assert result["percent"] == {"unit": "percent", "value": "114.20"}
    assert [operand["normalized_amount"] for operand in result["operands"]] == ["60922000000", "130497000000"]
    assert all(citation["source_hash"] == sha256(original).hexdigest() for citation in result["citations"])


@pytest.mark.parametrize("nominate_pair", [True, False])
def test_growth_agent_checks_a_comparable_pair_and_replays_offline(
    nominate_pair: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = original_bytes(NEW_DOCUMENT)
    _serve(monkeypatch, _routes(original))
    monkeypatch.setenv("SEC_USER_AGENT", AGENT)
    calls = []

    def review(stage: str, payload: dict[str, Any]) -> str:
        candidates = json.loads(payload["messages"][-1]["content"])["candidates"]
        calls.append(stage)
        return json.dumps({"claims": [next(iter(candidates))] if nominate_pair or stage != "ask-discover-comparable"
                           else []})

    store = SourceStore(tmp_path, annual_review_model=review, discovery_agents=True)
    record: dict[str, Any] = {}
    answer = ask_collection(store, _question(2024), record=record, intent_model=_model(2024),
                            acquire=partial(acquire_annual_filing, user_agent=AGENT))
    assert calls == ["ask-discover-filing", "ask-discover-comparable"]
    if nominate_pair:
        _assert_nvda_growth(answer, original)
    else:
        assert answer["status"] == "evidence_unavailable"
        assert "percent" not in answer
    _block_sec(monkeypatch)
    assert replay_collection(SourceStore(tmp_path), record) == answer
    assert len(calls) == 2


def test_ask_trace_acquires_newer_original_once_and_reuses_both_years_offline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = original_bytes(NEW_DOCUMENT)
    requests = _serve(monkeypatch, _routes(original))
    monkeypatch.setenv("SEC_USER_AGENT", AGENT)
    store = SourceStore(tmp_path / "store")
    client = create_app(store, tmp_path, intent_model=_model(2024)).test_client()

    def ask() -> tuple[dict[str, Any], list[dict[str, Any]]]:
        response = client.post("/api/collection/lookup", json={"question": _question(2024), "trace": "stream"},
                               headers={"X-Frag-Ask": "1"})
        assert response.status_code == 200
        events = [json.loads(line) for line in response.get_data(as_text=True).splitlines()]
        started = {event["stage"]["id"]: event["stage"]["input"] for event in events
                   if event["type"] == "stage-start" and event["stage"]["kind"] == "acquire_filing"}
        return events[-1]["outcome"], [event["stage"] | {"input": started[event["stage"]["id"]]}
                                      for event in events if event["type"] == "stage-finish"
                                      and event["stage"]["kind"] == "acquire_filing"]

    cold, stages = ask()
    _assert_nvda_growth(cold, original)
    assert requests == [sec.TICKER_INDEX_URL, SUBMISSIONS, NEW_URL]
    stage, = stages
    assert stage["input"] == {"issuer": "NVIDIA", "fiscal_year": 2025}
    assert stage["output"]["status"] == "downloaded"
    assert stage["output"]["source_id"] == cold["citations"][0]["source_id"]
    assert store.inspect_with_original(stage["output"]["source_id"])[1] == original
    for citation in cold["citations"][:2]:
        assert client.get(citation["href"]).status_code == 200

    _block_sec(monkeypatch)
    warm, stages = ask()
    assert warm == cold
    assert stages == []


@pytest.mark.parametrize("mode", ["one-pass", "bounded"])
def test_cli_record_replays_acquisition_offline_and_rejects_invalid_year(
    mode: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    original = original_bytes(NEW_DOCUMENT)
    _serve(monkeypatch, _routes(original))
    monkeypatch.setenv("SEC_USER_AGENT", AGENT)
    store = SourceStore(tmp_path / "store")
    record = tmp_path / "growth.json"
    options = ["--store", str(store.root)]

    assert cli.main(["ask-collection", _question(2024), "--mode", mode, "--record", str(record), *options],
                    intent_model=_model(2024)) == 0
    cold = json.loads(capsys.readouterr().out)
    _assert_nvda_growth(cold, original)
    _block_sec(monkeypatch)
    # A subsequent source must not affect the reconstructed acquisition order.
    store.ingest_bytes(_old_cover(), provenance="local_original")
    assert cli.main(["replay-collection", str(record), *options], intent_model=None) == 0
    assert json.loads(capsys.readouterr().out) == cold
    saved = json.loads(record.read_bytes())
    receipt = saved["growth_filing_acquisition"]
    assert receipt["initial_source_ids"] == []
    attempt, = receipt["attempts"]
    assert attempt == {"fiscal_year": 2025, "status": "acquired", "source_id": cold["citations"][0]["source_id"]}
    invalid = deepcopy(saved)
    invalid["growth_filing_acquisition"]["attempts"][0]["fiscal_year"] = 2024
    with pytest.raises(SourceError, match="invalid growth acquisition evidence"):
        replay_collection(store, invalid)


@pytest.mark.parametrize(("saved", "expected_years", "expected_urls"), [
    ("neither", [2025, 2010], [sec.TICKER_INDEX_URL, SUBMISSIONS, NEW_URL, SUBMISSIONS, OLD_URL]),
    ("newer", [2010], [SUBMISSIONS, OLD_URL]),
    ("older", [2025], [SUBMISSIONS, NEW_URL]),
])
def test_acquisition_requests_only_missing_widely_separated_years(
    saved: str, expected_years: list[int], expected_urls: list[str], tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original, older = original_bytes(NEW_DOCUMENT), _old_cover()
    store = SourceStore(tmp_path / "store")
    if saved != "neither":
        store.ingest_bytes(original if saved == "newer" else older, provenance="local_original")
    requests = _serve(monkeypatch, _routes(original, older))
    record: dict[str, Any] = {}
    result = ask_collection(store, _question(2010), intent_model=_model(2010), record=record,
                            acquire=partial(acquire_annual_filing, user_agent=AGENT))

    assert requests == expected_urls
    assert [attempt["fiscal_year"] for attempt in record["growth_filing_acquisition"]["attempts"]] == expected_years
    assert result["status"] == "evidence_unavailable" and result["percent"] is None
    assert [item["fact"]["reporting_period"]["fiscal_year"] for item in result["observations"]] == [2025]
    assert len(store.inspect_sources()) == 2
    _block_sec(monkeypatch)
    assert replay_collection(store, record) == result


def test_failed_acquisition_preserves_verified_companion_and_replays(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = original_bytes(NEW_DOCUMENT)
    store = SourceStore(tmp_path / "store")
    companion = store.ingest_bytes(original, provenance="local_original")
    requests = _serve(monkeypatch, _routes(original))
    record: dict[str, Any] = {}
    result = ask_collection(store, _question(2010), intent_model=_model(2010), record=record,
                            acquire=partial(acquire_annual_filing, user_agent=AGENT))

    assert requests == [SUBMISSIONS]
    assert result["status"] == "evidence_unavailable" and result["percent"] is None
    assert "FY2010 original SEC 10-K unavailable" in result["issues"][0]["detail"]
    observation, = result["observations"]
    assert observation["citation"]["source_id"] == companion["source_id"]
    assert observation["fact"]["normalized_amount"] == "130497000000"
    attempt, = record["growth_filing_acquisition"]["attempts"]
    assert attempt["fiscal_year"] == 2010 and attempt["outcome"]["status"] == "evidence_unavailable"
    _block_sec(monkeypatch)
    store.ingest_bytes(_old_cover(), provenance="local_original")
    assert replay_collection(store, record) == result


def test_saved_historical_provisional_observation_is_a_verification_gap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = SourceStore(tmp_path / "store")
    older = store.ingest_bytes(original_bytes("nvda-2018x10k.htm"), provenance="local_original")
    store.ingest_bytes(original_bytes(NEW_DOCUMENT), provenance="local_original")
    _block_sec(monkeypatch)
    record: dict[str, Any] = {}
    result = ask_collection(store, _question(2018), intent_model=_model(2018), record=record,
                            acquire=partial(acquire_annual_filing, user_agent=AGENT))

    assert result["status"] == "evidence_unavailable" and result["percent"] is None
    assert result["issues"][0]["detail"].startswith("FY2018 revenue evidence gap.")
    assert record["growth_filing_acquisition"]["attempts"] == []
    assert any(candidate["source_id"] == older["source_id"] and "unverified" in candidate["exclusions"]
               for candidate in record["ranked_candidates"])
    assert replay_collection(store, record) == result


def test_saved_incompatible_years_preserve_both_verified_observations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = SourceStore(tmp_path / "store")
    store.ingest_bytes(original_bytes(NEW_DOCUMENT), provenance="local_original")
    _block_sec(monkeypatch)
    result = ask_collection(store, _question(2023), intent_model=_model(2023),
                            acquire=partial(acquire_annual_filing, user_agent=AGENT))

    assert result["status"] == "evidence_unavailable" and result["percent"] is None
    assert any(issue["code"] == "incompatible" for issue in result["issues"])
    assert {item["fact"]["reporting_period"]["fiscal_year"] for item in result["observations"]} == {2023, 2025}


@pytest.mark.parametrize("ambiguity", ["issuer", "filing"])
def test_ambiguous_saved_issuer_or_filing_clarifies_without_sec(
    ambiguity: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = SourceStore(tmp_path / "store")
    if ambiguity == "issuer":
        store.ingest_bytes(_synthetic_cover(2025), provenance="local_original")
        store.ingest_bytes(_synthetic_cover(2025, cik="0000000042"), provenance="local_original")
    else:
        store.ingest_bytes(_old_cover(), provenance="local_original")
        store.ingest_bytes(_old_cover() + b"<!-- distinct synthetic cover -->", provenance="local_original")
    _block_sec(monkeypatch)
    record: dict[str, Any] = {}
    result = ask_collection(store, _question(2010), intent_model=_model(2010), record=record,
                            acquire=partial(acquire_annual_filing, user_agent=AGENT))

    assert result["status"] == "clarify"
    assert ("ticker" in result["message"] if ambiguity == "issuer" else "intended filing" in result["message"])
    assert record.get("growth_filing_acquisition", {}).get("attempts", []) == []
    assert replay_collection(store, record) == result
