"""Verify a directly reported fiscal quarter against an original Inline XBRL filing."""

from dataclasses import dataclass
from datetime import date, timedelta
import hashlib
import re
from typing import Any

from frag.citations import citation_lines
from frag.dated_revenue import (
    CONTRACT_REVENUE_CONCEPTS, DATE_MONTHS, _issuer_name, _original_cover_end, _share_exception_base,
    displayed_money_scale,
)
from frag.income_html import EvidenceText, GridCell, InlineContext, InlineFact, StatementHTML, Table, UnsupportedLayout, table_grid
from frag.revenue import _normalize
from frag.revenue_selection import REVENUE_LABELS, _consolidated_heading, is_explicit_revenue_total
from frag.store import SourceError

FOCUS = {1: "Q1", 2: "Q2", 3: "Q3", 4: "FY"}
COVER_FIELDS = {
    "cover_registrant": "entityregistrantname", "cover_cik": "entitycentralindexkey",
    "cover_form": "documenttype", "cover_period_end": "documentperiodenddate",
    "fiscal_year_focus": "documentfiscalyearfocus", "fiscal_period_focus": "documentfiscalperiodfocus",
}
CIK_SCHEMES = {"http://www.sec.gov/CIK", "https://www.sec.gov/CIK"}
REVENUE_CONCEPTS = CONTRACT_REVENUE_CONCEPTS | {"us-gaap:revenues"}
DATE = re.compile(r"\b([a-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})\b", re.I)
ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
MONTH_DAY = re.compile(r"[a-z]+\.?\s+\d{1,2},?", re.I)
PERIOD_MONTH_DAY = re.compile(r"\b(?:ended|ending)\s+([a-z]+\.?\s+\d{1,2},?)$", re.I)
DURATION = re.compile(r"\b(\d{1,2}|three|six|nine|twelve|thirteen|fourteen|twenty-six|thirty-nine)"
                      r"[- ](months?|weeks?)(?:\s+ended|\s+ending)?\b", re.I)
COUNTS = {"three": 3, "six": 6, "nine": 9, "twelve": 12, "thirteen": 13, "fourteen": 14,
          "twenty-six": 26, "thirty-nine": 39}
QUARTER = re.compile(r"\b(?:(first|second|third|fourth)\s+(?:fiscal\s+)?quarter|q\s*([1-4]))\b", re.I)
QUARTER_NUMBERS = {"first": 1, "second": 2, "third": 3, "fourth": 4}
PERIOD_ENDED = re.compile(r"\b(?:quarters?|years?|year.to.date|months?|weeks?)\s+(?:ended|ending)\b", re.I)
QUARTERLY_RESULTS = re.compile(
    r"(?:\d+\.\s*)?(?:(?:selected|unaudited|consolidated|supplementary)\s+)*quarterly\s+"
    r"(?:(?:consolidated|financial|operating)\s+)*(?:results|data|information)"
    r"(?:\s*\(unaudited\))?", re.I,
)
EARNINGS = re.compile(r"\b(?:gross profit|operating (?:income|loss)|net (?:income|earnings|loss))\b", re.I)
NOTE_HEADING = re.compile(r"^(?:note\s+(\d+)(?:\s*[-–—.:]\s*|\s+)|(\d+)\.\s+)[A-Za-z].+$", re.I)
NOTE_REFERENCE = re.compile(r"\b(?:see|refer to|described in|discussed in)\s+note\s+(\d+)\b|\(note\s+(\d+)\)", re.I)
LABELED_NOTE = re.compile(r"\s*\(note\s+\d+\)\s*$", re.I)
NOTES_SECTION = re.compile(
    r"^notes to (?:the )?(?:unaudited )?(?:condensed )?consolidated (?:condensed )?financial statements\b", re.I,
)
NOTES_END = re.compile(r"^(?:item\s+\d+[a-z]?\b|management.s discussion and analysis\b|signatures$)", re.I)
NOTE_TOPIC = re.compile(r"\b(?:basis of presentation|significant accounting policies|principles of consolidation|"
                        r"consolidation policy|revenue recognition|recognition of revenue|fiscal (?:year|calendar)|"
                        r"(?:net )?(?:sales|revenue)(?: from contracts with customers)?$)\b", re.I)
BASIS_TEXT = re.compile(r"\b(?:(?:conform to|in conformity with) "
                        r"(?:(?:United States|U\.?S\.?) )?generally accepted accounting principles|"
                        r"(?:prepared|in accordance).{0,60}accounting principles generally accepted|"
                        r"financial statements include the accounts of .{1,120}subsidiar\w*|"
                        r"prepared on a consolidated basis)\b", re.I)
REVENUE_NOTE = re.compile(r"\b(?:recogniz\w*|recast|restat\w*|revision)\b.{0,120}\b(?:revenues?|net sales)\b|"
                          r"\b(?:revenues?|net sales)\b.{0,120}\b(?:recogniz\w*|recast|restat\w*|revision)\b", re.I)
UNRESOLVED_BASIS = re.compile(r"\b(?:recast|restat\w*|non.?reliance|should not be relied upon)\b", re.I)
WEEK_QUARTER = re.compile(r"\b(13|14)[- ]week quarters?\b", re.I)


@dataclass(frozen=True)
class Cover:
    cik: str
    end: date
    values: dict[str, EvidenceText]

    def locators(self) -> dict[str, dict[str, int]]:
        return {key: value.locator() for key, value in self.values.items()}


@dataclass(frozen=True)
class Column:
    value: GridCell
    headers: tuple[GridCell, ...]
    end: date | None
    quarter: int | None
    length: tuple[str, int] | None
    reason: str

    def record(self, table: Table) -> dict[str, Any]:
        return {
            "header": " ".join(cell.cell.text for cell in self.headers),
            "end": self.end.isoformat() if self.end else None,
            "disposition": self.reason,
            "locator": self.value.locator(table, original_position=True),
        }


@dataclass(frozen=True)
class Statement:
    table: Table
    rows: list[list[GridCell]]
    heading: EvidenceText
    label: GridCell
    quarterly_results: bool

    def locate(self, cell: GridCell) -> dict[str, int]:
        return cell.locator(self.table, original_position=True)


def _document(original: bytes) -> StatementHTML:
    document = StatementHTML(inventory=True)
    document.feed(original.decode("utf-8-sig"))
    document.close()
    return document


def _unique[T](items: list[T]) -> T | None:
    return items[0] if len(items) == 1 else None


def _cik(value: str) -> str | None:
    if not re.fullmatch(r"[0-9]{1,10}", value):
        return None
    return value.lstrip("0") or None


def _context(document: StatementHTML, tagged: InlineFact, cik: str) -> InlineContext | None:
    context = _unique(document.contexts.get(tagged.attrs.get("contextref") or "", []))
    if (context is None or context.dimensioned or context.identifier_scheme not in CIK_SCHEMES
            or (identifier := context.fields.get("xbrli:identifier")) is None or _cik(identifier.text) != cik):
        return None
    return context


def _context_date(context: InlineContext, field: str) -> date | None:
    value = context.fields.get(f"xbrli:{field}")
    try:
        return date.fromisoformat(value.text) if value else None
    except ValueError:
        return None


def _cover(document: StatementHTML, fiscal_year: int, fiscal_quarter: int, cik: str | None) -> Cover | None:
    if fiscal_quarter not in FOCUS:
        return None
    values = {key: value for key, concept in COVER_FIELDS.items()
              if (value := _unique(document.cover_facts.get(f"dei:{concept}", []))) is not None}
    if len(values) != len(COVER_FIELDS):
        return None
    cover_cik = _cik(values["cover_cik"].text)
    form = "10-K" if fiscal_quarter == 4 else "10-Q"
    if (not cover_cik or (cik is not None and _cik(cik) != cover_cik)
            or values["cover_form"].text.upper() != form
            or values["fiscal_year_focus"].text != str(fiscal_year)
            or values["fiscal_period_focus"].text.upper() != FOCUS[fiscal_quarter]):
        return None
    end = _original_cover_end(document)
    visible_end = values["cover_period_end"]
    if (end is None and isinstance(visible_end, InlineFact) and "continuedat" not in visible_end.attrs
            and MONTH_DAY.fullmatch(visible_end.text)):
        block = _unique([block for block in document.blocks if block.end
                         and block.position < visible_end.position < block.end and visible_end.text in block.text])
        if block:
            end = _date(block.text)
            values["cover_displayed_period"] = block
    if end is None:
        return None
    for key in ("fiscal_year_focus", "fiscal_period_focus"):
        value = values[key]
        context = _context(document, value, cover_cik) if isinstance(value, InlineFact) else None
        if context is None or _context_date(context, "enddate") != end:
            return None
    return Cover(cover_cik, end, values)


def quarterly_cover_matches_document(
    document: StatementHTML, *, fiscal_year: int, fiscal_quarter: int, cik: str | None = None,
) -> bool:
    """Check original cover identity using the filing's fiscal focus and reporting date."""
    return quarterly_cover_period_end_document(document, fiscal_year=fiscal_year,
                                                fiscal_quarter=fiscal_quarter, cik=cik) is not None


def quarterly_cover_period_end_document(
    document: StatementHTML, *, fiscal_year: int, fiscal_quarter: int, cik: str | None = None,
) -> date | None:
    cover = _cover(document, fiscal_year, fiscal_quarter, cik)
    return cover.end if cover else None


def quarterly_cover_matches(
    original: bytes, *, fiscal_year: int, fiscal_quarter: int, cik: str | None = None,
) -> bool:
    try:
        document = _document(original)
    except (UnicodeDecodeError, ValueError):
        return False
    return quarterly_cover_matches_document(document, fiscal_year=fiscal_year, fiscal_quarter=fiscal_quarter, cik=cik)


def _matches_issuer(document: StatementHTML, cover: Cover, issuer: str) -> bool:
    name = cover.values["cover_registrant"].text
    symbols = document.cover_facts.get("dei:tradingsymbol", [])
    return _cik(issuer) == cover.cik or _issuer_name(issuer) == _issuer_name(name) or any(
        issuer.strip().casefold() == symbol.text.casefold() for symbol in symbols
    )


def _heading(statement: Table, *, allow_quarterly_results: bool) -> tuple[EvidenceText, bool] | None:
    carried = [part for part in (statement.caption, statement.heading) if part and part.text]
    first = [cell for row in statement.rows[:4] for cell in row if cell.text]
    preceding = [block for block in statement.preceding_blocks[-6:] if block.text]
    for part in [*carried, *first, *reversed(preceding)]:
        text = re.sub(r"\bcondensed\s+(?=consolidated)|\b(?<=consolidated )condensed\s+", "", part.text,
                      flags=re.I).removesuffix(" (Unaudited)")
        if _consolidated_heading(text):
            return part, False
        if allow_quarterly_results and QUARTERLY_RESULTS.fullmatch(text):
            return part, True
    return None


def _amount_cells(row: list[GridCell], label: GridCell) -> list[GridCell]:
    return [
        cell for cell in row if cell.columns.start >= label.columns.stop
        and (cell.cell.inline_facts or _normalize(cell.cell.text, 1) is not None)
    ]


def _statements(document: StatementHTML, quarter: int) -> list[Statement]:
    found = []
    for table in document.visible_tables:
        if not table.complete or table.nested or (heading := _heading(table, allow_quarterly_results=quarter == 4)) is None:
            continue
        try:
            rows = [row.cells for row in table_grid(table)]
        except UnsupportedLayout:
            continue
        labels = [next((cell for cell in row if cell.cell.text), None) for row in rows]
        totals = [label for label in labels if label and is_explicit_revenue_total(label.cell.text)]
        revenues = [label for label in labels if label and LABELED_NOTE.sub("", label.cell.text).casefold() in REVENUE_LABELS]
        label = _unique(totals or revenues)
        if (label is None or not _amount_cells(rows[label.row - 1], label)
                or any(item.row > label.row for item in revenues)
                or not any(item and EARNINGS.search(item.cell.text) for item in labels[label.row:])):
            continue
        found.append(Statement(table, rows, heading[0], label, heading[1]))
    return found


def _date(text: str) -> date | None:
    written = list(DATE.finditer(text))
    numeric = ISO_DATE.findall(text)
    if len(written) + len(numeric) != 1:
        return None
    try:
        if numeric:
            return date.fromisoformat(numeric[0])
        match = written[0]
        return date(int(match[3]), DATE_MONTHS[match[1].casefold()], int(match[2]))
    except (KeyError, ValueError):
        return None


def _duration(text: str) -> tuple[str, int] | None:
    lengths = {
        (match[2].lower().rstrip("s"), int(match[1]) if match[1].isdigit() else COUNTS[match[1].lower()])
        for match in DURATION.finditer(text)
    }
    return next(iter(lengths)) if len(lengths) == 1 else None


def _quarter(text: str) -> int | None:
    matches = set()
    for match in QUARTER.finditer(text):
        matches.add(QUARTER_NUMBERS[match[1].lower()] if match[1] else int(match[2]))
    return next(iter(matches)) if len(matches) == 1 else None


def _covers(header: GridCell, value: GridCell) -> bool:
    return header.columns.start <= value.columns.start and value.columns.stop <= header.columns.stop


def _visible_column(statement: Statement, value: GridCell, cover: Cover, quarter: int) -> Column:
    # A heading applies only if its original span contains the value's columns.
    aligned = [cell for row in statement.rows[:statement.label.row - 1] for cell in row
               if cell.cell.text and _covers(cell, value)]
    dates: list[tuple[date, tuple[GridCell, ...]]] = []
    invalid_date_header = False
    date_prefixes: list[tuple[str, GridCell]] = []
    for index, cell in enumerate(aligned):
        text = cell.cell.text
        if end := _date(text):
            dates.append((end, (cell,)))
        elif DATE.search(text) or ISO_DATE.search(text):
            invalid_date_header = True
        elif re.fullmatch(r"\d{4}", text):
            for month_day, prefix in date_prefixes:
                if prefix.row < cell.row and _covers(prefix, cell):
                    if end := _date(f"{month_day} {text}"):
                        dates.append((end, (prefix, cell)))
                    else:
                        invalid_date_header = True
        elif statement.quarterly_results and MONTH_DAY.fullmatch(text) and index:
            year = aligned[index - 1]
            if re.fullmatch(r"\d{4}", year.cell.text) and (end := _date(f"{text} {year.cell.text}")):
                dates.append((end, (year, cell)))
        if MONTH_DAY.fullmatch(text):
            date_prefixes.append((text, cell))
        elif (prefix_match := PERIOD_MONTH_DAY.search(text)) and PERIOD_ENDED.search(text):
            date_prefixes.append((prefix_match[1], cell))
    displayed = _unique(dates)
    end = displayed[0] if displayed else None
    if displayed:
        # A period caption can occupy the leading stub on the date-header row.
        date_cell = displayed[1][-1]
        stub = next((cell for cell in statement.rows[date_cell.row - 1]
                     if cell.columns.stop <= statement.label.columns.stop
                     and PERIOD_ENDED.fullmatch(cell.cell.text.removeprefix("For the "))), None)
        if stub:
            aligned.append(stub)
    period_headers = tuple(cell for cell in aligned if (
        PERIOD_ENDED.search(cell.cell.text) or QUARTER.search(cell.cell.text) or _duration(cell.cell.text)
    ))
    caption = " ".join(cell.cell.text for cell in period_headers)
    number = _quarter(caption)
    length = _duration(caption)
    all_headers = (*period_headers, *(displayed[1] if displayed else ()))
    headers = tuple(sorted({cell.cell.position: cell for cell in all_headers}.values(),
                           key=lambda header: header.cell.position))
    standalone = length in {("month", 3), ("week", 13), ("week", 14)} or bool(
        length is None and (number is not None or re.search(r"\bquarter ended\b", caption, re.I))
    )
    ambiguous = invalid_date_header or len(dates) > 1 or (length is None and DURATION.search(caption)) or (
        number is None and QUARTER.search(caption)
    )
    if ambiguous:
        reason = "unresolved_visible_period"
    elif end is not None and end != cover.end:
        reason = "other_reporting_end"
    elif length and not standalone or re.search(r"\b(?:years?|year.to.date)\s+ended\b", caption, re.I):
        reason = "year_to_date_or_annual"
    elif number is not None and number != quarter:
        reason = "other_fiscal_quarter"
    elif standalone and (end == cover.end or (not dates and statement.quarterly_results and number == quarter)):
        reason = "requested_quarter"
    else:
        reason = "unresolved_visible_period"
    return Column(value, headers, end, number, length, reason)


def _scale_source(
    document: StatementHTML, statement: Statement, value: GridCell,
) -> tuple[int | None, EvidenceText | None]:
    table = statement.table
    declarations: list[EvidenceText] = [statement.heading]
    declarations.extend(part for part in (table.caption, table.preamble) if part)
    declarations.extend(block for block in table.preceding_blocks if block.position >= statement.heading.position)
    declarations.extend(cell.cell for row in statement.rows[:statement.label.row - 1] for cell in row
                        if _covers(cell, value) or cell.columns.start == 1)
    scales = [(scale, part) for part in declarations if (scale := _displayed_scale(part.text)) is not None]
    if not scales and statement.quarterly_results:
        # Supplementary quarterly data can inherit the notes' explicitly stated units.
        for index, block in reversed(list(enumerate(document.blocks))):
            if block.position >= statement.heading.position or not NOTES_SECTION.match(block.text):
                continue
            intro = document.blocks[index + 1:index + 5]
            scales = [(scale, part) for part in intro if (scale := _displayed_scale(part.text)) is not None]
            if scales:
                break
    if len({scale for scale, _ in scales}) != 1:
        return None, None
    return scales[-1]


def _displayed_scale(text: str) -> int | None:
    text = re.sub(r"^(\(?)stated\s+", r"\1", text, flags=re.I)
    return displayed_money_scale(text) or displayed_money_scale(_share_exception_base(text) or "")


def _currency_evidence(
    document: StatementHTML, tagged: InlineFact, statement: Statement, value: GridCell, units: EvidenceText,
) -> tuple[str, EvidenceText, GridCell | None] | None:
    measure = _unique(document.unit_measures.get(tagged.attrs.get("unitref") or "", []))
    if measure is None or (money := re.fullmatch(r"iso4217:([A-Z]{3})", measure.text, re.I)) is None:
        return None
    currency = money[1].upper()
    row = statement.rows[value.row - 1]
    index = row.index(value)
    mark = row[index - 1] if index else None
    symbols = {"$": {"USD", "CAD", "AUD", "NZD", "SGD", "HKD", "MXN", "ARS", "CLP", "COP"},
               "US$": {"USD"}, "C$": {"CAD"}, "€": {"EUR"}, "£": {"GBP"}, "¥": {"JPY", "CNY"}}
    symbol = mark.cell.text.upper() if mark else ""
    if symbol in symbols and currency not in symbols[symbol]:
        return None
    explicit = re.search(r"\b(USD|CAD|AUD|NZD|EUR|GBP|JPY|CNY|CHF|HKD|SGD|MXN)\b", units.text, re.I)
    if (explicit and explicit[1].upper() != currency) or (value.cell.text.startswith("$") and currency not in symbols["$"]):
        return None
    return currency, measure, mark if symbol in symbols else None


def _note_citation(block: EvidenceText, title: str, index: int) -> dict[str, Any]:
    return {"id": f"quarter-note-{index}", "title": title, "original_element": True, "locator": block.locator()}


def _notes(
    document: StatementHTML, statement: Statement,
) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    references = {
        first or second for text in (statement.heading.text, statement.label.cell.text)
        for first, second in NOTE_REFERENCE.findall(text)
    }
    cites: list[dict[str, Any]] = []
    gaps = []
    calendar = []
    cited_positions = set()
    found_references = set()
    is_notes = False
    basis_found = False
    note_number = None
    note_title = ""
    topic = ""
    for block in document.blocks:
        if NOTES_SECTION.match(block.text):
            is_notes = True
        elif NOTES_END.match(block.text):
            is_notes = False
        if not is_notes:
            continue
        if heading := NOTE_HEADING.fullmatch(block.text):
            note_number = heading[1] or heading[2]
            note_title = block.text
            topic = ""
            continue
        if len(block.text) < 100 and NOTE_TOPIC.search(block.text):
            topic = block.text
            continue
        basis = bool(BASIS_TEXT.search(block.text))
        revenue = bool(REVENUE_NOTE.search(block.text)) and (
            topic.casefold() == "revenue recognition" or topic.casefold() == "recognition of revenue"
            or "revenue" in note_title.casefold()
            or UNRESOLVED_BASIS.search(block.text)
        )
        fiscal = "fiscal" in topic.casefold() and bool(re.search(r"\b(?:quarter|weeks?|ends?|calendar)\b", block.text, re.I))
        referenced = note_number in references and len(block.text) >= 35
        if referenced:
            found_references.add(note_number)
        if UNRESOLVED_BASIS.search(block.text) and (revenue or referenced):
            gaps.append("An original note describes a revenue restatement or reporting-basis qualification that remains unresolved.")
        carried_policy = "significant accounting policies" in topic.casefold() and bool(
            re.search(r"\bno material changes\b.{0,120}\bsignificant accounting policies\b", block.text, re.I)
        )
        if basis or revenue or fiscal or referenced or carried_policy:
            basis_found = basis_found or basis
            if fiscal:
                calendar.append(block.text)
            if block.position not in cited_positions:
                title = topic or note_title or "Reporting basis"
                cites.append(_note_citation(block, title, len(cites) + 1))
                cited_positions.add(block.position)
    if not basis_found:
        gaps.append("The original notes did not establish the quarterly reporting basis.")
    for number in sorted(references - found_references, key=int):
        gaps.append(f"The statement refers to Note {number}, whose applicable original text could not be established.")
    return cites, list(dict.fromkeys(gaps)), calendar


def _quarter_interval(
    context: InlineContext, column: Column, cover: Cover, year: int, quarter: int, calendar: list[str],
) -> tuple[date, date] | None:
    start = _context_date(context, "startdate")
    end = _context_date(context, "enddate")
    if start is None or end != cover.end or (column.end is not None and column.end != end):
        return None
    days = (end - start).days + 1
    if column.length and column.length[0] == "week":
        return (start, end) if days == 7 * column.length[1] else None
    named = [text for text in calendar if str(year) in text and (
        f"{tuple(QUARTER_NUMBERS)[quarter - 1]} quarter" in text.casefold() or f"q{quarter}" in text.casefold()
    )]
    weeks = {int(match[1]) for text in named for match in WEEK_QUARTER.finditer(text)}
    if weeks:
        return (start, end) if len(weeks) == 1 and days == 7 * next(iter(weeks)) else None
    following = end + timedelta(days=1)
    expected_year, expected_month = divmod(following.year * 12 + following.month - 4, 12)
    if start.year == expected_year and start.month == expected_month + 1 and start.day == following.day:
        return start, end
    # A stated week-based fiscal calendar permits the inline 13- or 14-week interval.
    if days in {91, 98} and any(re.search(r"\b(?:52|53)[- ]week\b", text, re.I) for text in calendar):
        return start, end
    return None


def _cell_citation(
    statement: Statement, column: Column, locators: dict[str, Any], citation_id: str, title: str,
) -> dict[str, Any]:
    return {
        "id": citation_id, "title": title, "locator": statement.locate(column.value),
        "context_locators": {
            "statement_heading": statement.heading.locator(),
            "metric_label": statement.locate(statement.label),
            **{f"period_header_{i}": statement.locate(cell) for i, cell in enumerate(column.headers, 1)},
            **{key: locator for key, locator in locators.items() if key != "value"},
        },
    }


def _fact(
    document: StatementHTML, cover: Cover, statement: Statement, column: Column,
    *, issuer: str, source_hash: str, fiscal_year: int, fiscal_quarter: int, calendar: list[str],
) -> tuple[dict[str, Any], str | None]:
    scale, units = _scale_source(document, statement, column.value)
    value = column.value.cell
    tagged = _unique(value.inline_facts)
    context = _context(document, tagged, cover.cik) if tagged else None
    interval = _quarter_interval(context, column, cover, fiscal_year, fiscal_quarter, calendar) if context else None
    money = _currency_evidence(document, tagged, statement, column.value, units) if tagged and units else None
    amount = _normalize(value.text, scale)
    locators: dict[str, Any] = {**cover.locators(), "value": statement.locate(column.value)}
    if units:
        locators["unit_header"] = next(
            (statement.locate(cell) for row in statement.rows for cell in row if cell.cell is units),
            units.locator(),
        )
    if tagged:
        locators["inline_fact"] = tagged.locator()
    if context:
        locators["inline_context"] = EvidenceText(context.position).locator()
    if money:
        locators["currency_measure"] = money[1].locator()
        if money[2]:
            locators["currency_symbol"] = statement.locate(money[2])
    inline = tagged.attrs if tagged else {}
    fact = {
        "fact_id": "fact:" + hashlib.sha256(
            f"{source_hash}:reported_consolidated_revenue:{fiscal_year}:Q{fiscal_quarter}".encode()
        ).hexdigest(),
        "source_hash": source_hash, "issuer": issuer, "metric": "reported_consolidated_revenue",
        "metric_label": statement.label.cell.text, "status": "provisional", "scope": "consolidated",
        "basis": "as_reported_in_filing", "raw_amount": value.text, "normalized_amount": amount,
        "currency": money[0] if money else None, "scale": scale,
        "reporting_period": {"kind": "quarterly", "fiscal_year": fiscal_year, "fiscal_quarter": fiscal_quarter,
                             "start": interval[0].isoformat() if interval else None,
                             "end": interval[1].isoformat() if interval else
                             (column.end.isoformat() if column.end else None)},
        "inline_xbrl": {"fact_element_id": inline.get("id"), "concept": inline.get("name"),
                        "context_id": inline.get("contextref"), "unit_id": inline.get("unitref")} if tagged else None,
        "locators": locators,
    }
    if interval is None:
        return fact, "The original cell's Inline XBRL does not establish the displayed stand-alone quarter's dates."
    if tagged is None or (inline.get("name") or "").casefold() not in REVENUE_CONCEPTS:
        return fact, "The original cell's Inline XBRL concept does not establish consolidated revenue."
    if money is None or scale is None or inline.get("scale", "0") != str(len(str(scale)) - 1):
        return fact, "The original statement scale and Inline XBRL currency or scale did not agree."
    if (amount is None or amount.startswith("-") or inline.get("sign") is not None
            or inline.get("xsi:nil") in {"true", "1"} or inline.get("format") not in {"ixt:numdotdecimal", "ixt:num-dot-decimal"}
            or amount != _normalize(tagged.text, scale)):
        return fact, "The original visible amount and its Inline XBRL tag did not agree."
    return fact, None


def _reopenable(
    original: bytes, source_hash: str, citations: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], bool]:
    lines = original.decode("utf-8-sig").split("\n")
    retained = []
    for citation in citations:
        try:
            citation_lines(lines, source_hash, citation)
        except (SourceError, ValueError):
            continue
        retained.append(citation)
    return retained, len(retained) == len(citations)


def verify_quarterly_revenue(
    original: bytes, *, source_hash: str, issuer: str, fiscal_year: int, fiscal_quarter: int, cik: str | None = None,
) -> dict[str, Any]:
    """Return a verified quarter or an evidence gap with its surviving original citations."""
    result: dict[str, Any] = {"status": "evidence_unavailable", "fiscal_year": fiscal_year,
                              "fiscal_quarter": fiscal_quarter, "citations": [], "periods": []}
    label = f"Q{fiscal_quarter} FY{fiscal_year}"

    def gap(reason: str, message: str) -> dict[str, Any]:
        return {**result, "reason": reason, "message": f"{label} revenue evidence gap. {message}"}

    if hashlib.sha256(original).hexdigest() != source_hash:
        return gap("original_identity", "The saved original does not match its recorded SHA-256.")
    try:
        document = _document(original)
    except (UnicodeDecodeError, ValueError):
        return gap("original_layout", "The original filing could not be read.")
    cover = _cover(document, fiscal_year, fiscal_quarter, cik)
    if cover is None or not _matches_issuer(document, cover, issuer):
        return gap("fiscal_cover", "The original cover did not establish the requested issuer, fiscal year, and fiscal quarter.")
    result.update(issuer=cover.values["cover_registrant"].text, cik=cover.cik)
    candidates = []
    excluded_citations: list[dict[str, Any]] = []
    for statement in _statements(document, fiscal_quarter):
        for value in _amount_cells(statement.rows[statement.label.row - 1], statement.label):
            column = _visible_column(statement, value, cover, fiscal_quarter)
            period = column.record(statement.table)
            tagged = _unique(value.cell.inline_facts)
            context = _context(document, tagged, cover.cik) if tagged else None
            start = _context_date(context, "startdate") if context else None
            end = _context_date(context, "enddate") if context else None
            period.update(inline_start=start.isoformat() if start else None, inline_end=end.isoformat() if end else None)
            result["periods"].append(period)
            if column.reason == "requested_quarter":
                candidates.append((statement, column))
            elif column.end == cover.end or (column.end is None and end == cover.end):
                locators = cover.locators()
                if context:
                    locators["inline_context"] = EvidenceText(context.position).locator()
                excluded_citations.append(_cell_citation(
                    statement, column, locators, f"excluded-period-{len(excluded_citations) + 1}",
                    "Displayed revenue for an unresolved or different reporting interval",
                ))
    if len(candidates) != 1:
        for index, (statement, column) in enumerate(candidates, 1):
            excluded_citations.append(_cell_citation(
                statement, column, cover.locators(), f"quarter-candidate-{index}", "Candidate quarter revenue cell",
            ))
        if not excluded_citations:
            excluded_citations.append({
                "id": "filing-cover", "title": "Original filing reporting date", "original_element": True,
                "element_kind": "cover_period_end", "locator": cover.values["cover_period_end"].locator(),
            })
        result["citations"], _ = _reopenable(original, source_hash, excluded_citations)
        if candidates:
            return gap("ambiguous_quarter", "More than one original revenue cell claims this stand-alone quarter.")
        if fiscal_quarter == 4:
            return gap("direct_quarter_unavailable", "A directly reported fourth-quarter revenue amount could not be established from the original annual filing.")
        return gap("direct_quarter_unavailable", "A distinct stand-alone quarter revenue cell could not be established in the original statement.")
    statement, column = candidates[0]
    note_citations, note_gaps, calendar = _notes(document, statement)
    fact, fact_gap = _fact(document, cover, statement, column, issuer=result["issuer"], source_hash=source_hash,
                           fiscal_year=fiscal_year, fiscal_quarter=fiscal_quarter, calendar=calendar)
    cites = [_cell_citation(statement, column, fact["locators"], "revenue", f"{label} consolidated revenue cell"),
             *note_citations]
    result["fact"] = fact
    result["citations"], complete = _reopenable(original, source_hash, cites)
    fact["applicable_notes"] = [citation for citation in result["citations"] if citation["id"] != "revenue"]
    gaps = [item for item in [fact_gap, *note_gaps] if item]
    if not complete:
        gaps.append("Some original evidence could not be reopened at its recorded locator.")
    if gaps:
        return gap("quarter_verification", " ".join(gaps))
    fact["status"] = "verified"
    return {**result, "status": "answered"}
