"""Record and replay local model calls at the filing interpretation boundary."""

from collections.abc import Callable
from dataclasses import asdict
import json
from typing import Any

from frag.local_model import InvalidModelResponse, ModelUnavailable, RecognitionReviewer
from frag.store import SourceError

Model = Callable[[str, dict[str, Any]], str]
NOTE_REVIEW_SCHEMA_VERSION = 2
LEGACY_NOTE_REVIEW_VERSIONS = {"original-note-claims-v1", "original-note-claims-v2"}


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

    def request_with_measured_budget(self, stage: str, payload: dict[str, Any]) -> list[Any] | None:
        if not isinstance(self.model, RecognitionReviewer):
            return self.request(stage, payload)
        try:
            budget = self.model.prompt_budget(payload)
        except (ModelUnavailable, TimeoutError, InvalidModelResponse) as error:
            self.records[stage] = {"request": payload, "reply": None, "status": "reviewer_unavailable",
                                   "error": type(error).__name__}
            return None
        if not budget.fits:
            self.records[stage] = {"request": payload, "reply": None, "status": "review_budget_exceeded",
                                   "budget_attempts": [asdict(budget)]}
            return None
        reply = self.request(stage, payload)
        self.records[stage]["budget_attempts"] = [asdict(budget)]
        return reply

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


def project_annual_lookup_replay(case: dict[str, Any], saved: dict[str, Any]) -> dict[str, Any]:
    """Compare a replay against a pre-schema-tag annual lookup capture."""
    review = case.get("notes_interpretation")
    previous = saved.get("notes_interpretation")
    if (not isinstance(review, dict) or not isinstance(previous, dict)
            or review.get("review_schema_version") != NOTE_REVIEW_SCHEMA_VERSION
            or "review_schema_version" in previous
            or previous.get("version") not in LEGACY_NOTE_REVIEW_VERSIONS
            or review.get("version") != previous["version"]):
        return case

    outcomes = review["outcomes"]
    if any(not isinstance(outcome.get("candidates_considered"), list) for outcome in outcomes.values()):
        return case
    previous_outcomes = previous["outcomes"]
    projected_review = {key: value for key, value in review.items() if key != "review_schema_version"}
    projected_review["outcomes"] = {
        fact_id: {key: value for key, value in outcome.items() if key != "candidates_considered"}
        if fact_id in previous_outcomes and "candidates_considered" not in previous_outcomes[fact_id]
        else outcome
        for fact_id, outcome in outcomes.items()
    }
    return case | {"notes_interpretation": projected_review}
