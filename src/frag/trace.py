"""Bounded, opt-in instrumentation for a single question execution."""

import json
import re
from collections.abc import Callable, Iterable
from typing import Any, cast
from uuid import uuid4

VERSION = 1
MAX_STAGES = 64
MAX_ITEMS = 24
MAX_TEXT = 4096
MAX_DETAILS_BYTES = 16 * 1024
LOCAL_PATH = re.compile(r"(?<![\w:/])(?:[A-Za-z]:[\\/]|\\\\|/(?![\s/]))[^\r\n\"'<>]+")
CITATION_HREF = re.compile(r"/api/(?:collection|sources/[^/]+/(?:growth|lookup))/citations/[A-Za-z0-9%:/_.?=&-]+")


def _text(text: str) -> tuple[str, bool]:
    excerpt = LOCAL_PATH.sub("[local path omitted]", text[:MAX_TEXT])
    return excerpt, len(text) > MAX_TEXT


def _limit(value: Any, depth: int = 0) -> tuple[Any, bool]:
    if isinstance(value, str):
        return _text(value)
    if value is None or isinstance(value, (int, bool, float)):
        return value, False
    if depth == 12:
        return None, True
    if isinstance(value, dict):
        limited: dict[str, Any] = {}
        truncated = False
        for key, item in value.items():
            if key == "href" and isinstance(item, str) and len(item) <= MAX_TEXT and CITATION_HREF.fullmatch(item):
                limited[key] = item
                continue
            limited[key], omitted = _limit(item, depth + 1)
            truncated |= omitted
        return limited, truncated
    if isinstance(value, (tuple, list)):
        items = [_limit(item, depth + 1) for item in value[:MAX_ITEMS]]
        return [item for item, _ in items], len(value) > MAX_ITEMS or any(omitted for _, omitted in items)
    return None, True


def _details(fields: dict[str, Any]) -> dict[str, Any]:
    """Keep explicitly projected fields in priority order within the detail budget."""
    result: dict[str, Any] = {}
    remaining = MAX_DETAILS_BYTES
    truncated = False
    for key, value in fields.items():
        limited, omitted = _limit(value)
        size = len(json.dumps({key: limited}, separators=(",", ":")))
        if size <= remaining:
            result[key] = limited
            remaining -= size
            truncated |= omitted
            if isinstance(value, (tuple, list)) and len(value) > MAX_ITEMS:
                result[f"{key}_omitted"] = len(value) - MAX_ITEMS
        elif isinstance(limited, list):
            kept = []
            for item in limited:
                item_size = 1 + len(json.dumps(item, separators=(",", ":")))
                if item_size > remaining - len(key) - 8:
                    break
                remaining -= item_size
                kept.append(item)
            if kept:
                result[key] = kept
                remaining -= len(key) + 8
            if isinstance(value, (tuple, list)):
                result[f"{key}_omitted"] = len(value) - len(kept)
            truncated = True
        else:
            truncated = True
    if truncated:
        result["truncated"] = True
    return result


class QuestionTrace:
    """Record call boundaries against one monotonic clock and one event sink."""

    def __init__(
        self, emit: Callable[[dict[str, Any]], None], clock: Callable[[], float], *,
        question: str, scope: str, mode: str, source_id: str | None = None,
    ) -> None:
        self._emit = emit
        self._clock = clock
        self._started = clock()
        self._run_id = uuid4().hex
        self._sequence = 0
        self._stage_count = 0
        self._omitted_stages = 0
        self._running: dict[str, tuple[float, dict[str, Any]]] = {}
        saved_question, was_truncated = _text(question)
        self._event(
            "run-start", question=saved_question, scope=scope, mode=mode,
            **({"source_id": _text(source_id)[0]} if source_id is not None else {}),
            **({"question_truncated": True} if was_truncated else {}),
        )

    def _event(self, event_type: str, **fields: Any) -> None:
        self._emit({"version": VERSION, "run_id": self._run_id, "sequence": self._sequence,
                    "type": event_type, **fields})
        self._sequence += 1

    def _stage(self, kind: str, status: str, parent_id: str | None) -> dict[str, Any] | None:
        if self._stage_count == MAX_STAGES:
            self._omitted_stages += 1
            return None
        self._stage_count += 1
        stage = {"id": str(self._stage_count), "kind": kind, "status": status}
        if parent_id:
            stage["parent_id"] = parent_id
        return stage

    def start(
        self, kind: str, input: dict[str, Any] | None = None, *,
        evidence_refs: Iterable[str] = (), parent_id: str | None = None,
    ) -> str:
        stage = self._stage(kind, "running", parent_id)
        if stage is None:
            return ""
        started = self._clock()
        stage.update(start_ms=_milliseconds(started - self._started), evidence_refs=_references(evidence_refs))
        stage_id = cast(str, stage["id"])
        self._running[stage_id] = (started, stage)
        self._event("stage-start", stage={**stage, **({"input": _details(input)} if input is not None else {})})
        return stage_id

    def finish(
        self, stage_id: str, output: dict[str, Any] | None = None, *,
        evidence_refs: Iterable[str] = (), failed: bool = False,
    ) -> None:
        if not stage_id:
            return
        ended = self._clock()
        started, stage = self._running[stage_id]
        fields = {
            **stage, "status": "failed" if failed else "finished", "duration_ms": _milliseconds(ended - started),
            "evidence_refs": _references((*stage["evidence_refs"], *evidence_refs)),
            **({"output": _details(output)} if output is not None else {}),
        }
        del self._running[stage_id]
        self._event("stage-finish", stage=fields)

    def skip(self, kind: str, reason: str, *, parent_id: str | None = None) -> None:
        stage = self._stage(kind, "skipped", parent_id)
        if stage is not None:
            self._event("stage-skip", stage={**stage, "output": _details({"reason": reason})})

    def end(self, *, outcome: dict[str, Any] | None = None, error: str | None = None) -> None:
        if error is not None:
            for stage_id in reversed(tuple(self._running)):
                self.finish(stage_id, {"error": error}, failed=True)
        self._event(
            "terminal", total_ms=_milliseconds(self._clock() - self._started),
            **({"outcome": outcome} if outcome is not None else {"error": error}),
            **({"omitted_stages": self._omitted_stages} if self._omitted_stages else {}),
        )


def _milliseconds(seconds: float) -> float:
    return round(seconds * 1000, 3)


def _references(refs: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(_text(ref)[0] for ref in refs))[:64]


def result_details(result: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Project the outcome and identify evidence used by the answer."""
    fields = ("status", "operation", "fiscal_year", "prior_year", "current_year", "reason", "message",
              "comparison_basis", "scope_caveats", "unresolved_requirements", "fiscal_year_inference",
              "revenue_reconciliation")
    details = {field: result[field] for field in fields if field in result}
    facts = [result["fact"]] if result.get("fact") else []
    facts.extend(result.get("operands", []))
    facts.extend(item["fact"] for item in result.get("alternatives", []) if "fact" in item)
    citations = [item["id"] for item in result.get("citations", []) if "id" in item]
    references = [item["fact_id"] for item in facts]
    if references:
        details["fact_ids"] = references
    if citations:
        details["citation_ids"] = citations
    if "issues" in result:
        details["issues"] = [{key: issue[key] for key in ("code", "role", "fiscal_year", "detail") if key in issue}
                             for issue in result["issues"]]
    for field in ("percent", "absolute_change"):
        if value := result.get(field):
            details[field] = {key: value[key] for key in ("value", "currency", "unit") if key in value}
    return details, references + citations
