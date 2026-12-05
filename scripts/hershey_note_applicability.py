"""Bind the experiment's original disclosure nominees to a checked observation."""

from datetime import date
import re

from frag.income_html import Cell
from frag.revenue_selection import FilingInventory
from hershey_note_discovery import ANNUAL, COMBINATION, EVENT, Nominee
from opened_note_applicability import (
    MONTH_DAY, NUMBER, YEAR, Passage, block_span, filing_date, month_day, original_columns_agree,
)
from reviewed_extraction_pilot import Record

GEOGRAPHIC_YEARS = re.compile(rf"For the years ended ({MONTH_DAY}),", re.I)


def total_cell(passage: Passage, layout: str, end: date) -> tuple[Cell | None, str, str]:
    if passage.table is None:
        return None, "unresolved", "The original table cannot be reopened."
    rows = [[cell for cell in row if cell.text] for row in passage.table.rows]
    headings = [(index, match) for index, row in enumerate(rows[:4]) if row
                if (match := (ANNUAL if layout == "segment" else GEOGRAPHIC_YEARS).fullmatch(row[0].text))]
    if len(headings) != 1:
        return None, "unresolved", "The disclosure needs one original annual heading."
    start_row, heading = headings[0]
    header = rows[start_row]
    if layout == "segment":
        if filing_date(heading[1]) != end:
            return None, "inapplicable", "The segment table describes another fiscal interval."
        labels = [cell.text.casefold() for cell in header[1:]]
        if labels.count("total") != 1:
            return None, "unresolved", "The segment table needs a unique total column."
        column = labels.index("total")
        totals = [row for row in rows[start_row + 1:] if row and row[0].text.casefold() == "net sales"]
    else:
        if heading[1].casefold() != month_day(end).casefold():
            return None, "unresolved", "The geographic year end differs from the statement."
        labels = [cell.text for cell in header[1:]]
        if (not labels or len(labels) != len(set(labels))
                or any(not re.fullmatch(YEAR, label) for label in labels)):
            return None, "unresolved", "The geographic table needs unique annual columns."
        if str(end.year) not in labels:
            return None, "inapplicable", "The geographic table describes another fiscal interval."
        column = labels.index(str(end.year))
        section = [i for i, row in enumerate(rows[start_row + 1:], start_row + 1)
                   if row and row[0].text.casefold() == "net sales:"]
        if len(section) != 1:
            return None, "unresolved", "The geographic table needs a unique net-sales section."
        totals = []
        for row in rows[section[0] + 1:]:
            if row and row[0].text.endswith(":"):
                break
            if row and row[0].text.casefold() == "total":
                totals.append(row)
    if len(totals) == 1:
        values = [cell for cell in totals[0][1:] if NUMBER.fullmatch(cell.text)]
        if len(values) == len(labels):
            return values[column], "supported", ""
    return None, "unresolved", "The original net-sales totals do not align with the table headings."


def targeted_judgment(
    nominee: Nominee, passage: Passage, fact: Record, inventory: FilingInventory,
    counterparts: list[Passage],
) -> tuple[str, str, list[Record]]:
    context = [block_span(nominee.heading)]
    start, end = (date.fromisoformat(fact["reporting_period"][key]) for key in ("start", "end"))
    if nominee.layout == "acquisition":
        event = EVENT.match(passage.text)
        if event is None or not COMBINATION.search(passage.text):
            return "unresolved", "The acquisition needs its original date and inclusion terms.", context
        acquired = filing_date(event[1])
        if start <= acquired <= end:
            return "supported", "The original acquisition terms include acquired operations from the fiscal closing date.", context
        return "inapplicable", f"The acquisition on {acquired.isoformat()} falls outside the requested interval.", context

    context.append(block_span(nominee.lead))
    total, status, gap = total_cell(passage, nominee.layout, end)
    if total is None:
        return status, gap, context
    if not original_columns_agree([total], fact, inventory, revenue=True, aggregate_segments=False):
        return "unresolved", "The net-sales total needs the statement issuer, period, consolidated scope, concept, and units.", context
    tag = total.inline_facts[0].attrs
    if tag.get("sign") == "-" or total.text.replace(",", "") != fact["raw_amount"].replace(",", ""):
        return "unresolved", "The disclosed net-sales total conflicts with the original consolidated statement amount.", context
    counterpart_layout = "geography" if nominee.layout == "segment" else "segment"
    if not any(total_cell(other, counterpart_layout, end)[0] is not None for other in counterparts):
        return "unresolved", f"Open the original {counterpart_layout} net-sales total for this fiscal interval.", context
    return "supported", "The original net-sales total reconciles to the consolidated statement for this fiscal interval.", context
