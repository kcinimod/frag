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
FINGERPRINT = "synthetic-local-server"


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


@pytest.mark.parametrize(("status", "reason", "defect", "expected"), [
    ("complete", "stop", None, True),
    ("failed", "length", None, True),
    ("invalid_batch", "stop", None, True),
    ("invalid", "stop", None, True),
    ("failed", "length", "transport_error", False),
    ("failed", "length", "missing_envelope", False),
    ("failed", "length", "alias", False),
    ("invalid_batch", "stop", "fingerprint", False),
    ("invalid_batch", "stop", "choice", False),
])
def test_recorded_genuine_outcomes_are_reused_and_audited_only_with_opt_in(
    monkeypatch: pytest.MonkeyPatch, status: str, reason: str, defect: str | None, expected: bool,
) -> None:
    monkeypatch.syspath_prepend(str(SCRIPTS))
    transport = import_module("semantic_statement_transport")
    audit = import_module("semantic_statement_provenance")
    wire = {"max_tokens": 125, "model": ALIAS}
    wire_sha = sha256(json.dumps(wire).encode()).hexdigest()
    response: dict[str, Any] = {
        "model": ALIAS, "system_fingerprint": FINGERPRINT, "usage": {"prompt_tokens": 10},
        "choices": [{"message": {"content": "{partial"}, "finish_reason": reason}],
    }
    reply: dict[str, Any] = {"content": "{partial", "finish_reason": reason, "response": response}
    if defect == "transport_error":
        reply["error"] = "Transport disconnected."
    if defect == "missing_envelope":
        del reply["response"]
    if defect == "alias":
        response["model"] = "another-alias"
    if defect == "fingerprint":
        response["system_fingerprint"] = "another-runtime"
    if defect == "choice":
        response["choices"][0]["message"]["content"] = "different"
    stage = "notes-batch-1"
    prior = {"stage": stage, "role": "upstream", "request_sha256": wire_sha,
             "request": wire, "status": status, "reply": reply, "reused": False}
    assert bool(transport.matching_prior_calls([prior], stage, "upstream", wire_sha, wire, None)) == (
        status == "complete" and reason == "stop"
    )
    assert bool(transport.matching_prior_calls([prior], stage, "upstream", wire_sha, wire, FINGERPRINT)) is expected
    source = {"accession": "synthetic", "file_sha256": {"original.htm": "original"}}
    question = {"case_id": "SYN-2024"}
    event = {"case_id": "SYN-2024", "accession": "synthetic", "original_sha256": "original", "stage": stage,
             "role": "upstream", "request_sha256": wire_sha, "origin": "retained" if expected else "live"}
    if expected:
        event.update(retained_case_id="SYN-2024", retained_request_sha256=wire_sha)
    assert audit.audit_calls(source, question, [prior], [prior], iter([event]), FINGERPRINT)[event["origin"]] == 1


def test_nested_prior_is_accepted_only_with_explicit_outcome_reuse(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    monkeypatch.syspath_prepend(str(SCRIPTS))
    driver = import_module("run_semantic_statement_comparison")
    monkeypatch.setattr(driver, "require_semantic_revision", Mock())
    monkeypatch.setattr(driver.frozen, "git", Mock())
    earlier = "b" * 40
    recording = "a" * 40
    filename = "SYN-2024.json.gz"
    (tmp_path / filename).write_bytes(b"case")
    (tmp_path / "run.json").write_text(json.dumps({
        "arm": "candidate", "source_revision": earlier, "run_token": TOKEN,
        "reuse_live": {"capture": "first", "source_revision": "c" * 40, "run_sha256": "d" * 64,
                       "cases_sha256": "e" * 64},
    }), encoding="utf-8")
    journal = tmp_path / "transport-provenance.jsonl"
    with pytest.raises(ValueError, match="different run provenance"):
        driver.reuse_provenance(tmp_path, {filename}, {"arm": "candidate"}, recording)
    with pytest.raises(ValueError, match="complete exact-reuse source capture"):
        driver.reuse_provenance(tmp_path, {filename}, {"arm": "candidate"}, recording, reuse_recorded_outcomes=True)
    journal.write_bytes(b"journal")
    token, receipt = driver.reuse_provenance(
        tmp_path, {filename}, {"arm": "candidate"}, recording, reuse_recorded_outcomes=True,
    )
    assert token == TOKEN
    assert receipt["reuse_recorded_outcomes"] is True
    assert receipt["journal_sha256"] == sha256(journal.read_bytes()).hexdigest()
