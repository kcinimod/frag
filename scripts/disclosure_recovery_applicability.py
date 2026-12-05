"""Bind nominated note evidence to the selected consolidated annual revenue."""

from calendar import monthrange
from datetime import date
from decimal import Decimal
import re

from disclosure_recovery_candidates import (
    ACQUISITION, ASSET_TERMS, CONSOLIDATION, ELIMINATIONS, HEDGE_ROW, RECOGNITION_BASIS, SCOPE,
)
from frag.income_html import UnsupportedLayout, table_grid
from opened_note_applicability import (
    CONTEXT_END, EXPLICIT_MEMBER, HEDGE_RECLASSIFICATION, MONTH_DAY, TOTAL, YEAR,
    block_span, filing_date, month_day, original_columns_agree, preceding_match,
)

AMOUNT = re.compile(r"(?:-?\d[\d,]*(?:\.\d+)?|\(\d[\d,]*(?:\.\d+)?\))")
ANNUAL_END = re.compile(rf"(?:for the )?years? ended ({MONTH_DAY})(?:, ({YEAR}))?", re.I)
DIMENSION_START = re.compile(r"<(?:[\w.-]+:)?(segment|explicitmember|typedmember|scenario)\b", re.I)
HEDGE_DIMENSIONS = {
    ("us-gaap:ReclassificationOutOfAccumulatedOtherComprehensiveIncomeAxis",
     "us-gaap:ReclassificationOutOfAccumulatedOtherComprehensiveIncomeMember"),
    ("us-gaap:StatementEquityComponentsAxis", "us-gaap:AccumulatedGainLossNetCashFlowHedgeParentMember"),
}


def annual_values(passage, end):
    if passage.table is None:
        return None, None
    try:
        grid = table_grid(passage.table)
    except UnsupportedLayout:
        return None, None
    rows = [[slot for slot in row.cells if slot.cell.text] for row in grid]
    rows = [row for row in rows if row]
    annual = [(index, slot, match) for index, row in enumerate(rows[:3]) for slot in row
              if (match := ANNUAL_END.fullmatch(slot.cell.text.rstrip(",")))]
    if not annual or len({index for index, _, _ in annual}) != 1:
        return None, None
    index = annual[0][0]
    if any(match[1].casefold() != month_day(end).casefold() for _, _, match in annual):
        return None, None
    columns = []
    if all(match[2] for _, _, match in annual):
        if index + 1 >= len(rows):
            return None, None
        totals = [slot for slot in rows[index + 1] if slot.cell.text.casefold() == "total"]
        if len(totals) != len(annual):
            return None, None
        for _, heading, match in annual:
            matches = [slot for slot in totals if within(slot.columns, heading.columns)]
            if len(matches) != 1:
                return None, None
            columns.append((int(match[2]), matches[0].columns))
    elif len(annual) == 1 and not annual[0][2][2]:
        year_rows = [[slot for slot in row if re.fullmatch(YEAR, slot.cell.text)]
                     for row in rows[index + 1:index + 3]]
        year_rows = [row for row in year_rows if row]
        if len(year_rows) != 1:
            return None, None
        heading = annual[0][1]
        if any(not within(slot.columns, heading.columns) for slot in year_rows[0]):
            return None, None
        columns = [(int(slot.cell.text), slot.columns) for slot in year_rows[0]]
    years = [year for year, _ in columns]
    if not years:
        return None, None
    if len(years) != len(set(years)):
        return None, None
    if end.year not in years:
        return "inapplicable", None

    candidates = []
    for row in rows[index + 1:]:
        label = row[0].cell.text
        if passage.topic == "hedge":
            relevant = HEDGE_ROW.search(label) and (
                "into product sales" in label.casefold()
                or any(slot.cell.text.casefold() in {"revenue", "revenues", "net revenue"} for slot in row[1:])
            )
        else:
            relevant = TOTAL.fullmatch(label)
        if relevant:
            candidates.append([slot for slot in row[1:] if AMOUNT.fullmatch(slot.cell.text)])
    if len(candidates) != 1:
        return None, None
    matched = {}
    for year, bounds in columns:
        values = [slot.cell for slot in candidates[0] if within(slot.columns, bounds)]
        if len(values) != 1:
            return None, None
        matched[year] = values[0]
    return "supported", matched[end.year]


def within(inner, outer):
    return outer.start <= inner.start < inner.stop <= outer.stop


def consolidated_hedge(cell, fact, inventory):
    if not original_columns_agree([cell], fact, inventory, revenue=False, aggregate_segments=False):
        return False
    tag = cell.inline_facts[0].attrs
    original, = inventory.document.contexts[tag["contextref"]]
    line, column = original.position
    fragments = []
    for i in range(line - 1, len(inventory.lines)):
        line_text = inventory.lines[i][column:] if i == line - 1 else inventory.lines[i]
        if closing := CONTEXT_END.search(line_text):
            fragments.append(line_text[:closing.start()])
            break
        fragments.append(line_text)
    else:
        return False
    context = "\n".join(fragments)
    starts = DIMENSION_START.findall(context.casefold())
    if not starts:
        return not original.dimensioned and tag["name"] == HEDGE_RECLASSIFICATION
    if not original.dimensioned or tag["name"] != fact["inline_xbrl"]["concept"]:
        return False
    members = EXPLICIT_MEMBER.findall(context)
    return (len(members) == len(HEDGE_DIMENSIONS) and set(members) == HEDGE_DIMENSIONS
            and starts == ["segment", *(["explicitmember"] * len(members))])


def table_judgment(passage, fact, inventory, end, context):
    status, amount = annual_values(passage, end)
    if status == "inapplicable":
        return "unresolved", "The original annual table covers other years. Open the requested interval.", context
    if amount is None:
        return "unresolved", "The original note needs a unique annual amount in the requested column.", context
    if passage.topic == "hedge":
        if consolidated_hedge(amount, fact, inventory):
            return "supported", "The original annual table reclassifies hedge effects into a consolidated revenue line.", context
        return "unresolved", "The revenue hedge row needs original consolidated scope, issuer, interval, and monetary context.", context
    if not original_columns_agree([amount], fact, inventory, revenue=True, aggregate_segments=False):
        return "unresolved", "The note total needs the statement issuer, exact period, scope, concept, and units.", context
    if (amount.text.startswith("(") or amount.inline_facts[0].attrs.get("sign") == "-"
            or Decimal(amount.text.replace(",", "")) != Decimal(fact["raw_amount"].replace(",", ""))
    ):
        return "unresolved", "The original note total conflicts with the mapped consolidated revenue.", context
    return "supported", "The original annual note total reconciles to consolidated revenue.", context


def targeted_judgment(nominee, passage, fact, inventory):
    context = nominee.record["context"] if nominee else []
    text = " ".join(passage.text.split())
    start, end = (date.fromisoformat(fact["reporting_period"][key]) for key in ("start", "end"))
    if nominee and nominee.layout == "annual_table":
        return table_judgment(passage, fact, inventory, end, context)
    if passage.topic == "consolidation" and CONSOLIDATION.search(text) and ELIMINATIONS.search(text):
        heading = preceding_match(passage, SCOPE.pattern)
        if context or heading or SCOPE.match(text):
            return ("supported", "The original presentation policy governs the accompanying consolidated statements.",
                    context or ([block_span(heading)] if heading else []))
    if nominee and nominee.layout == "recognition" and RECOGNITION_BASIS.search(passage.text):
        return "supported", "The original recognition policy sets the basis of the accompanying annual revenue.", context
    if nominee and nominee.layout == "hedging_policy":
        return "unresolved", "Tie the forecast-revenue hedge policy to original annual revenue reclassification evidence.", context
    if nominee and nominee.layout == "dated_acquisition":
        event = ACQUISITION.search(passage.text)
        if event:
            dates = [filing_date(event[2])] if event[2] else []
            if event[1]:
                month, year = event[1].split()
                first = filing_date(f"{month} 1, {year}")
                dates = [first, first.replace(day=monthrange(first.year, first.month)[1])]
            if all(day < start for day in dates) or all(day > end for day in dates):
                return "inapplicable", "The disclosed closing falls outside the requested interval.", context
            if (all(start <= day <= end for day in dates) and ASSET_TERMS.search(passage.text)
                    and re.search(r"became our wholly-owned subsidiary", passage.text, re.I)
                    and re.search(r"consolidated statements of operations", passage.text, re.I)):
                return "supported", "The asset acquisition terms identify the controlled entity and consolidated reporting effects.", context
        return "unresolved", "The acquisition needs terms connecting the closing to consolidated reporting for this interval.", context
    return None
