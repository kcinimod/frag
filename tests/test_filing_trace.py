"""Trace saved-filing questions through the Flask question endpoint."""

import gzip
import json
from collections.abc import Iterable
from pathlib import Path
from threading import Event
from typing import Any, cast

import pytest
from test_verification_workflow import ARCHIVE

from frag.store import SourceStore
from frag.web import create_app


QUESTION = "What was reported consolidated revenue in FY2023?"
HEADERS = {"X-Frag-Ask": "1"}


def test_stream_reports_blocked_planner_and_preserves_answer(tmp_path: Path) -> None:
    store = SourceStore(tmp_path / "store")
    source = store.ingest_bytes(gzip.decompress(ARCHIVE.read_bytes()), provenance="local_original")
    fact_id = source["facts"][1]["fact_id"]
    route = f'/api/sources/{source["source_id"]}/lookup'
    requests: list[dict[str, Any]] = []
    release = Event()

    def propose(payload: dict[str, Any]) -> str:
        requests.append(payload)
        if not release.wait(5):
            raise TimeoutError
        return json.dumps({"operation": "lookup", "fact_id": fact_id})

    ticks = iter((0.0, 0.001, 0.003, 0.004, 0.005, 0.007, 0.009, 0.010, 0.013,
                  0.014, 0.050, 0.051, 0.054, 0.055, 0.056, 0.057))
    client = create_app(store, tmp_path, planner=propose, intent_model=None,
                        trace_clock=lambda: next(ticks)).test_client()
    response = client.post(route, headers=HEADERS, json={"question": QUESTION, "trace": "stream"}, buffered=False)
    try:
        assert response.mimetype == "application/x-ndjson"
        assert response.headers["Cache-Control"] == "no-store"
        records = iter(cast(Iterable[bytes], response.response))
        events = []
        for line in records:
            event = json.loads(line)
            events.append(event)
            if event.get("stage", {}).get("kind") == "propose_plan":
                break
        assert events[0]["type"] == "run-start"
        assert events[0]["version"] == 1
        assert events[0]["scope"] == "filing"
        planner_start = events[-1]
        assert planner_start["type"] == "stage-start"
        assert planner_start["stage"]["status"] == "running"
        assert planner_start["stage"]["start_ms"] == 14
        assert "duration_ms" not in planner_start["stage"]
        release.set()
        events.extend(json.loads(line) for line in records)
    finally:
        release.set()
        response.close()

    assert len(requests) == 1
    assert planner_start["stage"]["input"]["request"] == requests[0]
    terminal = events[-1]
    assert terminal["type"] == "terminal"
    assert terminal["total_ms"] == 57
    assert len({event["run_id"] for event in events}) == 1
    assert [event["sequence"] for event in events] == list(range(len(events)))
    finishes = [event["stage"] for event in events if event["type"] == "stage-finish"]
    assert [(stage["kind"], stage["start_ms"], stage["duration_ms"]) for stage in finishes] == [
        ("load_scope", 1, 2), ("resolve_request", 4, 1), ("retrieve_evidence", 7, 2),
        ("check_evidence", 10, 3), ("propose_plan", 14, 36),
        ("validate_execute", 51, 3), ("return_outcome", 55, 1),
    ]
    match = finishes[2]["output"]["matching_observations"][0]
    assert client.get(match["citation"]["href"]).text.endswith("211,915\n")
    assert finishes[4]["output"]["proposal"] == {"operation": "lookup", "fact_id": fact_id}
    ordinary = client.post(route, headers=HEADERS, json={"question": QUESTION}).get_json()
    assert terminal["outcome"] == ordinary
    assert ordinary["fact"]["normalized_amount"] == "211915000000"
    assert client.get(route + "/citations/2023/revenue").status_code == 200


@pytest.mark.parametrize(("question", "proposal", "status", "planner_status"), [
    ("What was revenue?", None, "clarify", "skipped"),
    ("What was revenue in FY2000?", None, "evidence_unavailable", "skipped"),
    (QUESTION, TimeoutError(r"C:\\models\\private"), "model_timeout", "failed"),
    (QUESTION, '{"operation":"lookup","fact_id":"unknown","reasoning":"private model reasoning"}',
     "invalid_plan", "finished"),
])
def test_completed_filing_trace_explains_outcome_and_skipped_work(
    tmp_path: Path, question: str, proposal: str | Exception | None, status: str, planner_status: str,
) -> None:
    store = SourceStore(tmp_path / "store")
    source = store.ingest_bytes(gzip.decompress(ARCHIVE.read_bytes()), provenance="local_original")

    def propose(payload: dict[str, Any]) -> str:
        if isinstance(proposal, Exception):
            raise proposal
        if proposal is None:
            pytest.fail("This question must stop before planning")
        return proposal

    client = create_app(store, tmp_path, planner=propose, intent_model=None).test_client()
    route = f'/api/sources/{source["source_id"]}/lookup'
    response = client.post(route, headers=HEADERS, json={"question": question, "trace": "completed"})
    assert response.headers["Cache-Control"] == "no-store"
    body = response.get_json()
    events = body.pop("explorer_trace")["events"]
    assert body["status"] == status
    assert events[-1]["outcome"] == body
    stages = {event["stage"]["kind"]: event["stage"] for event in events if "stage" in event}
    assert stages["propose_plan"]["status"] == planner_status
    validation = stages["validate_execute"]
    assert validation["status"] == ("failed" if status == "invalid_plan" else "skipped")
    if status == "invalid_plan":
        assert stages["propose_plan"]["output"]["proposal"]["fact_id"] == "unknown"
    if validation["status"] == "skipped":
        assert "duration_ms" not in validation
        assert validation["output"]["reason"]
    assert str(tmp_path) not in response.get_data(as_text=True)
    assert "private" not in response.get_data(as_text=True)


def test_completed_trace_bounds_its_copy_of_the_answer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = SourceStore(tmp_path / "store")
    source = store.ingest_bytes(gzip.decompress(ARCHIVE.read_bytes()), provenance="local_original")
    fact = next(fact for fact in source["facts"] if fact["reporting_period"]["fiscal_year"] == 2023)
    client = create_app(store, tmp_path, intent_model=None, planner=lambda _: json.dumps({
        "operation": "lookup", "fact_id": fact["fact_id"],
    })).test_client()
    route = f'/api/sources/{source["source_id"]}/lookup'
    monkeypatch.setattr("frag.trace.MAX_OUTCOME_BYTES", 2048)

    ordinary = client.post(route, headers=HEADERS, json={"question": QUESTION}).get_json()
    captured = client.post(route, headers=HEADERS, json={"question": QUESTION, "trace": "completed"}).get_json()
    terminal = captured.pop("explorer_trace")["events"][-1]
    assert captured == ordinary
    assert terminal["outcome_truncated"]
    assert len(json.dumps(terminal["outcome"])) <= 2048
    assert terminal["outcome"]["fact"]["normalized_amount"] == "211915000000"
    assert terminal["outcome"]["citations"][0]["id"] == "revenue"


def test_unexpected_planner_error_is_captured_without_internal_details(tmp_path: Path) -> None:
    store = SourceStore(tmp_path / "store")
    source = store.ingest_bytes(gzip.decompress(ARCHIVE.read_bytes()), provenance="local_original")

    def propose(payload: dict[str, Any]) -> str:
        raise RuntimeError("sensitive internal details")

    client = create_app(store, tmp_path, planner=propose, intent_model=None).test_client()
    route = f'/api/sources/{source["source_id"]}/lookup'
    response = client.post(route, headers=HEADERS, json={"question": QUESTION, "trace": "completed"})
    assert response.status_code == 500
    body = response.get_json()
    events = body["explorer_trace"]["events"]
    assert events[-1]["error"] == body["error"] == "FRAG could not complete the question."
    assert events[-2]["stage"]["kind"] == "propose_plan"
    assert events[-2]["stage"]["status"] == "failed"
    assert "sensitive internal details" not in response.get_data(as_text=True)


def test_invalid_stream_request_gets_a_json_validation_error(tmp_path: Path) -> None:
    client = create_app(SourceStore(tmp_path / "missing"), tmp_path).test_client()
    response = client.post("/api/collection/lookup", headers=HEADERS,
                           json={"question": QUESTION, "trace": "stream", "mode": "invalid"})
    assert response.status_code == 400
    assert response.get_json() == {"error": "Choose one-pass or bounded collection retrieval."}
