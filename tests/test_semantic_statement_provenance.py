"""Controls for the offline mixed-transport audit."""

from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest.mock import MagicMock, Mock

import pytest


ROOT = Path(__file__).resolve().parents[1]
TOKEN = "1" * 32
ORIGINAL = sha256(b"synthetic original").hexdigest()
SOURCE = {"accession": "synthetic", "ticker": "SYN", "file_sha256": {"original.htm": ORIGINAL}}
QUESTION = {"case_id": "SYN-2024", "accession": "synthetic", "fiscal_year": 2024}
Record = dict[str, Any]


def call(stage: str = "statement-1", role: str = "upstream", *, reused: bool = False, seed: int = 42) -> Record:
    request = {"seed": seed, "model": f"candidate-{role}-{TOKEN}"}
    return {"stage": stage, "role": role, "request_sha256": sha256(json.dumps(request).encode()).hexdigest(),
            "request": request, "status": "complete", "reused": reused,
            "reply": {"finish_reason": "stop", "content": '{"claims":[]}'}}


def event(record: Record, origin: str) -> Record:
    result = {"case_id": QUESTION["case_id"], "accession": SOURCE["accession"], "original_sha256": ORIGINAL,
              "origin": origin, **{key: record[key] for key in ("stage", "role", "request_sha256")}}
    if origin == "retained":
        result.update(retained_case_id=QUESTION["case_id"], retained_request_sha256=record["request_sha256"])
    return result


@pytest.fixture
def audit_module(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    return import_module("semantic_statement_provenance")


@pytest.mark.parametrize("variant", ["valid", "missing", "wrong_original", "wrong_prior_response",
                                      "unnecessary_live", "false_retained", "wrong_reply", "wrong_wire"])
def test_audit_correlates_transport_journal_with_exact_prior_wire(audit_module: ModuleType, variant: str) -> None:
    prior = call()
    repeat = call()
    correction = call("statement-earnings-correction-1", seed=41)
    events = [event(repeat, "retained"), event(correction, "live")]
    if variant == "missing":
        events.pop()
    if variant == "wrong_original":
        events[0]["original_sha256"] = "0" * 64
    if variant == "wrong_prior_response":
        prior["status"] = "failed"
    if variant == "unnecessary_live":
        events[0] = event(repeat, "live")
    if variant == "false_retained":
        events[1] = event(correction, "retained")
    if variant == "wrong_reply":
        repeat["reply"]["content"] = '{"claims":["changed"]}'
    if variant == "wrong_wire":
        prior["request"]["seed"] = 1
    calls = (repeat, correction, call(reused=True))
    if variant == "valid":
        assert audit_module.audit_calls(SOURCE, QUESTION, [prior], calls, iter(events)) == {
            "retained": 1, "live": 1, "warm_cache": 1,
        }
    else:
        with pytest.raises(ValueError, match="transport journal differs|retained reply differs"):
            audit_module.audit_calls(SOURCE, QUESTION, [prior], calls, iter(events))


@pytest.mark.parametrize("variant", ["valid", "original", "alias", "missed_cache", "cache_reply", "verifier_cache"])
def test_audit_reconstructs_within_filing_upstream_cache(audit_module: ModuleType, variant: str) -> None:
    prior = call()
    later = call("statement-2", reused=True)
    expected = {"original_sha256": ORIGINAL, "fiscal_year": 2024, "ticker": "SYN"}
    if variant == "original":
        expected["original_sha256"] = "0" * 64
    if variant == "alias":
        prior["request"]["model"] = "candidate-upstream-other"
    if variant == "missed_cache":
        later["reused"] = False
    if variant == "cache_reply":
        later["reply"]["content"] = '{"claims":["changed"]}'
    if variant == "verifier_cache":
        prior = call(role="verifier")
        later = call(role="verifier", reused=True)
    record = {"case": expected, "calls": [prior, later]}
    if variant == "valid":
        assert list(audit_module.checked_calls(record, SOURCE, QUESTION, TOKEN, {})) == [prior, later]
    else:
        with pytest.raises(ValueError, match="frozen original|call identity|warm-cache"):
            list(audit_module.checked_calls(record, SOURCE, QUESTION, TOKEN, {}))


def test_reuse_receipt_pins_every_prior_case_record(audit_module: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    driver = audit_module.driver
    monkeypatch.setattr(driver, "require_semantic_revision", lambda revision: None)
    monkeypatch.setattr(driver.frozen, "git", lambda *args: b"")
    old_revision = "a" * 40
    revision = "b" * 40
    provenance = {"arm": "candidate", "source_revision": revision}
    receipt = provenance | {"source_revision": old_revision, "run_token": TOKEN}
    prior = MagicMock()
    case_path = Mock(name="case", **{"is_file.return_value": True, "read_bytes.return_value": b"original"})
    case_path.name = "SYN-2024.json.gz"
    paths = {"run.json": Mock(**{"read_bytes.return_value": json.dumps(receipt).encode()}), case_path.name: case_path}
    prior.glob.return_value = [case_path]
    prior.__truediv__.side_effect = paths.__getitem__
    token, before = driver.reuse_provenance(prior, {case_path.name}, provenance, revision)
    case_path.read_bytes.return_value = b"changed"
    _, after = driver.reuse_provenance(prior, {case_path.name}, provenance, revision)
    assert token == TOKEN
    assert before["run_sha256"] == after["run_sha256"]
    assert before["cases_sha256"] != after["cases_sha256"]
