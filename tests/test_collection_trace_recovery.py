import gzip
from itertools import count
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from test_collection_workflow import ANCHOR, GROWTH_QUESTION, ROOT

from frag import trace
from frag.revenue import extract_revenue
from frag.store import SourceMetadata, SourceStore
from frag.web import create_app


def test_compact_growth_trace_preserves_the_provisional_warning_and_operand_gap() -> None:
    events: list[dict[str, Any]] = []
    request_trace = trace.QuestionTrace(events.append, lambda: 0.0, question="Growth?", scope="collection", mode="auto")
    stop = {"reason": "review_incomplete", "message": "The local reviewer stopped.", "scope_verified": True}
    fact = {"fact_id": "fy24", "status": "provisional", "normalized_amount": "1217689000",
            "reporting_period": {"fiscal_year": 2024}}
    statement = {"id": "statement", "title": "Original statement", "href": "/api/collection/citations/annual-gap/example"}
    request_trace.end(outcome={
        "status": "provisional_growth", "percent": {"unit": "percent", "value": "-3.44"},
        "disclosure_gaps": [{"fiscal_year": 2024, "message": "Monetary breakdown missing.", "disclosure_stop": stop}],
        "observations": [{"fact": fact, "citation": statement, "disclosure_gap": "Monetary breakdown missing.",
                          "disclosure_stop": stop}],
        "citations": [statement | {"locator": {"original_excerpt": "a" * 4096}}] * 24,
    })
    terminal = events[-1]
    assert terminal["outcome_truncated"]
    assert terminal["outcome"]["status"] == "provisional_growth"
    assert terminal["outcome"]["disclosure_gaps"][0]["disclosure_stop"] == stop
    assert terminal["outcome"]["observations"][0]["disclosure_gap"] == "Monetary breakdown missing."
    assert terminal["outcome"]["observations"][0]["citation"] == statement


def _ask_bounded(
    store: SourceStore, assets: Path, question: str, *, mode: str = "bounded",
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    ticks = count(step=2)
    client = create_app(store, assets, intent_model=None, trace_clock=lambda: next(ticks) / 1000).test_client()
    headers = {"X-Frag-Ask": "1"}
    data = {"question": question, "mode": mode}
    ordinary = client.post("/api/collection/lookup", json=data, headers=headers)
    traced = client.post("/api/collection/lookup", json=data | {"trace": "completed"}, headers=headers)
    assert traced.status_code == ordinary.status_code == 200
    answer = traced.get_json()
    events = answer.pop("explorer_trace")["events"]
    assert answer == ordinary.get_json()
    return answer, events


def _recovery_stages(events: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    stages: dict[str, dict[str, Any]] = {}
    for event in events:
        if event["type"] in ("stage-start", "stage-finish"):
            stage = event["stage"]
            stages.setdefault(stage["id"], {}).update(stage)
    recovery = next(stage for stage in stages.values() if stage["kind"] == "recover_context")
    assert stages[recovery["parent_id"]]["kind"] == "check_evidence"
    return recovery, [stage for stage in stages.values() if stage.get("parent_id") == recovery["id"]]


@pytest.mark.parametrize(("question", "status", "recovers"), [
    (GROWTH_QUESTION, "calculated", False),
    ("How did Microsoft revenue change from FY2021 to FY2023?", "evidence_unavailable", True),
    ("What was Microsoft's revenue in FY2023?", "answered", False),
])
def test_automatic_recovery_runs_only_when_growth_needs_more_evidence(
    tmp_path: Path, question: str, status: str, recovers: bool,
) -> None:
    store = SourceStore(tmp_path / "store")
    store.ingest_bytes(gzip.decompress(ANCHOR.read_bytes()), provenance="local_original")
    client = create_app(store, tmp_path, intent_model=None).test_client()
    response = client.post("/api/collection/lookup", headers={"X-Frag-Ask": "1"},
                           json={"question": question, "mode": "auto", "trace": "completed"})
    assert response.status_code == 200
    answer = response.get_json()
    assert answer["status"] == status
    events = answer["explorer_trace"]["events"]
    stage_kinds = [event["stage"]["kind"] for event in events if event["type"] == "stage-start"]
    assert ("recover_context" in stage_kinds) is recovers
    if recovers:
        assert "recovery_search" in stage_kinds
        recovery, children = _recovery_stages(events)
        recheck, search = children
        assert recheck["kind"] == "recovery_recheck"
        assert recheck["input"]["return_to_stage"] == recovery["parent_id"]
        assert recheck["output"]["status"] == "evidence_unavailable"
        assert search["kind"] == "recovery_search"


def test_bounded_collection_trace_preserves_evidence_when_search_makes_no_progress(tmp_path: Path) -> None:
    store = SourceStore(tmp_path / "store")
    store.ingest_bytes(gzip.decompress(ANCHOR.read_bytes()), provenance="local_original")
    answer, events = _ask_bounded(store, tmp_path, "How did Microsoft revenue change from FY2021 to FY2023?")

    assert answer["stop_reason"] == "no_progress"
    assert [observation["fact"]["normalized_amount"] for observation in answer["observations"]] == ["211915000000"]
    recovery, children = _recovery_stages(events)
    search, = children
    assert search["kind"] == "recovery_search"
    assert search["input"]["arguments"]["fiscal_year"] == 2021
    assert search["output"] == {"accepted": True, "result": {"fact_ids": []}}
    assert search["duration_ms"] == 2
    assert recovery["output"]["stop_reason"] == "no_progress"
    assert recovery["output"]["calls_used"] == 1
    assert recovery["start_ms"] < search["start_ms"]
    assert search["start_ms"] + search["duration_ms"] < recovery["start_ms"] + recovery["duration_ms"]
    skipped = next(event["stage"] for event in events if event["type"] == "stage-skip")
    assert skipped["kind"] == "recovery_calculate" and skipped["parent_id"] == recovery["id"]
    returned = next(event["stage"] for event in events if event["type"] == "stage-finish"
                    and event["stage"]["kind"] == "return_outcome")
    observation = answer["observations"][0]
    assert observation["fact"]["fact_id"] in returned["evidence_refs"]
    assert observation["citation"]["href"] in [link["href"] for link in returned["output"]["citations"]]


def test_trace_projection_does_not_consume_the_recovery_time_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = SourceStore(tmp_path / "store")
    store.ingest_bytes(gzip.decompress(ANCHOR.read_bytes()), provenance="local_original")
    now = 0
    details = trace._details

    def project(fields: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
        nonlocal now
        now += 60_000_000_000
        return details(fields, **kwargs)

    monkeypatch.setattr("frag.collection.perf_counter_ns", lambda: now)
    monkeypatch.setattr(trace, "perf_counter_ns", lambda: now)
    monkeypatch.setattr(trace, "_details", project)
    answer, events = _ask_bounded(store, tmp_path, "How did Microsoft revenue change from FY2021 to FY2023?")
    assert answer["stop_reason"] == "no_progress"
    _, children = _recovery_stages(events)
    assert [stage["kind"] for stage in children] == ["recovery_search"]


@pytest.mark.parametrize("mode", ["bounded", "auto"])
def test_bounded_collection_trace_links_recovered_fiscal_year_to_calculation(tmp_path: Path, mode: str) -> None:
    store = SourceStore(tmp_path / "store")
    filing = store.ingest_bytes(gzip.decompress(ANCHOR.read_bytes()), provenance="local_original")
    original = (ROOT / "tests/fixtures/synthetic_growth_zero.html").read_bytes()

    def verify_synthetic_current_year(payload: bytes, source: dict[str, Any]) -> dict[str, Any]:
        result = extract_revenue(payload, source | {"provenance": {"kind": "synthetic"}})
        _, current = result["facts"]
        version = "synthetic-ranked-trace-v1"
        note_line = payload.splitlines().index(b"<h2>Note 1</h2>") + 1
        current.update(status="verified", evidence_version=version, applicable_notes=[{
            "number": 1, "title": "Synthetic note", "interpretation": GROWTH_QUESTION,
            "locator": {"start": {"line": note_line, "character": 1},
                        "end_exclusive": {"line": note_line + 2, "character": 1}},
        }])
        return result | {"evidence_version": version, "comparison": {"status": "unresolved"}}

    # Synthetic distractors fill the initial window with FY2023 observations.
    with patch("frag.store.inspect_revenue", verify_synthetic_current_year):
        for copy in range(16):
            store.ingest_bytes(original + f"\n<!-- Synthetic copy {copy} -->\n".encode(), provenance="local_original",
                               metadata=SourceMetadata(company="Microsoft Corporation"))

    answer, events = _ask_bounded(store, tmp_path, GROWTH_QUESTION, mode=mode)
    assert answer["percent"] == {"unit": "percent", "value": "6.88"}
    assert {citation["source_id"] for citation in answer["citations"]} == {filing["source_id"]}
    operand_ids = {operand["role"]: operand["fact_id"] for operand in answer["operands"]}
    recovery, children = _recovery_stages(events)
    if mode == "auto":
        first_recheck, *remaining = children
        assert first_recheck["kind"] == "recovery_recheck"
        assert first_recheck["input"]["return_to_stage"] == recovery["parent_id"]
        assert first_recheck["output"]["status"] == "evidence_unavailable"
    else:
        remaining = children
    assert [stage["kind"] for stage in remaining] == ["recovery_search", "recovery_recheck", "recovery_calculate"]
    search, recheck, calculation = remaining
    assert search["input"]["arguments"]["fiscal_year"] == 2022
    assert search["output"] == {"accepted": True, "result": {"fact_ids": [operand_ids["prior"]]}}
    assert search["evidence_refs"] == [operand_ids["prior"]]
    assert recheck["input"]["return_to_stage"] == recovery["parent_id"]
    assert recheck["output"]["status"] == "calculated"
    assert calculation["input"]["arguments"]["fact_ids"] == [operand_ids["prior"], operand_ids["current"]]
    assert calculation["output"]["result"]["percent"] == answer["percent"]
    assert operand_ids["prior"] in calculation["evidence_refs"]
    assert recovery["output"]["stop_reason"] == "sufficient_evidence"
    assert recovery["output"]["calls_used"] == 2
    assert search["duration_ms"] == calculation["duration_ms"] == 2
    assert [stage["start_ms"] - recovery["start_ms"] for stage in children] == (
        [2, 6, 10, 12] if mode == "auto" else [2, 6, 8]
    )
    assert recovery["duration_ms"] == (18 if mode == "auto" else 14)
    terminal = events[-1]
    assert terminal["type"] == "terminal"
    assert terminal["total_ms"] > recovery["start_ms"] + recovery["duration_ms"]
