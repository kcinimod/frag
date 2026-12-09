"""Record and replay local model calls at the filing interpretation boundary."""

from collections.abc import Callable
import json
from typing import Any

from frag.local_model import InvalidModelResponse, ModelUnavailable
from frag.store import SourceError

Model = Callable[[str, dict[str, Any]], str]


def position_reference(locator: dict[str, int]) -> str:
    return f'{locator["line"]}:{locator["character"]}'


def unique_json_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate model response key.")
    return result


class ClaimCalls:
    """Keep the exact inputs and replies, including failed model calls."""

    def __init__(self, model: Model) -> None:
        self.model = model
        self.records: dict[str, Any] = {}

    def request(self, stage: str, payload: dict[str, Any], *, retain_error: bool = False) -> list[Any] | None:
        record: dict[str, Any] = {"request": payload, "reply": None, "status": "invalid_reply"}
        self.records[stage] = record
        try:
            reply = self.model(stage, payload)
        except (ModelUnavailable, TimeoutError, InvalidModelResponse) as exc:
            record["status"] = type(exc).__name__
            if retain_error and str(exc):
                record["error"] = str(exc)
            return None
        record["reply"] = reply
        try:
            decoded = json.loads(reply, object_pairs_hook=unique_json_keys) if len(reply) <= 16_384 else None
        except (ValueError, RecursionError):
            return None
        if not isinstance(decoded, dict) or set(decoded) != {"claims"} or not isinstance(decoded["claims"], list):
            return None
        record["status"] = "received"
        return decoded["claims"]


def replay_claim_call(saved: dict[str, Any], stage: str, request: dict[str, Any]) -> str:
    call = saved.get(stage)
    if not isinstance(call, dict) or call.get("request") != request:
        raise SourceError(f"The saved filing interpretation request differs at {stage}.")
    reply = call.get("reply")
    if isinstance(reply, str):
        return reply
    for error in (ModelUnavailable, TimeoutError, InvalidModelResponse):
        if call.get("status") == error.__name__ and call.get("reply") is None:
            raise error(call["error"]) if isinstance(call.get("error"), str) else error()
    raise SourceError(f"The saved filing interpretation reply is missing at {stage}.")
