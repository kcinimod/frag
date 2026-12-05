"""Build original-derived controls for the newly tested annual table layout."""

from datetime import date
import re

from disclosure_recovery_applicability import ANNUAL_END, annual_values
from disclosure_recovery_candidates import discover_nominees, reopen_nominee
from expanded_extraction_holdout import value_byte
from frag.revenue_selection import filing_inventory
from opened_note_applicability import open_passage
from whole_filing_measurement import require


def cell_edit(original, locator, old, new, closing, *, last=False):
    start = value_byte(original, locator)
    end = original.index(closing, start)
    fragment = original[start:end]
    relative = fragment.rindex(old.encode("ascii")) if last else fragment.index(old.encode("ascii"))
    return {"offset": start + relative, "old": old, "new": new}


def annual_table_edits(original, year):
    inventory = filing_inventory(original)
    nominees = [item for item in discover_nominees(inventory)
                if item.layout == "annual_table" and item.record["topic"] == "revenue_breakdown"]
    nominee, = nominees
    passage = open_passage(inventory, reopen_nominee(inventory, nominee))
    status, target = annual_values(passage, date(year, 12, 31))
    require(status == "supported" and target is not None, "The control needs one original annual total.")
    year_header, = (cell for row in passage.table.rows for cell in row
                    if (match := ANNUAL_END.fullmatch(cell.text)) and match[2] == str(year))
    row, = (row for row in passage.table.rows if any(cell is target for cell in row))
    tag, = target.inline_facts
    regional = next(item for cell in row if cell is not target for item in cell.inline_facts
                    if any(context.dimensioned and context.fields["xbrli:enddate"].text == f"{year}-12-31"
                           for context in inventory.document.contexts[item.attrs["contextref"]]))
    tag_context = f'contextRef="{tag.attrs["contextref"]}"'
    regional_context = f'contextRef="{regional.attrs["contextref"]}"'
    value = target.text
    colspan = int(year_header.attrs["colspan"])
    require(colspan > 2, "The layout control needs a grouped annual heading.")
    return {
        "conflicting_amount": cell_edit(original, tag.locator(), value, f"{int(value.replace(',', '')) + 1:,}",
                                        b"</ix:nonFraction>", last=True),
        "wrong_scope": cell_edit(original, tag.locator(), tag_context, regional_context, b"</ix:nonFraction>"),
        "out_of_period": cell_edit(original, year_header.locator(), str(year), str(year - 3), b"</td>", last=True),
        "misaligned_columns": cell_edit(original, year_header.locator(), f'colspan="{colspan}"',
                                        f'colspan="{colspan - 2}"', b"</td>"),
    }
