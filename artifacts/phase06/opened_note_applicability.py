"""Assess the original disclosure spans supplied to the offline lookup."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
import re

from frag.citations import _visible_text
from frag.income_html import TextBlock, original_span
from frag.revenue_notes import CONSOLIDATED_ACCOUNTS, _revenue_basis_gaps
from frag.revenue_selection import FilingInventory

from reviewed_extraction_pilot import Record

YEAR = r"20\d{2}"
MONTH_DAY = r"(?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}"
FULL_DATE = rf"{MONTH_DAY}, {YEAR}"
TOTAL = re.compile(r"total (?:net )?(?:revenues?|sales)", re.I)
NUMBER = re.compile(r"\d[\d,]*")
ELIMINATIONS = re.compile(r"eliminate intercompany|intercompany (?:accounts|transactions|balances)[^.]+eliminated", re.I)
RECOGNITION = re.compile(r"recogniz\w* (?:\w+ ){0,3}revenue|revenues? (?:\w+ ){0,3}recogniz\w*", re.I)


@dataclass(frozen=True)
class Passage:
    topic: str
    locator: Record
    text: str
    preceding: list[TextBlock]
    rows: list[list[str]]


def open_passage(inventory: FilingInventory, record: Record) -> Passage:
    locator = record["locator"]
    start = locator["start"]
    position = (start["line"], start["character"] - 1)
    fragment = original_span(inventory.lines, start, locator["end_exclusive"])
    if fragment != record["excerpt"]:
        raise ValueError("The pinned disclosure span differs from the original.")
    tables = [table for table in inventory.document.visible_tables if table.position == position
              and table.complete and not table.nested]
    rows = [[cell.text for cell in row if cell.text] for table in tables for row in table.rows]
    preceding = [block for block in inventory.document.blocks if block.position < position][-12:]
    return Passage(record["topic"], locator, _visible_text(fragment), preceding, rows)


def block_span(block: TextBlock) -> Record:
    if block.end is None:
        raise ValueError("The original contextual paragraph has no closing boundary.")
    return {"start": block.locator(),
            "end_exclusive": {"line": block.end[0], "character": block.end[1] + 1}}


def preceding_match(passage: Passage, pattern: str) -> TextBlock | None:
    return next((block for block in reversed(passage.preceding) if re.search(pattern, block.text, re.I)), None)


def annual_columns(passage: Passage, start: date, end: date) -> tuple[list[int], TextBlock | None]:
    years = next(([int(cell) for cell in row] for row in passage.rows[:4]
                  if row and all(re.fullmatch(YEAR, cell) for cell in row)), [])
    headers = " ".join(" ".join(row) for row in passage.rows[:4])
    month_day = f"{end:%B} {end.day}"
    caption = preceding_match(passage, rf"years? ended {month_day}\b")
    if (start.month, start.day, end.month, end.day) == (1, 1, 12, 31):
        return years, caption
    if not re.search(rf"year(?:s)? ended {month_day}\b", headers, re.I) and caption is None:
        return [], None
    return years, caption


def table_judgment(passage: Passage, fact: Record, start: date, end: date) -> tuple[str, str, list[Record]]:
    years, caption = annual_columns(passage, start, end)
    context = [block_span(caption)] if caption else []
    if not years or len(years) != len(set(years)):
        return "unresolved", "The table needs a unique annual column tied to the statement interval.", context
    if end.year not in years:
        return "inapplicable", f"The annual columns cover {years}.", context
    if passage.topic == "hedge" and any(row and row[0].casefold() == "net revenue" for row in passage.rows):
        return "supported", "The annual hedge table identifies amounts reclassified into net revenue.", context
    if any(row and row[0].casefold() == "total intersegment sales" for row in passage.rows):
        elimination = preceding_match(passage, r"sales between .* excluded from our consolidated .* eliminated")
        if elimination:
            return "supported", "The table identifies intersegment sales eliminated from the consolidated total.", [
                block_span(elimination),
            ]
    totals = [row[1:] for row in passage.rows if row and TOTAL.fullmatch(row[0])]
    amounts = [[cell for cell in row if NUMBER.fullmatch(cell)] for row in totals]
    if len(years) == 1 and any(row and row[-1].casefold() == "total" for row in passage.rows[:4]):
        amounts = [row[-1:] for row in amounts]
    if amounts and all(len(row) == len(years) for row in amounts):
        index = years.index(end.year)
        if all(row[index].replace(",", "") == fact["raw_amount"].replace(",", "") for row in amounts):
            return "supported", "The annual revenue breakdown reproduces the consolidated statement total.", context
        return "unresolved", "The annual revenue breakdown conflicts with the selected statement total.", context
    return "unresolved", "The table needs a comparable consolidated total for the requested interval.", context


def fiscal_year_judgment(years: set[int], fact: Record, explanation: str, context: list[Record]) -> tuple[str, str, list[Record]]:
    if not years:
        return "unresolved", "The disclosure needs a fiscal-year heading or dated reporting interval.", context
    if fact["reporting_period"]["fiscal_year"] not in years:
        return "inapplicable", f"The disclosure describes fiscal years {sorted(years)}.", context
    return "supported", explanation, context


def dated_endings(text: str, end: date) -> set[int]:
    return {int(year) for group in re.findall(
        rf"years? ended {end:%B} {end.day}, ({YEAR}(?: and {YEAR})?)", text, re.I,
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
        years = {int(year) for year in re.findall(rf"to {end:%B} {end.day}, ({YEAR})", text, re.I)}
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
        event = datetime.strptime(closing[1] or closing[2], "%B %d, %Y").date()
        if start <= event <= end:
            return "supported", "The disclosure gives an acquisition date within the reporting interval and describes the acquired operations.", []
        return "inapplicable", f"The acquisition closed on {event.isoformat()}, outside this interval.", []
    subsequent = re.match(rf"in ([a-z]+ {YEAR}), we acquired", text)
    if subsequent:
        month = datetime.strptime(subsequent[1], "%B %Y").date()
        if month > end:
            return "inapplicable", f"The acquisition occurred in {month:%B %Y}, after this interval.", []
    return "unresolved", "The acquisition needs a dated consolidation or revenue disclosure for the reporting interval.", []


def judgment(passage: Passage, fact: Record, inventory: FilingInventory) -> tuple[str, str, list[Record]]:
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
        return table_judgment(passage, fact, start, end)
    if passage.topic == "hedge" and "recognized in various revenue line items" in text:
        caption = preceding_match(passage, r"changes in the components of accumulated other comprehensive loss")
        if caption:
            boundary = {"start": caption.locator(), "end_exclusive": passage.locator["start"]}
            bridge = _visible_text(original_span(inventory.lines, boundary["start"], boundary["end_exclusive"]))
            balances = {datetime.strptime(day, "%B %d, %Y").date()
                        for day in re.findall(rf"Balance as of ({FULL_DATE})", bridge)}
            if {start - timedelta(days=1), end} <= balances and "Cash Flow Hedge Adjustment(3)" in bridge:
                return ("supported", "The original rollforward and footnote tie foreign-currency hedges to reported revenue. "
                        "The rollforward aggregates hedge amounts.", [boundary])
    if passage.topic == "loyalty":
        if "points are redeemed" in text and "transaction price" in text:
            return "supported", "The policies recognize points revenue on redemption and describe estimated breakage.", []
        caption = preceding_match(passage, rf"activity of our contract liabilities during the year ended {end:%B} {end.day}, {YEAR}")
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
            event = datetime.strptime(closing[1], "%B %d, %Y").date()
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


def assess(inventory: FilingInventory, selection: Record, records: list[Record]) -> tuple[Record, Record]:
    passages = [open_passage(inventory, record) for record in records]
    observations, outcomes = [], {}
    for fact in selection["observations"]:
        if fact["status"] == "verified" and not passages:
            observations.append(fact)
            continue
        period = fact["reporting_period"]
        decisions: list[Record] = []
        notes: list[Record] = []
        gaps: list[str] = []
        supported: set[str] = set()
        if period["start"] and fact["scope"] == "consolidated":
            for position, passage in enumerate(passages, 1):
                status, reason, context = judgment(passage, fact, inventory)
                decision = {"topic": passage.topic, "status": status, "reason": reason, "locator": passage.locator,
                            "context": context, "issuer": fact["company"], "scope": fact["scope"],
                            "reporting_period": period}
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
        if supported >= {"consolidation", "recognition"}:
            first = next(passage.locator["start"] for passage in passages if passage.topic == "consolidation")
            after = (first["line"], first["character"] - 1)
            for block in inventory.document.blocks:
                if block.position < after:
                    continue
                qualified = _revenue_basis_gaps([block])
                if qualified is None or period["fiscal_year"] in qualified:
                    reason = "The filing flags a revenue basis or amount qualification that needs reconciliation."
                    gaps.append(reason)
                    decisions.append({"topic": "basis_qualification", "status": "unresolved", "reason": reason,
                                      "locator": block_span(block), "context": [], "issuer": fact["company"],
                                      "scope": fact["scope"], "reporting_period": period})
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
