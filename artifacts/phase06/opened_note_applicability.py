"""Assess the original disclosure spans supplied to the offline lookup."""

from dataclasses import dataclass, replace
from datetime import date, timedelta
import re

from frag.citations import _visible_text
from frag.income_html import Cell, EvidenceText, InlineContext, Table, TextBlock, original_span
from frag.revenue_notes import CONSOLIDATED_ACCOUNTS, _revenue_basis_gaps
from frag.revenue_selection import FilingInventory

from reviewed_extraction_pilot import Record

YEAR = r"20\d{2}"
MONTHS = ("January", "February", "March", "April", "May", "June",
          "July", "August", "September", "October", "November", "December")
MONTH = rf"(?:{'|'.join(MONTHS)})"
MONTH_DAY = rf"{MONTH} \d{{1,2}}"
FULL_DATE = rf"{MONTH_DAY}, {YEAR}"
TOTAL = re.compile(r"total (?:net )?(?:revenues?|sales)", re.I)
NUMBER = re.compile(r"\d[\d,]*")
ELIMINATIONS = re.compile(r"eliminate intercompany|intercompany (?:accounts|transactions|balances)[^.]+eliminated", re.I)
RECOGNITION = re.compile(r"recogniz\w* (?:\w+ ){0,3}revenue|revenues? (?:\w+ ){0,3}recogniz\w*", re.I)
FUTURE_PERFORMANCE_WARNING = re.compile(
    r"\bpast results should not be relied on as an indication of (?:our )?future performance\b", re.I,
)
HEDGE_RECLASSIFICATION = "us-gaap:OtherComprehensiveIncomeLossCashFlowHedgeGainLossReclassificationBeforeTax"
CONTEXT_END = re.compile(r"</xbrli:context\s*>", re.I)
EXPLICIT_MEMBER = re.compile(
    r"""<xbrldi:explicitmember\s+dimension\s*=\s*["']([^"']+)["']\s*>\s*([^<]+?)\s*</xbrldi:explicitmember\s*>""",
    re.I,
)


@dataclass(frozen=True)
class Passage:
    topic: str
    locator: Record
    text: str
    preceding: list[TextBlock]
    table: Table | None

    @property
    def rows(self) -> list[list[str]]:
        return [[cell.text for cell in row if cell.text] for row in self.table.rows] if self.table else []


def open_passage(inventory: FilingInventory, record: Record) -> Passage:
    locator = record["locator"]
    start = locator["start"]
    position = (start["line"], start["character"] - 1)
    fragment = original_span(inventory.lines, start, locator["end_exclusive"])
    if fragment != record["excerpt"]:
        raise ValueError("The pinned disclosure span differs from the original.")
    tables = [table for table in inventory.document.visible_tables if table.position == position
              and table.complete and not table.nested]
    preceding = [block for block in inventory.document.blocks if block.position < position][-12:]
    return Passage(record["topic"], locator, _visible_text(fragment), preceding, tables[0] if len(tables) == 1 else None)


def block_span(block: TextBlock) -> Record:
    if block.end is None:
        raise ValueError("The original contextual paragraph has no closing boundary.")
    return {"start": block.locator(),
            "end_exclusive": {"line": block.end[0], "character": block.end[1] + 1}}


def preceding_match(passage: Passage, pattern: str) -> TextBlock | None:
    return next((block for block in reversed(passage.preceding) if re.search(pattern, block.text, re.I)), None)


def month_day(day: date) -> str:
    return f"{MONTHS[day.month - 1]} {day.day}"


def filing_date(text: str) -> date:
    month, day, year = text.lower().replace(",", "").split()
    return date(int(year), MONTHS.index(month.capitalize()) + 1, int(day))


def annual_columns(passage: Passage, end: date) -> tuple[list[int], TextBlock | None]:
    years = next(([int(cell) for cell in row] for row in passage.rows[:4]
                  if row and all(re.fullmatch(YEAR, cell) for cell in row)), [])
    headers = " ".join(" ".join(row) for row in passage.rows[:4])
    header_period = re.search(rf"(years?|quarters?|(?:\w+ )?months?) ended ({MONTH_DAY})", headers, re.I)
    if header_period and (not header_period[1].lower().startswith("year")
                          or header_period[2].lower() != month_day(end).lower()):
        return [], None
    return years, preceding_match(passage, rf"years? ended {month_day(end)}\b") if not header_period else None


def all_operating_segments(context: InlineContext, inventory: FilingInventory) -> bool:
    line, column = context.position
    parts = []
    for index in range(line - 1, len(inventory.lines)):
        fragment = inventory.lines[index][column:] if index == line - 1 else inventory.lines[index]
        if end := CONTEXT_END.search(fragment):
            parts.append(fragment[:end.start()])
            break
        parts.append(fragment)
    html = "\n".join(parts)
    return (len(re.findall(r"<xbrldi:explicitmember\b", html, re.I)) == 1
            and not re.search(r"<(?:xbrldi:typedmember|xbrli:scenario)\b", html, re.I)
            and EXPLICIT_MEMBER.findall(html) == [("srt:ConsolidationItemsAxis", "us-gaap:OperatingSegmentsMember")])


def original_columns_agree(
    cells: list[Cell], fact: Record, inventory: FilingInventory, *, revenue: bool, aggregate_segments: bool,
) -> bool:
    inline = fact.get("inline_xbrl") or {}
    statement_contexts = inventory.document.contexts.get(inline.get("context_id", ""), [])
    if not cells or len(statement_contexts) != 1:
        return False
    identifier = statement_contexts[0].fields.get("xbrli:identifier")
    if identifier is None:
        return False
    period = fact["reporting_period"]
    display_scale = str(fact["scale"])
    for cell in cells:
        if len(cell.inline_facts) != 1:
            return False
        tag = cell.inline_facts[0].attrs
        contexts = inventory.document.contexts.get(tag.get("contextref") or "", [])
        measures = inventory.document.unit_measures.get(tag.get("unitref") or "", [])
        if (len(contexts) != 1 or [measure.text for measure in measures] != [f'iso4217:{fact["currency"]}']
                or not re.fullmatch(r"10*", display_scale) or tag.get("scale") != str(len(display_scale) - 1)):
            return False
        context = contexts[0]
        fields = {key: value.text for key, value in context.fields.items()}
        if (context.identifier_scheme != statement_contexts[0].identifier_scheme
                or fields.get("xbrli:identifier") != identifier.text or fields.get("xbrli:startdate") != period["start"]
                or fields.get("xbrli:enddate") != period["end"]):
            return False
        if revenue:
            if tag.get("name") != inline.get("concept"):
                return False
            if context.dimensioned and not (aggregate_segments and all_operating_segments(context, inventory)):
                return False
    return True


def table_judgment(
    passage: Passage, fact: Record, end: date, inventory: FilingInventory, passages: list[Passage],
) -> tuple[str, str, list[Record]]:
    years, caption = annual_columns(passage, end)
    context = [block_span(caption)] if caption else []
    if not years or len(years) != len(set(years)):
        return "unresolved", "The table needs a unique annual column tied to the statement interval.", context
    if end.year not in years:
        return "inapplicable", f"The annual columns cover {years}.", context
    if passage.table is None:
        return "unresolved", "The original table cannot be located.", context
    labels = {row[0].lower() for row in passage.rows if row}
    intersegment = "total intersegment sales" in labels
    hedge = passage.topic == "hedge"
    label = re.compile("net revenue" if hedge else "total intersegment sales", re.I) if hedge or intersegment else TOTAL
    values = []
    for row in passage.table.rows:
        nonempty = [cell for cell in row if cell.text]
        if nonempty and label.fullmatch(nonempty[0].text):
            amounts = [cell for cell, following in zip(nonempty, [*nonempty[1:], None], strict=True)
                       if NUMBER.fullmatch(cell.text) and (following is None or following.text != "%")]
            if len(years) == 1 and any(header and header[-1].lower() == "total" for header in passage.rows[:4]):
                amounts = amounts[-1:]
            if len(amounts) != len(years):
                return "unresolved", "The table values do not align with the annual headings.", context
            values.append(amounts[years.index(end.year)])
    consolidated = not (hedge or intersegment)
    elimination = preceding_match(passage, r"net sales.* of our business segments exclude intersegment sales")
    if original_columns_agree(values, fact, inventory, revenue=consolidated, aggregate_segments=elimination is not None):
        if hedge:
            return "supported", "The annual hedge table identifies amounts reclassified into net revenue.", context
        if intersegment and (elimination := preceding_match(passage, r"sales between .* excluded from our consolidated .* eliminated")):
            return "supported", "The table identifies intersegment sales eliminated from the consolidated total.", [
                *context, block_span(elimination),
            ]
        if consolidated:
            if all(cell.text.replace(",", "") == fact["raw_amount"].replace(",", "") for cell in values):
                if elimination:
                    context.append(block_span(elimination))
                return "supported", "The annual revenue breakdown reconciles to the consolidated statement total.", context
            return "unresolved", "The annual revenue breakdown conflicts with the selected statement total.", context
    if values and not any(cell.inline_facts for cell in values):
        for other in passages:
            if (other is not passage and other.topic == passage.topic and other.rows == passage.rows
                    and other.table and any(cell.inline_facts for row in other.table.rows for cell in row)):
                status, _, evidence = table_judgment(other, fact, end, inventory, [])
                if status == "supported":
                    return "supported", "This table repeats the annual amounts and headings of the verified note table.", [
                        other.locator, *evidence,
                    ]
    return "unresolved", "The table needs a comparable consolidated total for the requested interval.", context


def fiscal_year_judgment(years: set[int], fact: Record, explanation: str, context: list[Record]) -> tuple[str, str, list[Record]]:
    if not years:
        return "unresolved", "The disclosure needs a fiscal-year heading or dated reporting interval.", context
    if fact["reporting_period"]["fiscal_year"] not in years:
        return "inapplicable", f"The disclosure describes fiscal years {sorted(years)}.", context
    return "supported", explanation, context


def dated_endings(text: str, end: date) -> set[int]:
    return {int(year) for group in re.findall(
        rf"years? ended {month_day(end)}, ({YEAR}(?: and {YEAR})?)", text, re.I,
    ) for year in re.findall(YEAR, group)}


def acquisition_judgment(passage: Passage, fact: Record, start: date, end: date, text: str) -> tuple[str, str, list[Record]]:
    if "consolidated statement" in text and re.search(r"acquisition dates|dates of the respective acquisitions", text):
        years = {int(year) for year in re.findall(rf"fiscal ({YEAR}) acquisitions", text)}
        heading = preceding_match(passage, rf"^Fiscal {YEAR} Acquisitions$")
        context = [block_span(heading)] if heading else []
        if heading:
            heading_year = int(heading.text.split()[1])
            if years and years != {heading_year}:
                return "unresolved", "The acquisition paragraph and fiscal-year heading disagree.", context
            years = {heading_year}
        return fiscal_year_judgment(years, fact, "The note includes acquired operations from their acquisition dates. "
                                    "The as-filed total requires no pro forma adjustment.", context)
    if "included in the consolidated financial statements for the period from the date of acquisition" in text:
        years = {int(year) for year in re.findall(rf"to {month_day(end)}, ({YEAR})", text, re.I)}
        return fiscal_year_judgment(years, fact, "The note includes acquired operations from the closing date to year-end.", [])
    if "we acquired" in text and (years := dated_endings(text, end)):
        return fiscal_year_judgment(years, fact, "The note identifies the fiscal years of the acquisitions and their allocations.", [])
    if "no pro forma financial information" in text:
        introduction = preceding_match(passage, r"we acquired .* during the years ended")
        if introduction:
            return fiscal_year_judgment(dated_endings(introduction.text, end), fact,
                                        "The accompanying acquisition note explains the omission of immaterial pro forma results.",
                                        [block_span(introduction)])
    if "net of divestitures, increased revenue" in text:
        comparison = preceding_match(passage, rf"^During {YEAR}, we experienced the following changes in our revenue")
        if comparison and (start.month, start.day, end.month, end.day) == (1, 1, 12, 31):
            year = int(comparison.text.split()[1].rstrip(","))
            return fiscal_year_judgment({year}, fact, "The revenue bridge attributes part of the change to acquisitions net of divestitures.",
                                        [block_span(comparison)])
    closing = re.search(rf"acquisition closed on ({FULL_DATE})|^on ({FULL_DATE}), we closed our acquisition\b", text, re.I)
    if closing and (closing[1] or "period post-acquisition" in text):
        event = filing_date(closing[1] or closing[2])
        if start <= event <= end:
            return "supported", "The disclosure gives an acquisition date within the reporting interval and describes the acquired operations.", []
        return "inapplicable", f"The acquisition closed on {event.isoformat()}, outside this interval.", []
    subsequent = re.match(rf"in ({MONTH}) ({YEAR}), we acquired", text, re.I)
    if subsequent:
        month = filing_date(f"{subsequent[1]} 1 {subsequent[2]}")
        if month > end:
            return "inapplicable", f"The acquisition occurred in {MONTHS[month.month - 1]} {month.year}, after this interval.", []
    return "unresolved", "The acquisition needs a dated consolidation or revenue disclosure for the reporting interval.", []


def judgment(passage: Passage, fact: Record, inventory: FilingInventory, passages: list[Passage]) -> tuple[str, str, list[Record]]:
    text = " ".join(passage.text.lower().split())
    start, end = (date.fromisoformat(fact["reporting_period"][key]) for key in ("start", "end"))
    if passage.topic == "cash_flow":
        if "consolidated statements of cash flows" in text and "operating activities" in text:
            return "inapplicable", "The reclassification concerns presentation within operating cash flows.", []
    if passage.topic == "consolidation":
        if CONSOLIDATED_ACCOUNTS.search(text) and ELIMINATIONS.search(text):
            return "supported", "The accompanying statements include controlled entities and eliminate intercompany amounts.", []
    if passage.topic == "recognition":
        if RECOGNITION.search(text) and re.search(r"control|performance obligations?|services are provided", text):
            return "supported", "The policy explains the recognition basis presented with the annual statements.", []
    if passage.rows and passage.topic in {"revenue_breakdown", "hedge"}:
        return table_judgment(passage, fact, end, inventory, passages)
    if passage.topic == "hedge" and "recognized in various revenue line items" in text:
        caption = preceding_match(passage, r"changes in the components of accumulated other comprehensive loss")
        if caption:
            boundary = {"start": caption.locator(), "end_exclusive": passage.locator["start"]}
            bridge = _visible_text(original_span(inventory.lines, boundary["start"], boundary["end_exclusive"]))
            balances = {filing_date(day) for day in re.findall(rf"Balance as of ({FULL_DATE})", bridge)}
            if {start - timedelta(days=1), end} <= balances and "Cash Flow Hedge Adjustment(3)" in bridge:
                return ("supported", "The original rollforward and footnote tie foreign-currency hedges to reported revenue. "
                        "The rollforward aggregates hedge amounts.", [boundary])
    if passage.topic == "loyalty":
        if "points are redeemed" in text and "transaction price" in text:
            return "supported", "The policies recognize points revenue on redemption and describe estimated breakage.", []
        caption = preceding_match(passage, rf"activity of our contract liabilities during the year ended {month_day(end)}, {YEAR}")
        if caption and (passage.rows or re.match(r"^\([12]\)", text)):
            reason = ("The annual rollforward distinguishes revenue recognized from changes that had no revenue effect."
                      if passage.rows else "The footnote explains the attribution or revenue effect of the rollforward movement.")
            return fiscal_year_judgment(dated_endings(caption.text, end), fact, reason, [block_span(caption)])
    if passage.topic == "estimate_change":
        revenue_sentence = text.split(". ", 1)[0]
        years = {int(year) for year in re.findall(rf"\bin ({YEAR})", revenue_sentence)}
        if (start.month, start.day, end.month, end.day) == (1, 1, 12, 31) and "consolidated" in revenue_sentence:
            return fiscal_year_judgment(years, fact, "Booking-rate changes are included in the reported consolidated net sales.", [])
    if passage.topic == "divestiture":
        closing = re.match(rf"on ({FULL_DATE}), we completed the sale", text, re.I)
        if closing and "not been reclassified to discontinued operations" in text:
            event = filing_date(closing[1])
            if start <= event:
                return "supported", "The operating results through disposal remain in continuing operations, including comparative periods.", []
            return "inapplicable", f"The business was sold before the interval began, on {event.isoformat()}.", []
    if passage.topic == "sales_model":
        rollout = re.search(rf"during fiscal ({YEAR}(?: and {YEAR})?)", text)
        context = []
        rollout_text = text
        if not rollout and "reduction to subscription revenue" in text:
            preceding = preceding_match(passage, rf"new transaction model.*during fiscal {YEAR}")
            if preceding:
                context = [block_span(preceding)]
                rollout_text = preceding.text
        years = {int(year) for entry in re.findall(rf"(?:during|in) fiscal ({YEAR}(?: and {YEAR})?)",
                                                   rollout_text, re.I) for year in re.findall(YEAR, entry)}
        if years and (context or ("introduced" in text and "transitioned" in text)):
            return fiscal_year_judgment(years, fact, "The rollout and incentive presentation explain the reported sales basis "
                                        "during the transition. A like-for-like adjustment is outside the lookup.", context)
        return "inapplicable", "This general sales-channel description does not establish annual revenue presentation.", []
    if passage.topic == "acquisition":
        return acquisition_judgment(passage, fact, start, end, text)
    return "unresolved", "The passage needs evidence tying its scope and effect to the as-filed revenue interval.", []


def hedge_table_indicators(inventory: FilingInventory) -> list[Table]:
    """Identify net revenue hedge reclassifications independently of text-based discovery."""
    return [table for table in inventory.document.visible_tables if table.complete and not table.nested
            and any(next((cell.text.casefold() for cell in row if cell.text), "") == "net revenue"
                    and any(item.attrs.get("name") == HEDGE_RECLASSIFICATION for cell in row for item in cell.inline_facts)
                    for row in table.rows)]


def assess(
    inventory: FilingInventory, selection: Record, records: list[Record], required: list[Record],
) -> tuple[Record, dict[int, Record]]:
    passages = [open_passage(inventory, record) for record in records]
    # The discovery manifest contains no review labels. Without a received span,
    # the candidate cannot establish whether that part of the shortlist is material.
    missing = [record for record in required if not any(
        passage.topic == record["topic"] and passage.locator == record["locator"] for passage in passages
    )]
    qualifications = [(block, years) for block in inventory.document.blocks
                      if (years := _revenue_basis_gaps([
                          replace(block, parts=[FUTURE_PERFORMANCE_WARNING.sub("", block.text)])
                      ])) is None or years]
    unopened_hedges = [table for table in hedge_table_indicators(inventory)
                       if not any(passage.topic == "hedge" and passage.table is table for passage in passages)
                       and not any(record["topic"] == "hedge" and record["locator"]["start"] == EvidenceText(table.position).locator()
                                   for record in missing)]
    observations, outcomes = [], {}
    for fact in selection["observations"]:
        if fact["status"] == "verified" and not passages and not required and not unopened_hedges and not qualifications:
            observations.append(fact)
            continue
        period = fact["reporting_period"]
        decisions: list[Record] = []
        notes: list[Record] = list(fact["applicable_notes"]) if fact["status"] == "verified" else []
        gaps: list[str] = []
        supported: set[str] = set()
        identity = {"issuer": fact["company"], "scope": fact["scope"], "reporting_period": period}
        for record in missing:
            reason = f"Restore the shortlisted original {record['topic'].replace('_', ' ')} evidence."
            gaps.append(reason)
            decisions.append({"topic": record["topic"], "status": "unresolved", "reason": reason,
                              "locator": record["locator"], "context": [], **identity})
        for table in unopened_hedges:
            reason = "Open the original hedge table and establish how its net revenue row applies to this interval."
            gaps.append(reason)
            decisions.append({"topic": "hedge", "status": "unresolved", "reason": reason,
                              "locator": EvidenceText(table.position).locator(), "context": [], **identity})
        if period["start"] and fact["scope"] == "consolidated":
            for position, passage in enumerate(passages, 1):
                status, reason, context = judgment(passage, fact, inventory, passages)
                decision = {"topic": passage.topic, "status": status, "reason": reason, "locator": passage.locator,
                            "context": context, **identity}
                decisions.append(decision)
                if status == "unresolved":
                    gaps.append(reason)
                if status == "supported":
                    supported.add(passage.topic)
                    for index, locator in enumerate([passage.locator, *context]):
                        if any(note["locator"] == locator for note in notes):
                            continue
                        notes.append({"id": f"disclosure-{position}-{index}", "number": None,
                                      "title": passage.topic.replace("_", " ").capitalize(), "locator": locator})
        for block, qualified in qualifications:
            if qualified is None or period["fiscal_year"] in qualified:
                reason = "The filing flags a revenue basis or amount qualification that needs reconciliation."
                gaps.append(reason)
                decisions.append({"topic": "basis_qualification", "status": "unresolved", "reason": reason,
                                  "locator": block_span(block), "context": [], **identity})
        for topic in sorted({"consolidation", "recognition", "revenue_breakdown"} - supported):
            gaps.append(f"Provide original {topic.replace('_', ' ')} evidence for the annual consolidated observation.")
        requirements = [item for item in fact["unresolved_requirements"] if item != "applicable_notes"]
        if gaps:
            requirements.append("applicable_notes")
        updated = fact | {"unresolved_requirements": requirements,
                          "status": "provisional" if requirements else "verified"}
        if gaps:
            updated["applicable_notes_gap"] = " ".join(dict.fromkeys(gaps))
        else:
            updated["applicable_notes"] = notes
        observations.append(updated)
        outcomes[period["fiscal_year"]] = {"decisions": decisions, "gaps": list(dict.fromkeys(gaps))}
    return selection | {"observations": observations}, outcomes
