"""Replay the saved responses to independently labeled question cases."""

import gzip
import json
import sys
from pathlib import Path

from frag.revenue_intent import CLARIFICATIONS, QuestionIntent, replay_question


def scored_fields(intent: QuestionIntent) -> list[object]:
    if request := intent.request:
        if request["operation"] == "lookup":
            return ["lookup", intent.issuer, request["fiscal_year"]]
        return ["growth", intent.issuer, request["prior_year"], request["current_year"], request.get("equal_length", False)]
    assert intent.outcome is not None
    if intent.outcome["status"] == "clarify":
        reason = next(key for key, message in CLARIFICATIONS.items() if message == intent.outcome["message"])
        return ["clarify", reason]
    return [intent.outcome["status"]]


def main() -> None:
    filename = sys.argv[1] if len(sys.argv) > 1 else "held-default.json.gz"
    recording = Path(__file__).with_name(filename)
    cases = json.loads(gzip.decompress(recording.read_bytes()))
    passed = 0
    for case in cases:
        intent = replay_question(case["question"], case["receipt"], filing_scope=case["filing_scope"])
        fields = scored_fields(intent)
        if fields != case["actual"] or (fields == case["expected"]) != case["passed"]:
            raise ValueError(f"Interpretation replay differs for {case['question']!r}")
        passed += case["passed"]
    print(f"{len(cases)} interpretations reproduced. {passed}/{len(cases)} matched the expected fields.")


if __name__ == "__main__":
    main()
