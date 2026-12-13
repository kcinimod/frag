"""Retained response matching at the normal semantic capture transport boundary."""

from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
TOKEN = "1" * 32
ALIAS = f"candidate-upstream-{TOKEN}"
REPLY = {"content": '{"claims":[]}', "finish_reason": "stop"}
LIVE = {"content": '{"claims":["live"]}', "finish_reason": "stop"}


@pytest.mark.parametrize("change", [
    "exact", "stage", "role", "payload", "order", "fingerprint", "failed", "finish_reason", "original", "case", "missing",
])
def test_prior_transport_is_used_only_for_an_exact_complete_match(
    monkeypatch: pytest.MonkeyPatch, change: str,
) -> None:
    monkeypatch.syspath_prepend(str(SCRIPTS))
    transport = import_module("semantic_statement_transport")
    original = b"<table>original evidence</table>"
    original_sha = sha256(original).hexdigest()
    request = {"seed": 42, "messages": [{"role": "user", "content": "original"}]}
    wire = request | {"model": ALIAS}
    request_sha = sha256(json.dumps(wire).encode()).hexdigest()
    case = {"ticker": "SYN", "fiscal_year": 2024, "original_sha256": original_sha}
    prior = {
        "stage": "statement-1", "role": "upstream", "request_sha256": request_sha,
        "request": json.loads(json.dumps(wire, sort_keys=True)), "status": "complete", "reply": REPLY,
    }
    if change == "stage":
        prior["stage"] = "statement-2"
    if change == "role":
        prior["role"] = "verifier"
    if change == "payload":
        prior["request"] = wire | {"seed": 5}
    if change == "order":
        prior["request_sha256"] = sha256(json.dumps(dict(reversed(list(wire.items())))).encode()).hexdigest()
    if change == "fingerprint":
        prior["request_sha256"] = "0" * 64
    if change == "failed":
        prior["status"] = "failed"
    if change == "finish_reason":
        prior["reply"] = REPLY | {"finish_reason": "length"}
    if change == "original":
        case["original_sha256"] = "0" * 64
    if change == "case":
        case["fiscal_year"] = 2025

    read_record = Mock(return_value={"case": case, "calls": [] if change == "missing" else [prior]})
    journal = Mock()
    reuse = transport.RetainedTransport(Path("prior"), read_record, journal, {"upstream": ALIAS})
    live = Mock(return_value=LIVE)
    model_calls = Mock(alias=ALIAS, timings=[], calls=[])
    source = {"accession": "synthetic", "ticker": "SYN", "file_sha256": {"original.htm": original_sha}}
    question = {"accession": "synthetic", "case_id": "SYN-2024", "fiscal_year": 2024}

    def lookup(source: dict[str, Any], original: bytes, question: dict[str, Any], ask: Any,
               discovery: Any, planner_alias: str, **options: Any) -> Any:
        return ask(question["case_id"], "statement-1", request)

    def ask(_case_id: str, _stage: str, payload: dict[str, Any]) -> Any:
        return reuse.call(live, model_calls, payload)

    reply = reuse.lookup(lookup, source, original, question, ask, None, "planner")
    read_record.assert_called_once_with(Path("prior") / "SYN-2024.json.gz")
    assert reply == (REPLY if change == "exact" else LIVE)
    assert journal.call_args.args[0]["origin"] == ("retained" if change == "exact" else "live")
    if change == "exact":
        live.assert_not_called()
        assert model_calls.calls == [{"request": wire, "reply": REPLY}]
        assert journal.call_args.args[0]["retained_request_sha256"] == request_sha
    else:
        live.assert_called_once_with(model_calls, request)


def test_disclosure_retry_has_its_own_stage_even_when_initial_transport_was_cached(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.syspath_prepend(str(SCRIPTS))
    transport = import_module("semantic_statement_transport")
    original = b"<table>original evidence</table>"
    original_sha = sha256(original).hexdigest()
    retry = {"seed": 42, "messages": [{"role": "user", "content": "repair"}]}
    wire_sha = sha256(json.dumps(retry | {"model": ALIAS}).encode()).hexdigest()
    earlier = [{
        "stage": "notes-batch-1-retry", "role": "upstream", "request_sha256": wire_sha,
        "request": retry | {"model": ALIAS}, "status": "complete", "reply": REPLY,
    }]
    case = {"ticker": "SYN", "fiscal_year": 2024, "original_sha256": original_sha}
    reuse = transport.RetainedTransport(
        Path("prior"), Mock(return_value={"case": case, "calls": earlier}), Mock(), {"upstream": ALIAS},
    )
    live = Mock(side_effect=AssertionError("The exact retry must be retained."))
    model_calls = Mock(alias=ALIAS, timings=[], calls=[])
    source = {"accession": "synthetic", "ticker": "SYN", "file_sha256": {"original.htm": original_sha}}
    question = {"accession": "synthetic", "case_id": "SYN-2024", "fiscal_year": 2024}

    def lookup(source: dict[str, Any], original: bytes, question: dict[str, Any], ask: Any,
               discovery: Any, planner_alias: str, **options: Any) -> Any:
        return ask(question["case_id"], "notes-batch-1", {"seed": 42})

    def ask(_case_id: str, _stage: str, initial: dict[str, Any]) -> Any:
        # The frozen warm cache already supplied the invalid initial response.
        corrected = reuse.repair(Mock(return_value=retry), initial)
        return reuse.call(live, model_calls, corrected)

    assert reuse.lookup(lookup, source, original, question, ask, None, "planner") == REPLY
    live.assert_not_called()
    assert reuse.journal.call_args.args[0]["stage"] == "notes-batch-1-retry"
