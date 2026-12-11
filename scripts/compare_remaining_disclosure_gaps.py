"""Evaluate plain decimal note amounts and separately presented operations."""

import argparse
import json
from pathlib import Path
import re

from compare_disclosure_recovery import RECORD, run

PRIOR = RECORD.parent / "release-recovery" / "scoped-full-capture.zip"
PRIOR_SHA = "ec538722111fb1eaf32a6239b23f8de62dcc6f67cc7eb8d3a116de8b5be6812a"
FOCUS = {
    "ABBV-2022", "ABBV-2023", "ABBV-2024",
    "J-2023", "J-2024", "J-2025",
    "XYL-2022", "XYL-2023", "XYL-2024",
}
SEPARATE_PRESENTATION = re.compile(
    r"\b(?:consolidated statements? of [^.]+)\bas discontinued operations for all periods presented\b",
    re.I,
)
SCOPE_INSTRUCTION = (
    "\n\nWhen the original basis of presentation states that a disposed business is shown separately "
    "as discontinued operations in the consolidated statements for all periods presented, treat that "
    "separate presentation as a supported qualification on reported continuing revenue for each "
    "presented period. For example, a business shown in discontinued operations throughout comparative "
    "periods is excluded from the continuing revenue line even if the disposal occurred later. "
    "If the passage directly contradicts the reported observation's measure, period, or scope, "
    "mark conflicting. If it does not establish the applicable presentation, leave it unresolved."
)


def qualification_instruction(request: dict) -> dict:
    messages = request["messages"]
    batch = json.loads(messages[-1]["content"])["candidates"]
    if not any(
        candidate["topic"] == "revenue_qualification"
        and any(SEPARATE_PRESENTATION.search(source["text"]) for source in candidate["sources"].values())
        for candidate in batch.values()
    ):
        return request
    body = request | {
        "messages": [messages[0] | {"content": messages[0]["content"] + SCOPE_INSTRUCTION}, *messages[1:]],
    }
    return json.loads(json.dumps(body, sort_keys=True, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--focus", action="store_true")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--replay", type=Path)
    mode.add_argument("--runtime-root", type=Path)
    args = parser.parse_args()
    run(args.output, args.revision, focus=args.focus, replay=args.replay,
        runtime_root=args.runtime_root.resolve() if args.runtime_root else None, prior_path=PRIOR,
        prior_hash=PRIOR_SHA, focus_cases=FOCUS, lookup_revision=args.revision,
        qualify=qualification_instruction)
