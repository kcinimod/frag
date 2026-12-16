"""Exercise Ask with original quarterly evidence and controlled model and SEC replies."""

import gzip
import json
from pathlib import Path
from typing import Any

import pytest
from flask.testing import FlaskClient

from frag import sec
from frag.cli import main
from frag.collection import replay_collection
from frag.filing_acquisition import FilingAcquisitionError
from frag.revenue_intent import interpret_question
from frag.store import SourceError, SourceStore
from frag.web import create_app
from test_quarterly_intent import quarter, structured_reply


FILING = "nvda-20230730.htm"
ORIGINAL = Path(__file__).parents[1] / "artifacts" / "phase06" / "quarterly-ask" / (FILING + ".gz")
CIK = "0001045810"
SOURCE_HASH = "758308f64946008b2e4e0fc8bec25d1bcd31cd4f85fc08b3597aa42a3d2a73fa"
SUBMISSIONS = f"{sec.SUBMISSIONS_URL}/CIK{CIK}.json"
URL = f"{sec.ARCHIVES_URL}/1045810/000104581023000175/{FILING}"
AGENT = "FRAG quarterly Ask test contact@example.invalid"


def _ask(client: FlaskClient, question: str, **data: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    response = client.post("/api/collection/lookup", headers={"X-Frag-Ask": "1"}, json={
        "question": question, "mode": "auto", "trace": "stream", **data,
    })
    assert response.status_code == 200
    events = [json.loads(line) for line in response.get_data(as_text=True).splitlines()]
    stages = {event["stage"]["kind"]: event["stage"]["output"]
              for event in events if event["type"] == "stage-finish"}
    return events[-1]["outcome"], stages


@pytest.mark.parametrize("runtime_agents", [False, True])
def test_original_nvidia_quarter_from_remote_and_saved_sources(
    runtime_agents: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    routes = {
        sec.TICKER_INDEX_URL: json.dumps({"0": {"ticker": "NVDA", "title": "NVIDIA CORP", "cik_str": 1045810}}).encode(),
        SUBMISSIONS: json.dumps({"name": "NVIDIA CORP", "filings": {"recent": {
            "form": ["10-Q"], "filingDate": ["2023-08-28"], "reportDate": ["2023-07-30"],
            "accessionNumber": ["0001045810-23-000175"], "primaryDocument": [FILING],
        }}}).encode(),
        URL: gzip.decompress(ORIGINAL.read_bytes()),
    }
    fetched = []

    def fetch(url: str, agent: str, content_types: object) -> bytes:
        assert agent == AGENT
        fetched.append(url)
        return routes[url]

    def model(_: dict[str, Any]) -> str:
        return structured_reply("NVIDIA", [2024], period=quarter())

    def review(stage: str, payload: dict[str, Any]) -> str:
        candidates = json.loads(payload["messages"][-1]["content"])["candidates"]
        return json.dumps({"claims": [next(iter(candidates))]})

    monkeypatch.setenv("SEC_USER_AGENT", AGENT)
    monkeypatch.setattr(sec, "_fetch_response", fetch)
    store_root = tmp_path / "store"
    client = create_app(SourceStore(store_root), tmp_path, intent_model=model,
                        annual_review_model=review if runtime_agents else None,
                        discovery_agents=runtime_agents).test_client()
    question = "NVIDIA Q2 FY2024 revenue"
    answer, stages = _ask(client, question)
    assert fetched == [sec.TICKER_INDEX_URL, SUBMISSIONS, URL]
    assert answer["status"] == "answered"
    assert answer["request"]["fiscal_quarter"] == 2
    assert answer["source"]["source_hash"] == SOURCE_HASH
    fact = answer["fact"]
    assert fact["normalized_amount"] == "13507000000"
    assert fact["currency"] == "USD" and fact["scale"] == 1_000_000
    assert fact["reporting_period"] == {
        "kind": "quarterly", "fiscal_year": 2024, "fiscal_quarter": 2, "start": "2023-05-01", "end": "2023-07-30",
    }
    assert stages["acquire_filing"]["status"] == "downloaded"
    assert {item["disposition"] for item in stages["retrieve_evidence"]["statement_periods"]} >= {
        "year_to_date_or_annual", "requested_quarter",
    }
    observation = stages["retrieve_evidence"]["retrieved_observation"]
    assert observation["normalized_amount"] == "13507000000"
    assert observation["value_locator"] == answer["citations"][0]["locator"]
    assert observation["period_header_locators"] == [
        locator for key, locator in answer["citations"][0]["context_locators"].items()
        if key.startswith("period_header_")
    ]
    assert observation["period_header_locators"]
    assert stages["check_evidence"]["status"] == "answered"
    if runtime_agents:
        for role in ("request", "filing", "statement", "period", "monetary", "revenue_qualification"):
            assert stages[f"discovery_agent_{role}"]["status"] == "selected"
    assert len(answer["citations"]) > 1
    for citation in answer["citations"]:
        excerpt = client.get(citation["href"])
        assert excerpt.status_code == 200 and excerpt.mimetype == "text/plain"
        assert SOURCE_HASH in excerpt.get_data(as_text=True)
    cell = answer["citations"][0]["href"]
    assert "13,507" in client.get(cell).get_data(as_text=True)
    assert client.get(cell[:-64] + "0" * 64).status_code == 404
    assert client.get(cell.replace("/2024/2/", "/2024/3/")).status_code == 404

    fetched.clear()
    saved, stages = _ask(client, question)
    assert saved == answer and stages["acquire_filing"]["status"] == "reused"
    record = tmp_path / "record.json"
    assert main(["ask-collection", question, "--store", str(store_root), "--record", str(record)], intent_model=model) == 0
    assert json.loads(capsys.readouterr().out) == answer
    assert main(["replay-collection", str(record), "--store", str(store_root)], intent_model=None) == 0
    assert json.loads(capsys.readouterr().out) == answer
    assert not fetched
    tampered = json.loads(record.read_text(encoding="utf-8"))
    tampered["question"] = "AMD Q2 FY2024 revenue"
    tampered["question_interpretation"] = interpret_question(
        tampered["question"], lambda _: structured_reply("AMD", [2024], period=quarter()), filing_scope=False,
    ).receipt
    with pytest.raises(SourceError, match="does not match the replayed run"):
        replay_collection(SourceStore(store_root), tampered)


def test_amd_clarification_keeps_annual_period_on_browser_route(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = []

    def acquire(store: SourceStore, issuer: str, year: int, **options: Any) -> dict[str, Any]:
        calls.append((issuer, year))
        raise FilingAcquisitionError("evidence_unavailable", "No preserved filing in this controlled run.")

    replies = iter([structured_reply("NVIDIA", [2024]), structured_reply("AMD", [2024])])
    monkeypatch.setattr("frag.web.acquire_annual_filing", acquire)
    client = create_app(SourceStore(tmp_path), tmp_path, intent_model=lambda _: next(replies)).test_client()
    question = "NVIDIA and AMD FY2024 revenue"
    first, stages = _ask(client, question)
    assert first["message"] == "Which company should I look up for FY2024 revenue, NVIDIA or AMD?"
    assert "acquire_filing" not in stages and not calls
    assert stages["resolve_request"]["clarification"] == "issuer"
    _, stages = _ask(client, "AMD", clarification_context=[{"question": question, "reason": "issuer"}])
    assert calls == [("AMD", 2024)]
    assert stages["resolve_request"]["request"]["fiscal_year"] == 2024
    assert "period_type" not in stages["resolve_request"]["request"]
