"""Reuse complete prior wire replies in a new semantic statement capture."""

from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from typing import Any


Record = dict[str, Any]


def eligible_outcome(call: Record, fingerprint: str | None) -> bool:
    reply = call.get("reply")
    if not isinstance(reply, dict):
        return False
    finish_reason = reply.get("finish_reason")
    if fingerprint is None:
        return call.get("status") == "complete" and finish_reason == "stop"
    status = call.get("status")
    if not (finish_reason == "length" and status == "failed" or
            finish_reason == "stop" and status in {"complete", "invalid", "invalid_batch"}):
        return False
    if "error" in reply or not isinstance(reply.get("response"), dict):
        return False
    response, request = reply["response"], call["request"]
    usage = response.get("usage")
    choices = response.get("choices")
    if not (response.get("model") == request.get("model") and response.get("system_fingerprint") == fingerprint
            and isinstance(usage, dict) and isinstance(choices, list) and choices and isinstance(choices[0], dict)):
        return False
    prompt_tokens, max_tokens = usage.get("prompt_tokens"), request.get("max_tokens")
    # Match the transport's reserved context-budget check before accepting an envelope.
    if type(prompt_tokens) is not int or type(max_tokens) is not int or not 0 <= prompt_tokens <= 8192 - max_tokens:
        return False
    choice = choices[0]
    message = choice.get("message")
    return (
        isinstance(message, dict) and isinstance(reply.get("content"), str)
        and choice.get("finish_reason") == finish_reason and message.get("content") == reply["content"]
    )


def matching_prior_calls(
    prior_calls: list[Record], stage: str, role: str, wire_sha256: str, wire: Record,
    fingerprint: str | None,
) -> list[Record]:
    # The frozen case serializer sorts object keys. Verify saved content
    # against canonical current content and original byte order through
    # the saved fingerprint of the order-sensitive wire bytes.
    canonical_wire = json.dumps(wire, sort_keys=True)
    return [
        call for call in prior_calls
        if call.get("stage") == stage and call.get("role") == role
        and call.get("request_sha256") == wire_sha256
        and json.dumps(call.get("request"), sort_keys=True) == canonical_wire
        and eligible_outcome(call, fingerprint)
    ]


@dataclass
class CurrentLookup:
    case_id: str
    accession: str
    original_sha256: str
    prior_calls: list[Record]
    stage: str | None = None


class RetainedTransport:
    """Keep the frozen capture's warm cache and intercept only transport misses."""

    def __init__(
        self, prior: Path, read_record: Callable[[Path], Record], journal: Callable[[Record], None],
        aliases: dict[str, str], *, fingerprint: str | None = None,
    ) -> None:
        self.prior = prior
        self.read_record = read_record
        self.journal = journal
        self.roles = {alias: role for role, alias in aliases.items()}
        self.fingerprint = fingerprint
        self.current: CurrentLookup | None = None

    def lookup(
        self, lookup: Callable[..., Record], source: Record, original: bytes,
        question: Record, ask: Callable[..., str], discovery: Any, planner_alias: str, **options: Any,
    ) -> Record:
        case_id = question["case_id"]
        original_sha256 = sha256(original).hexdigest()
        accession = source["accession"]
        if accession != question["accession"] or original_sha256 != source["file_sha256"]["original.htm"]:
            raise ValueError(f"The active lookup does not match the frozen runner original at {case_id}.")
        # The capture has the same frozen runner digest. That runner binds the
        # case filename and question to the accession and original hash.
        prior = self.read_record(self.prior / f"{case_id}.json.gz")
        case = prior["case"]
        prior_calls = (
            prior["calls"] if case.get("original_sha256") == original_sha256
            and case.get("fiscal_year") == question["fiscal_year"] and case.get("ticker") == source["ticker"]
            else []
        )
        active = CurrentLookup(case_id, accession, original_sha256, prior_calls)

        def ask_with_stage(active_case_id: str, stage: str, request: Record) -> str:
            if active_case_id != case_id:
                raise ValueError("The model request does not match the active frozen case.")
            active.stage = stage
            try:
                return ask(active_case_id, stage, request)
            finally:
                active.stage = None

        self.current = active
        try:
            return lookup(source, original, question, ask_with_stage, discovery, planner_alias, **options)
        finally:
            self.current = None

    def repair(self, repair_request: Callable[[Record], Record], request: Record) -> Record:
        retried = repair_request(request)
        if self.current is not None and self.current.stage is not None:
            # The frozen driver appends this suffix before its second receive.
            # Its initial receive may have been served by the warm cache.
            self.current.stage += "-retry"
        return retried

    def call(self, live: Callable[..., Record], transport: Any, request: Record) -> Record:
        active = self.current
        role = self.roles.get(transport.alias)
        if active is None or active.stage is None or role is None:
            raise ValueError("The model transport lacks a frozen case, stage, or role.")
        wire = request | {"model": transport.alias}
        wire_sha256 = sha256(json.dumps(wire).encode()).hexdigest()
        matches = matching_prior_calls(active.prior_calls, active.stage, role, wire_sha256, wire, self.fingerprint)
        event = {
            "case_id": active.case_id, "accession": active.accession, "original_sha256": active.original_sha256,
            "stage": active.stage, "role": role, "request_sha256": wire_sha256,
        }
        if len(matches) == 1:
            reply = matches[0]["reply"]
            transport.calls.append({"request": wire, "reply": reply})
            transport.timings.append({"wall_seconds": 0, "server": {}})
            self.journal(event | {
                "origin": "retained", "retained_case_id": active.case_id, "retained_request_sha256": wire_sha256,
            })
        else:
            reply = live(transport, request)
            self.journal(event | {"origin": "live"})
        return reply
