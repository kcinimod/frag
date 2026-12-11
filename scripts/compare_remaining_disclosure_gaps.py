"""Evaluate plain decimal note amounts and separately presented operations."""

import argparse
from bisect import bisect_right
from dataclasses import replace
from datetime import date
import json
from pathlib import Path
import re

from compare_disclosure_recovery import HeadingDiscoveries, MARKED_HEADING, RECORD, run
from frag.annual_note_claims import MONTH, NoteCandidate, NoteSource, _position, _sources, position_reference
from frag.annual_periods import _dates
from frag.bounded_disclosure_review import _original_markup
from frag.revenue_selection import filing_inventory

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


NUMBERED_HEADING = re.compile(r"^(?:note\s+(\d+)\s*[.:\u2013\u2014-]?\s+|(\d+)\s*[.:\u2013\u2014-]\s*)[a-z]", re.I)
DISAGGREGATION_REFERENCE = re.compile(r"\bsee Note (\d+) for disaggregation of revenues? by\b", re.I)
GEOGRAPHIC_BREAKDOWN = re.compile(r"\b(?:net )?revenues? to external customers by geographic area\b", re.I)
BUSINESS_COMBINATION_BASIS = re.compile(
    r"\bresults of operations of acquired companies are included\b[^.]+\bbeginning on the acquisition date\b",
    re.I,
)
CONSOLIDATED_ENTITIES = re.compile(r"^we consolidate companies in which we have a controlling financial interest\b", re.I)
COMPLETED_ACQUISITION = re.compile(
    rf"^On ((?:{MONTH}) \d{{1,2}}, \d{{4}}), [^.]+\bcompleted the acquisition of\b", re.I,
)
CONTRIBUTION_CLOSE = re.compile(
    rf"following the acquisition date, the operating results of [^.]+ have been included in the consolidated "
    rf"financial statements\. For the period from the acquisition date through ((?:{MONTH}) \d{{1,2}}, \d{{4}}), "
    r"net revenues attributable to\b",
    re.I,
)
ACQUISITION_HEADING = re.compile(r"^Acquisition of (.{2,95})$", re.I)
ACQUISITION_NOTE = re.compile(r'\bRefer to Note (\d+), ["\u201c]Acquisitions and Divestitures,?["\u201d]', re.I)


def original_policy_block(inventory, block):
    end_line, end_column = block.end
    while (closing := inventory.lines[end_line - 1].find(">", end_column)) < 0:
        end_line, end_column = end_line + 1, 0
    start = block.locator()
    locator = {"start": start, "end_exclusive": {"line": end_line, "character": closing + 2}}
    return position_reference(start), NoteSource(block.text, locator)


class PolicyDiscoveries(HeadingDiscoveries):
    """Retain applicable original policy blocks and links between numbered notes."""

    def __setitem__(self, key, discovery):
        super().__setitem__(key, discovery)
        discovery = self[key]
        inventory = filing_inventory(self.original)
        statement = next(table for table in inventory.document.visible_tables if table.number == key[1])
        sources = {
            ref: source for ref, source in _sources(inventory, key[1]).items()
            if source.cell is None and "start" in source.locator
            and _position(ref) > (statement.position[0], statement.position[1] + 1)
        }
        numbered = [
            (ref, match[1] or match[2]) for ref, source in sources.items()
            if (match := NUMBERED_HEADING.match(source.text)) and len(source.text) <= 160
            and MARKED_HEADING.search(_original_markup(inventory, source))
        ]
        positions = [_position(ref) for ref, _ in numbered]

        def governing_note(ref):
            index = bisect_right(positions, _position(ref)) - 1
            return numbered[index] if index >= 0 else (None, None)

        additions = []
        policy_blocks = {
            ref: source for block in inventory.document.policy_blocks
            if block.end and 0 < len(block.text) <= 5_500
            and block.position > statement.position
            for ref, source in [original_policy_block(inventory, block)]
        }
        for ref, source in policy_blocks.items():
            if source.text.startswith("Business Combinations") and BUSINESS_COMBINATION_BASIS.search(source.text):
                additions.append(NoteCandidate("revenue_qualification", {ref: source}))
            elif (len(source.text) > 3500 and source.text.startswith("Revenue Recognition")
                  and "name=\"us-gaap:RevenueRecognitionPolicyTextBlock\"" in _original_markup(inventory, source)[:350]):
                additions.append(NoteCandidate("revenue_recognition", {ref: source}))

        for (heading_ref, heading), (ref, source) in zip(sources.items(), list(sources.items())[1:]):
            if governing_note(ref) != governing_note(heading_ref) or not MARKED_HEADING.search(
                _original_markup(inventory, heading)
            ):
                continue
            if heading.text == "Consolidation Principles" and CONSOLIDATED_ENTITIES.match(source.text):
                additions.append(NoteCandidate("consolidation", {heading_ref: heading, ref: source}))
            acquisition = ACQUISITION_HEADING.fullmatch(heading.text)
            closing = COMPLETED_ACQUISITION.match(source.text)
            target = ACQUISITION_NOTE.search(source.text)
            if acquisition and closing and target and acquisition[1].casefold() in source.text.casefold():
                detail = next((
                    {detail_ref: paragraph} for detail_ref, paragraph in sources.items()
                    if _position(detail_ref) > _position(ref) and governing_note(detail_ref)[1] == target[1]
                    and (date := COMPLETED_ACQUISITION.match(paragraph.text))
                    and date[1] == closing[1] and acquisition[1].casefold() in paragraph.text.casefold()
                ), {})
                if detail:
                    additions.append(NoteCandidate("revenue_qualification", {heading_ref: heading, ref: source} | detail))

        tables = dict(discovery.tables)
        for ref, source in sources.items():
            target = DISAGGREGATION_REFERENCE.search(source.text)
            if not target:
                continue
            block = next((
                {policy_ref: policy} for policy_ref, policy in policy_blocks.items()
                if policy.text.startswith("Revenue Recognition")
                and _position(policy_ref) < _position(ref) and governing_note(policy_ref) == governing_note(ref)
            ), {})
            if not block:
                continue
            for number, cells in tables.items():
                lead = next((lead_ref for lead_ref, item in cells.items()
                             if item.cell is None and GEOGRAPHIC_BREAKDOWN.search(item.text)), None)
                if lead and governing_note(lead)[1] == target[1]:
                    tables[number] = block | {ref: source} | cells
        dict.__setitem__(self, key, replace(discovery, tables=tables, additional_candidates=tuple(additions)))


def qualification_instruction(request: dict) -> dict:
    messages = request["messages"]
    evidence = json.loads(messages[-1]["content"])
    batch = evidence["candidates"]
    separate_presentation = any(
        candidate["topic"] == "revenue_qualification"
        and any(SEPARATE_PRESENTATION.search(source["text"]) for source in candidate["sources"].values())
        for candidate in batch.values()
    )
    instruction = SCOPE_INSTRUCTION if separate_presentation else ""
    if any(candidate["topic"] == "revenue_qualification" for candidate in batch.values()):
        end = date.fromisoformat(evidence["observation"]["reporting_period"]["end"])
        for key, candidate in batch.items():
            if candidate["topic"] != "revenue_qualification":
                continue
            texts = [source["text"] for source in candidate["sources"].values()]
            has_acquisition = any(ACQUISITION_HEADING.fullmatch(text) for text in texts)
            for text in texts:
                if has_acquisition and (match := COMPLETED_ACQUISITION.match(text)) and (events := _dates(match[1])):
                    event, = events
                    relation = ("The requested period ended before the acquisition. The passage is inapplicable "
                                "unless it also supplies evidence about the requested interval.") if end < event else (
                        "The acquisition had closed by the requested year end. Review how it qualifies reported scope."
                    )
                    instruction += f"\n\nFor candidate {key}, the acquisition closed {event} and the period ends {end}. {relation}"
                    break
                if (match := CONTRIBUTION_CLOSE.search(text)) and (dates := _dates(match[1])):
                    close, = dates
                    relation = ("The reported contribution is for a different period. Mark it inapplicable for this "
                                "observation unless the passage also documents its reporting basis independently.") if close != end else (
                        "The passage says this is an included component of the reported result. Compare only like scopes."
                    )
                    instruction += f"\n\nFor candidate {key}, the contribution ends {close} and the period ends {end}. {relation}"
                    break
    if not instruction:
        return request
    body = request | {
        "messages": [messages[0] | {"content": messages[0]["content"] + instruction}, *messages[1:]],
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
        qualify=qualification_instruction, discovery_type=PolicyDiscoveries)
