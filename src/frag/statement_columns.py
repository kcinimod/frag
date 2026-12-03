"""Bind visible annual statement headers to the original cells of a nominated row."""

from dataclasses import dataclass
from datetime import date, timedelta
import re

from frag.dated_revenue import (
    DISPLAYED_WEEKS, EXPLICIT_FISCAL_YEAR, FISCAL_YEAR, MONTH_DAY, SHARED_YEAR_HEADER,
    _cover, _displayed_date, _original_cover_end, _statement_fiscal_focus, _statement_inline_dates,
)
from frag.income_html import (
    ADDITIONAL_PERIOD_LABEL, EvidenceText, GridCell, InlineFact, StatementHTML, Table, UnsupportedLayout,
)
from frag.revenue import _normalize

ANNUAL_CAPTION = re.compile(r"(?:for (?:the )?)?(?:fiscal )?years? (?:ended|ending)", re.I)
SUBANNUAL_CAPTION = re.compile(r"\b(?:months?|quarters?|weeks?) (?:ended|ending)\b", re.I)
FULL_DATE = re.compile(rf"(?:{ANNUAL_CAPTION.pattern} )?([A-Za-z]+ [0-9]{{1,2}}),? ([0-9]{{4}})", re.I)
YEAR_LABEL = re.compile(rf"({FISCAL_YEAR.pattern})(?:\s*\(\d+\))?")
LISTED_FISCAL_YEARS = re.compile(
    rf"Fiscal Years {FISCAL_YEAR.pattern}(?:, {FISCAL_YEAR.pattern})*,? and {FISCAL_YEAR.pattern}", re.I,
)


@dataclass(frozen=True)
class AnnualColumn:
    start: date
    end: date
    header: GridCell
    value: GridCell
    annual: GridCell | EvidenceText | None
    header_prefix: GridCell | None
    fiscal_label: GridCell | None
    week_count: GridCell | None
    fiscal_year_focus: InlineFact | None


def _column_values(row: list[GridCell]) -> list[GridCell]:
    return [cell for cell in row if _normalize(cell.cell.text, 1) is not None]


def _contains(header: GridCell, value: GridCell) -> bool:
    return header.columns.start <= value.columns.start and value.columns.stop <= header.columns.stop


def _fiscal_label(cell: GridCell) -> int | None:
    match = EXPLICIT_FISCAL_YEAR.fullmatch(cell.cell.text) or YEAR_LABEL.fullmatch(cell.cell.text)
    return int(match[1]) if match else None


def annual_statement_columns(
    document: StatementHTML, table: Table, header_rows: list[list[GridCell]], row: list[GridCell],
) -> dict[int, AnnualColumn]:
    cik = _cover(document, "entitycentralindexkey")
    cover_end = _original_cover_end(document)
    if cover_end is None or not re.fullmatch(r"\d{10}", cik):
        raise UnsupportedLayout("The filing cover does not establish the issuer and fiscal year-end.")
    focus = _statement_fiscal_focus(document, cik, cover_end)

    # Rows containing amounts above the nomination are statement data, including any year-like amounts.
    cells = [
        cell for header_row in header_rows
        if not any(value.cell.inline_facts for value in _column_values(header_row))
        for cell in header_row if cell.cell.text
    ]
    captions = [cell for cell in cells if ANNUAL_CAPTION.fullmatch(cell.cell.text)
                or SHARED_YEAR_HEADER.fullmatch(cell.cell.text)]
    attached = [block for block in (table.caption, table.preamble) if block is not None]
    outside = {block.position: block for block in [*table.nearby, *attached]}
    listed_years = [block for block in outside.values() if LISTED_FISCAL_YEARS.fullmatch(block.text)]
    if len(captions) + len(listed_years) > 1 or any(
        SUBANNUAL_CAPTION.search(entry.text) for entry in [*(cell.cell for cell in cells), *attached]
    ):
        raise UnsupportedLayout("The visible annual caption is ambiguous.")
    caption = captions[0] if captions else None
    listed_caption = listed_years[0] if listed_years else None
    shared = SHARED_YEAR_HEADER.fullmatch(caption.cell.text) if caption else None

    dates = [cell for cell in cells if FULL_DATE.fullmatch(cell.cell.text)]
    labels = [cell for cell in cells if _fiscal_label(cell) is not None]
    prefixes = [cell for cell in cells if MONTH_DAY.fullmatch(cell.cell.text)]
    fiscal_prefixes = [cell for cell in cells if cell.cell.text.casefold() == "fiscal"]
    weeks = [cell for cell in cells if DISPLAYED_WEEKS.fullmatch(cell.cell.text)]
    recognized = [*captions, *dates, *labels, *prefixes, *fiscal_prefixes, *weeks]
    if (any(cell not in recognized and ADDITIONAL_PERIOD_LABEL.search(cell.cell.text) for cell in cells)
            or any(block not in listed_years and ADDITIONAL_PERIOD_LABEL.search(block.text) for block in attached)):
        raise UnsupportedLayout("Additional period labels conflict with the visible annual headers.")
    headers = dates or labels
    values = _column_values(row)
    if len(headers) < 2 or len({cell.row for cell in headers}) != 1 or len(headers) != len(values):
        raise UnsupportedLayout("The visible annual headers do not establish one column per value.")
    if caption and (caption.row > headers[0].row or (
        caption.columns.stop > headers[0].columns.start
        and not all(_contains(caption, header) for header in headers)
    )):
        raise UnsupportedLayout("The annual caption does not align with the displayed columns.")
    if sum(bool(form) for form in (dates, prefixes, fiscal_prefixes, shared)) > 1:
        raise UnsupportedLayout("The visible annual headers have conflicting date or fiscal labels.")
    secondary = labels if dates else prefixes or fiscal_prefixes
    if secondary and (len(secondary) != len(headers) or len({cell.row for cell in secondary}) != 1
                      or secondary[0].row == headers[0].row):
        raise UnsupportedLayout("The annual header parts do not establish a unique column.")
    if weeks and (len(weeks) != len(headers) or len({cell.row for cell in weeks}) != 1
                  or not all(week.columns == header.columns for week, header in zip(weeks, headers, strict=True))):
        raise UnsupportedLayout("The displayed week counts do not establish a unique fiscal column.")
    if (prefixes or fiscal_prefixes) and secondary[0].row >= headers[0].row:
        raise UnsupportedLayout("The annual header prefix must precede its year.")
    if listed_caption:
        years = [int(year) for year in FISCAL_YEAR.findall(listed_caption.text)]
        if years != [_fiscal_label(label) for label in labels] or prefixes:
            raise UnsupportedLayout("The fiscal years listed above the statement conflict with its columns.")

    columns = []
    for index, (header, value) in enumerate(zip(headers, values, strict=True)):
        part = secondary[index] if secondary else None
        if not _contains(header, value) or (part and part.columns != header.columns):
            raise UnsupportedLayout("A visible annual header and its original value cross columns.")
        start, end = _statement_inline_dates(document, value, cik)
        week = weeks[index] if weeks else None
        if week is not None:
            match = DISPLAYED_WEEKS.fullmatch(week.cell.text)
            assert match is not None
            if (end - start).days + 1 != int(match[1]) * 7:
                raise UnsupportedLayout("The displayed week count disagrees with the original cell's tagged duration.")
        displayed_end = None
        visible_year = _fiscal_label(header)
        if dates:
            match = FULL_DATE.fullmatch(header.cell.text)
            assert match is not None
            displayed_end = _displayed_date(f"{match[1]}, {match[2]}")
            visible_year = _fiscal_label(part) if part else None
        elif prefixes or shared:
            if not FISCAL_YEAR.fullmatch(header.cell.text):
                raise UnsupportedLayout("A visible date requires a calendar year.")
            month_day = prefixes[index].cell.text.rstrip(",") if prefixes else ""
            if shared:
                month_day = shared[2]
            displayed_end = _displayed_date(f"{month_day}, {visible_year}")
            visible_year = None
        if displayed_end is not None and displayed_end != end:
            raise UnsupportedLayout("The visible year-end disagrees with the original cell's tagged duration.")
        columns.append((AnnualColumn(
            start, end, header, value, caption or listed_caption,
            None if dates else part, part if dates else None, week, focus,
        ), visible_year))

    # Anchor fiscal labels to the original cover and walk consecutive annual intervals.
    # The calendar year of a comparative end can change relative to its fiscal label.
    ordered = sorted(columns, key=lambda entry: entry[0].end, reverse=True)
    if ordered[0][0].end != cover_end or columns not in (ordered, ordered[::-1]):
        raise UnsupportedLayout("The annual statement columns do not follow the filing's fiscal order.")
    if any(current.start - prior.end != timedelta(days=1)
           for (current, _), (prior, _) in zip(ordered, ordered[1:])):
        raise UnsupportedLayout("The original cell durations are not consecutive fiscal years.")
    if not focus:
        raise UnsupportedLayout("The filing does not establish a fiscal year focus for the annual columns.")
    current_year = int(focus.text)
    periods = {}
    for index, (column, visible_year) in enumerate(ordered):
        year = current_year - index
        if visible_year is not None and visible_year != year:
            raise UnsupportedLayout("The visible fiscal label disagrees with the filing's fiscal year focus.")
        periods[year] = column
    return periods
