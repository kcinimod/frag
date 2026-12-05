"""Original-filing nominees for the standalone net-sales experiment."""

from dataclasses import dataclass
import re

from expanded_note_discovery import TABLE_END, location_sort_key
from frag.income_html import EvidenceText, Table, TextBlock, original_span
from frag.revenue_selection import FilingInventory
from opened_note_applicability import FULL_DATE, block_span
from reviewed_extraction_pilot import Record

NOTE_HEADING = re.compile(r"(?:Note\s+)?\d+\.\s+([A-Z][A-Z &’,/-]+)")
SEGMENTS = re.compile(r"(?:our )?segment net sales and earnings were as follows:", re.I)
GEOGRAPHY = re.compile(r".*net sales.*disaggregated by geographic(?:al)? region.*:", re.I)
EVENT = re.compile(rf"on ({FULL_DATE}), we completed the acquisition\b", re.I)
COMBINATION = re.compile(r"accounted for as a business combination.*included.*from the date of acquisition", re.I)
ANNUAL = re.compile(rf"For the year ended ({FULL_DATE})", re.I)


@dataclass(frozen=True)
class Nominee:
    record: Record
    heading: TextBlock
    lead: TextBlock
    layout: str


def note_sections(inventory: FilingInventory, title: str):
    blocks = inventory.document.blocks
    headings = [(index, match[1]) for index, block in enumerate(blocks)
                if (match := NOTE_HEADING.fullmatch(block.text))]
    for (index, heading), (end, _) in zip(headings, [*headings[1:], (len(blocks), "")]):
        if heading == title:
            boundary = blocks[end].position if end < len(blocks) else None
            yield blocks[index], blocks[index + 1:end], boundary


def table_record(inventory: FilingInventory, table: Table) -> Record:
    line, column = table.position
    for index in range(line - 1, len(inventory.lines)):
        if end := TABLE_END.search(inventory.lines[index], column if index == line - 1 else 0):
            return {
                "topic": "revenue_breakdown", "kind": "table",
                "locator": {"start": EvidenceText(table.position).locator(),
                            "end_exclusive": EvidenceText((index + 1, end.end())).locator()},
            }
    raise ValueError("The original segment disclosure table has no closing boundary.")


def segment_nominees(inventory: FilingInventory) -> list[Nominee]:
    nominees = []
    for heading, blocks, boundary in note_sections(inventory, "SEGMENT INFORMATION"):
        leads = [(block, layout) for block in blocks
                 for layout, pattern in (("segment", SEGMENTS), ("geography", GEOGRAPHY))
                 if pattern.fullmatch(block.text)]
        for table in inventory.document.visible_tables:
            if (table.nested or not table.complete or table.position <= heading.position
                    or (boundary is not None and table.position >= boundary)):
                continue
            lead = next((entry for entry in reversed(leads) if entry[0].position < table.position), None)
            if lead is None:
                continue
            rows = [[cell.text for cell in row if cell.text] for row in table.rows]
            labels = {row[0].casefold() for row in rows if row}
            segment = "net sales" in labels and any(
                ANNUAL.fullmatch(row[0]) and row[-1].casefold() == "total" for row in rows[:4] if row
            )
            geography = {"net sales:", "total"} <= labels
            if (lead[1] == "segment" and segment) or (lead[1] == "geography" and geography):
                nominees.append(Nominee(table_record(inventory, table), heading, *lead))
    return sorted(nominees, key=lambda item: location_sort_key(item.record))


def acquisition_nominees(inventory: FilingInventory) -> list[Nominee]:
    nominees = []
    for heading, blocks, _ in note_sections(inventory, "BUSINESS ACQUISITIONS"):
        for index, block in enumerate(blocks):
            if not EVENT.match(block.text):
                continue
            terms = next((other for other in blocks[index + 1:index + 4]
                          if COMBINATION.search(other.text)), None)
            if terms is None:
                continue
            locator = block_span(block) | {"end_exclusive": block_span(terms)["end_exclusive"]}
            record = {"topic": "acquisition", "kind": "paragraph", "locator": locator}
            nominees.append(Nominee(record, heading, block, "acquisition"))
    return nominees


def reopened(inventory: FilingInventory, nominee: Nominee) -> Record:
    record = nominee.record
    locator = record["locator"]
    return record | {
        "context": [block_span(nominee.heading), block_span(nominee.lead)],
        "excerpt": original_span(inventory.lines, locator["start"], locator["end_exclusive"]),
    }
