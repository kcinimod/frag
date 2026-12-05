"""Nominate original note structures for the #115 standalone experiment."""

from dataclasses import dataclass
import re

from expanded_note_discovery import location_sort_key
from frag.income_html import original_span
from hershey_note_discovery import NOTE_HEADING, table_record
from opened_note_applicability import FULL_DATE, MONTH, RECOGNITION, block_span
from reviewed_extraction_pilot import Record

HEADING = re.compile(r"note\s+\d+\s*[-–—.]\s*(.+)", re.I)
SCOPE = re.compile(r"(?:basis of presentation|principles of consolidation)", re.I)
CONSOLIDATION = re.compile(r"consolidated financial statements.*include the accounts.*subsidiaries", re.I)
ELIMINATIONS = re.compile(r"intercompany.*eliminated", re.I)
POLICY = re.compile(r"^revenue recognition\b", re.I)
RECOGNITION_BASIS = re.compile(r"performance obligations?|control.*transfer|transfer.*control|revenues? are measured", re.I)
POLICY_END = re.compile(r"^research and development costs[.:]|^(?:\w+ )*system leasing$", re.I)
HEDGE_POLICY = re.compile(r"foreign currency and other hedging instruments", re.I)
ACQUISITION = re.compile(rf"(?:in ({MONTH} 20\d{{2}}), we completed the acquisition|on ({FULL_DATE}), we acquired)", re.I)
ASSET_TERMS = re.compile(r"accounted for (?:this|the) transaction as an asset acquisition", re.I)
BREAKDOWN_CAPTION = re.compile(
    r"summarizes our total revenues\s*:|revenue disaggregated by geography|"
    r"reconciles total reportable segment revenue to total revenue", re.I,
)
HEDGE_CAPTION = re.compile(r"effect of our derivative contracts on our consolidated financial statements|"
                           r"reclassified from aoci to our consolidated statements of operations", re.I)
HEDGE_ROW = re.compile(r"reclassified.*into product sales|unrealized gains.*cash flow hedges", re.I)


@dataclass(frozen=True)
class Nominee:
    record: Record
    layout: str


def paragraph(topic, layout, start, end, *context):
    locator = block_span(start) | {"end_exclusive": block_span(end)["end_exclusive"]}
    return Nominee({"topic": topic, "kind": "paragraph", "locator": locator,
                    "context": [block_span(block) for block in context]}, layout)


def policy_nominees(blocks, headings):
    accounting_notes = [(index, end) for (index, _, title), (end, _, _) in zip(headings, headings[1:])
                        if "accounting policies" in title]
    for index, heading in enumerate(blocks):
        following = blocks[index + 1:index + 5]
        if SCOPE.search(heading.text):
            for block in [heading, *following[:1]]:
                if CONSOLIDATION.search(block.text) and ELIMINATIONS.search(block.text):
                    yield paragraph("consolidation", "consolidation", block, block, heading)
                    break
        boundary = next((end for start, end in accounting_notes if start < index < end), None)
        if boundary is not None and POLICY.match(heading.text):
            window = blocks[index:min(index + 33, boundary)]
            end = next((i for i, block in enumerate(window[1:], 1) if POLICY_END.search(block.text)), None)
            candidates = window[:end] if end else window[:5]
            if any(RECOGNITION_BASIS.search(block.text) for block in candidates):
                yield paragraph("recognition", "recognition", heading, candidates[-1])
        if HEDGE_POLICY.fullmatch(heading.text) and len(following) >= 3:
            terms = " ".join(block.text for block in following[:3]).lower()
            if "forecasted" in terms and "revenue" in terms and "cash flow hedges" in terms:
                yield paragraph("hedge", "hedging_policy", heading, following[2])


def note_titles(blocks):
    for index, block in enumerate(blocks):
        match = NOTE_HEADING.fullmatch(block.text) or HEADING.fullmatch(block.text)
        if match:
            yield index, block, match[1].casefold()


def acquisition_nominees(blocks, headings):
    for (index, heading, title), (boundary, _, _) in zip(headings, headings[1:]):
        if not ("acquisition" in title or "business combination" in title):
            continue
        for i in range(index + 1, boundary):
            block = blocks[i]
            if not ACQUISITION.match(block.text):
                continue
            lead = blocks[i - 1]
            next_block = blocks[i + 1] if i + 1 < boundary else block
            end = next_block if ASSET_TERMS.search(next_block.text) else block
            yield paragraph("acquisition", "dated_acquisition", block, end, heading, lead)


def table_nominees(inventory, blocks, headings):
    tables = [table for table in inventory.document.visible_tables if table.complete and not table.nested]
    for index, block in enumerate(blocks[:-1]):
        breakdown = BREAKDOWN_CAPTION.search(block.text)
        if not breakdown and not HEDGE_CAPTION.search(block.text):
            continue
        heading = next((heading for i, heading, _ in reversed(headings) if i < index), None)
        if not heading:
            continue
        next_block = next((other for other in blocks[index + 1:] if other.text.strip("_ ")), None)
        if next_block is None:
            continue
        table = next((table for table in tables if block.position < table.position < next_block.position), None)
        if table is None:
            continue
        rows = [[cell.text for cell in row if cell.text] for row in table.rows]
        labels = [row[0] for row in rows if row]
        if breakdown and not any(re.fullmatch(r"total (?:net )?revenues?", label, re.I) for label in labels):
            continue
        if not breakdown and not any(HEDGE_ROW.search(label) for label in labels):
            continue
        record = table_record(inventory, table)
        context = [block_span(heading), block_span(block) | {"end_exclusive": record["locator"]["start"]}]
        if breakdown:
            # Keep the original numbered definitions with the columns they qualify.
            footnotes = []
            for following in blocks[index + 1:]:
                if following.position <= table.position:
                    continue
                if not re.match(r"^\(\d+\)", following.text):
                    break
                footnotes.append(following)
            if footnotes:
                context.append({"start": record["locator"]["end_exclusive"],
                                "end_exclusive": block_span(footnotes[-1])["end_exclusive"]})
        else:
            for nearby in blocks[max(0, index - 6):index]:
                if re.search(r"forecasted product sales", nearby.text, re.I):
                    context.append(block_span(nearby))
        topic = "revenue_breakdown" if breakdown else "hedge"
        yield Nominee(record | {"topic": topic, "context": context}, "annual_table")


def discover_nominees(inventory, existing):
    blocks = [block for block in inventory.document.blocks if block.end is not None]
    headings = [*note_titles(blocks), (len(blocks), None, "")]
    nominees = [*acquisition_nominees(blocks, headings),
                *table_nominees(inventory, blocks, headings)]
    policies = list(policy_nominees(blocks, headings))
    if nominees or any(item.layout == "hedging_policy" for item in policies):
        nominees.extend(policies)
    # The frozen lookup already has policy nominees in several filings. Keep
    # their original checks and add a policy passage only when it fills a gap.
    policy_topics = {record["topic"] for record in existing} & {"consolidation", "recognition"}
    return sorted((item for item in nominees if item.layout not in policy_topics),
                  key=lambda item: location_sort_key(item.record))


def reopen_nominee(inventory, nominee):
    locator = nominee.record["locator"]
    return nominee.record | {
        "excerpt": original_span(inventory.lines, locator["start"], locator["end_exclusive"]),
    }
