"""Verify revenue in consolidated statements with separately dated columns."""

import hashlib
import json
import re
from copy import deepcopy
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from importlib.resources import files
from typing import Any
from urllib.parse import urlsplit

from frag.income_html import (
    ADDITIONAL_PERIOD_LABEL, COVER_PERIOD_END, CoverDateFact, EvidenceText, GridCell, InlineFact,
    StatementHTML, Table, UnsupportedLayout,
    is_statement_heading, original_span, statement_periods, table_grid,
)
from frag.revenue import MONTHS, REVENUE_CONCEPT, SCALES, _normalize, _value_cell, revenue_fact_id
from frag.revenue_notes import (
    FiscalCalendarDisclosure, StatementPolicies, accounting_policy_notes, acquisition_revenue_notes, comparison_disclosures,
    cross_section_policy_notes, dated_policy_notes, fiscal_year_policy_notes, january_31_retail_disclosures,
    january_calendar_policy_notes,
    lettered_revenue_policies,
    nearest_january_saturday_disclosure, nearest_weekday_calendar,
    numbered_policy_notes, numbered_retail_disclosures,
    referenced_revenue_policy, reporting_period_policy, statement_policy_notes,
    unnumbered_revenue_policy,
)

PARSER_VERSION = "dated-annual-revenue-v1"
SHARED_YEAR_PARSER_VERSION = "shared-year-revenue-v1"
TITLED_TABLE_PARSER_VERSION = "titled-table-revenue-v1"
DATED_COLUMNS_PARSER_VERSION = "dated-columns-revenue-v1"
ORIGINAL_EVIDENCE_PARSERS = {SHARED_YEAR_PARSER_VERSION, TITLED_TABLE_PARSER_VERSION, DATED_COLUMNS_PARSER_VERSION}
FILING_SCOPED_PARSERS = ORIGINAL_EVIDENCE_PARSERS | {PARSER_VERSION}
SHARED_YEAR_EVIDENCE_VERSION = "original-revenue-evidence-v1"
ADJACENT_STATEMENT_PERIODS = "adjacent_statement_periods"
REFERENCE = json.loads(files("frag").joinpath("apple-revenue-reference.json").read_text(encoding="utf-8"))
EVIDENCE_VERSION: str = REFERENCE["evidence_version"]
EXTRACTION_CACHE_REVISION = "statement-periods-v14"
OPERATIONS_HEADING = re.compile(r"consolidated statements? of operations", re.I)
DATE_HEADER = re.compile(r"([A-Za-z]+) ([0-9]{1,2}), ([0-9]{4})")
MONTH_DAY = re.compile(r"[A-Za-z]+ [0-9]{1,2},?")
FISCAL_YEAR = re.compile(r"(?:19|20)[0-9]{2}")
MONEY_DECLARATION = (
    r"(?:dollars |amounts )?in (thousands|millions|billions)(?:,? except per[- ]share (?:data|amounts))?"
)
SHARED_YEAR_HEADER = re.compile(
    rf"(?:{MONEY_DECLARATION}; )?(?:for the )?(?:fiscal )?years? ended ([A-Za-z]+ [0-9]{{1,2}}),?"
    r"(?: \(in (thousands|millions|billions); per-share amounts in dollars\))?", re.I,
)
MONEY_PREAMBLE = re.compile(r"^\(?(?:dollars |amounts )?in (thousands|millions|billions)\b", re.I)
SHARED_MONEY_PREAMBLE = re.compile(rf"\({MONEY_DECLARATION}\)", re.I)
SHARE_AND_PER_SHARE_UNITS = re.compile(
    r"\(in (thousands|millions|billions), except share and per[- ]share (?:data|amounts)\)", re.I,
)
DATED_MONEY_HEADER = re.compile(r"years ended (\(.+\))", re.I)
FISCAL_YEAR_UNITS = re.compile(r"\((thousands|millions|billions), except per[- ]share (?:data|amounts)\)", re.I)
DATE_MONTHS = MONTHS | {name[:3]: month for name, month in MONTHS.items()}
DATED_ANNUAL_HEADERS = {"year ended", "years ended"}
SHARED_REVENUE_LABELS = {"total net sales", "total revenue", "total revenues", "revenues", "revenue", "net operating revenues"}
TOTAL_REVENUE_NOTE = re.compile(r"total revenues? \(note (\d+)\)", re.I)
COMBINED_YEAR_HEADER = re.compile(rf"(?:for the )?years? ended ({DATE_HEADER.pattern})", re.I)
EXTERNAL_YEAR_ENDS = re.compile(
    rf"(?:for the )?(?:fiscal )?years ended {DATE_HEADER.pattern}"
    rf"(?:, {DATE_HEADER.pattern})*,? and {DATE_HEADER.pattern}", re.I,
)
DISPLAYED_WEEKS = re.compile(r"\((52|53) weeks\)", re.I)
COMPANY_CAPTION = re.compile(
    r".+\b(?:inc\.?|incorporated|corp\.?|corporation|company|co\.?|l\.?l\.?c\.?|"
    r"ltd\.?|limited|plc|l\.?l\.?p\.?|l\.?p\.?)"
    r"(?: and (?:its )?subsidiaries)?", re.I,
)
AUDITED_ISSUER = re.compile(
    r"^We have audited the accompanying consolidated balance sheets of (.+?) "
    r"and (?:its )?subsidiaries\b", re.I,
)
AUDIT_REPORT_HEADING = "report of independent registered public accounting firm"
FINANCIAL_STATEMENT_OPINION = re.compile(
    r"opinions? on the financial statements(?: and internal control over financial reporting)?", re.I,
)
CONTRACT_REVENUE_CONCEPTS = {
    REVENUE_CONCEPT.casefold(), "us-gaap:revenuefromcontractwithcustomerincludingassessedtax",
}
STATEMENT_DATE_CAPTION = re.compile(r"(?:for the )?(?:fiscal )?years? (?:ended|ending)", re.I)
EXPLICIT_FISCAL_YEAR = re.compile(r"(?:fiscal(?: year)?|fy)\s*((?:19|20)\d{2})", re.I)
MONTH_DAY_CAPTION = re.compile(r"(?:for (?:the )?)?(?:fiscal )?years? ended ([A-Za-z]+ \d{1,2}),?$", re.I)
SUBANNUAL_CAPTION = re.compile(r"\b(?:months?|quarters?|weeks?) ended\b", re.I)
DISPLAYED_MONEY = re.compile(
    r"(?:(?:\$|dollars?)(?: and shares?(?: data)?(?: amounts)?)? |amounts )?in (thousands|millions|billions)"
    r"|(thousands|millions|billions)(?: of dollars)?|\$([0]+)", re.I,
)
PER_SHARE_SUFFIX = re.compile(
    r"\s*,?\s+except per[- ]share(?: and percentage)? (?:data|amounts)(?:,)?$", re.I,
)
SHARE_SCALE = r"(?:thousands|millions|billions)"
SHARE_COUNT = rf"(?:number of )?shares?(?: (?:counts?|amounts))?(?: (?:which are reflected )?in {SHARE_SCALE})?"
PER_SHARE = r"per[- ]share (?:data|amounts)"
SHARE_EXCEPTIONS = re.compile(
    rf",? except (?:for )?(?:{SHARE_COUNT}(?:,? and {PER_SHARE})?|{PER_SHARE})$",
    re.I,
)
SHARES_ONLY = re.compile(rf"{SHARE_COUNT} in {SHARE_SCALE}|{PER_SHARE} in (?:dollars|{SHARE_SCALE})", re.I)
NAMED_CURRENCY = r"(?:[a-z.]+ ){0,3}(?:dollars|euros|pounds(?: sterling)?|yen|yuan|francs|rupees|pesos|won|rand)"
DECLARED_CURRENCY = rf"(?:{NAMED_CURRENCY}|[a-z]{{1,3}}?\$|[€£¥]|[A-Z]{{3}})"
MONETARY_BASE = re.compile(
    rf"{DECLARED_CURRENCY} in {SHARE_SCALE}|(?:in )?{SHARE_SCALE} of {DECLARED_CURRENCY}", re.I,
)
USD_WORDS = re.compile(
    r"(?:(?:U\.?S\.?|United States) )?dollars|USD|US\$|\$", re.I,
)
CAPTION_SECTION = re.compile(
    r"^(?:notes? (?:to\b|\d+\b)|(?:operating |reportable )?segments?\b|consolidated statements?\b)", re.I,
)


def displayed_money_scale(text: str) -> int | None:
    declaration = PER_SHARE_SUFFIX.sub("", text.strip().removeprefix("(").removesuffix(")"))
    declaration = re.sub(r"; per-share amounts in dollars$", "", declaration, flags=re.I)
    match = DISPLAYED_MONEY.fullmatch(declaration.strip())
    if match is None:
        return None
    if match[3]:
        return {"000": 1000, "000000": 1000000}.get(match[3])
    return SCALES[(match[1] or match[2]).casefold()]


def _share_exception_base(text: str) -> str | None:
    declaration = text.removeprefix("(").removesuffix(")").strip()
    exception = SHARE_EXCEPTIONS.search(declaration)
    if exception is None:
        return None
    base = declaration[:exception.start()]
    return base if displayed_money_scale(base) is not None or MONETARY_BASE.fullmatch(base) else None


def _share_exception_caption(text: str) -> bool:
    return bool(
        _share_exception_base(text) is not None
        or SHARES_ONLY.fullmatch(text.removeprefix("(").removesuffix(")"))
    )


def is_monetary_caption(text: str) -> bool:
    return (_share_exception_caption(text) or displayed_money_scale(text) is not None
            or MONETARY_BASE.fullmatch(text.strip("()")) is not None)


def embedded_statement_money_caption(text: str) -> str | None:
    title, opening, caption = text.partition("(")
    if opening and caption.endswith(")") and is_statement_heading(title, allow_short_income_heading=False):
        declaration = opening + caption
        if is_monetary_caption(declaration):
            return declaration
    return None


def _amount_row(row: list[GridCell]) -> bool:
    return any(cell.cell.inline_facts or (
        not FISCAL_YEAR.fullmatch(cell.cell.text) and _normalize(cell.cell.text, 1) is not None
    ) for cell in row)


def _caption_covers_value(cell: GridCell, label: GridCell, value: GridCell) -> bool:
    scope = (cell.cell.attrs.get("scope") or "").casefold()
    stub = cell.columns.start == label.columns.start and cell.columns.stop <= label.columns.stop
    covers_value = value.columns.start >= cell.columns.start and value.columns.stop <= cell.columns.stop
    return (stub and not scope) or (covers_value and scope not in {"row", "rowgroup"})


def _needs_scoped_money(
    table: Table, headers: list[list[GridCell]], label: GridCell, revenue_row: list[GridCell],
) -> bool:
    external = {entry.position: entry.text for entry in (table.caption, table.preamble, *table.nearby)
                if entry is not None and is_monetary_caption(entry.text)}
    in_table = [cell for row in headers for cell in row if is_monetary_caption(cell.cell.text)]
    captions = [*external.values(), *(cell.cell.text for cell in in_table)]
    exception = next((text for text in captions if _share_exception_caption(text)), None)
    if exception is None:
        return False
    if (len(captions) > 1 or table.caption is not None
            or (displayed_money_scale(exception) is None and not SHARE_AND_PER_SHARE_UNITS.fullmatch(exception))):
        return True
    if not in_table:
        return False
    # Established statement-wide declarations can keep their original period and note verification path.
    cell = in_table[0]
    return (any(_amount_row(row) for row in headers[:cell.row])
            or not all(_caption_covers_value(cell, label, value) for value in revenue_row
                       if value is not label and _normalize(value.cell.text, 1) is not None))


@dataclass(frozen=True)
class DatedStatement:
    table: Table
    rows: list[list[GridCell]]
    label: GridCell
    annual: GridCell
    scale: int
    unit_header: dict[str, int]
    shared_year: bool = False
    date_prefixes: dict[date, GridCell] = field(default_factory=dict)
    original_dated_columns: bool = False
    fiscal_labels: dict[date, int] = field(default_factory=dict)
    disclosed_year_end_weekday: int | None = None
    calendar_starts: dict[date, date] = field(default_factory=dict)
    external_annual_header: EvidenceText | None = None
    displayed_week_cells: dict[date, GridCell] = field(default_factory=dict)
    accepts_aggregate_revenues_tag: bool = False
    fiscal_year_focus: EvidenceText | None = None
    expanded_columns: bool = False
    currency_declaration: dict[str, int] | None = None
    requires_separate_currency_marker: bool = False

    @property
    def uses_original_evidence(self) -> bool:
        return (self.shared_year or self.table.separate_title or self.original_dated_columns
                or bool(self.fiscal_labels or self.calendar_starts))

    @property
    def issuer_heading(self) -> EvidenceText | None:
        issuer = self.table.issuer
        if issuer is not None and issuer.text.casefold() == "table of contents":
            return None
        if self.disclosed_year_end_weekday is not None and issuer is not None and DATE_HEADER.fullmatch(issuer.text):
            return None
        return issuer


def is_dated_statement(table: Table) -> bool:
    return bool(table.heading and OPERATIONS_HEADING.fullmatch(table.heading.text))


def _cover(document: StatementHTML, concept: str) -> str:
    values = document.cover_facts.get(f"dei:{concept}", [])
    if concept == "documenttype" and values and all(value.text == values[0].text for value in values):
        return values[0].text
    return values[0].text if len(values) == 1 else ""


def applies_to(document: StatementHTML) -> bool:
    return (_cover(document, "entitycentralindexkey") == REFERENCE["identity"]["cik"]
            or any(is_dated_statement(table) for table in document.tables))


def original_evidence_tables(document: StatementHTML) -> list[Table]:
    reviewed_dated_filing = _cover(document, "entitycentralindexkey") == REFERENCE["identity"]["cik"]
    return [
        table for table in document.tables
        if table.heading and (table.embedded_heading
                              or is_statement_heading(table.heading.text, allow_short_income_heading=False)
                              or (table.preamble is not None and re.fullmatch(
                                  r"consolidated income statements?", table.heading.text, re.I,
                              )))
        and (table.separate_title or any(
                 SHARED_YEAR_HEADER.fullmatch(cell.text) or COMBINED_YEAR_HEADER.fullmatch(cell.text)
                 or (table.preamble is not None and FISCAL_YEAR.fullmatch(cell.text))
                 for row in table.rows for cell in row
             )
             or (not reviewed_dated_filing and any(
                 cell.text.casefold() in DATED_ANNUAL_HEADERS | {"fiscal"} or FISCAL_YEAR_UNITS.fullmatch(cell.text)
                 for row in table.rows for cell in row
             )))
    ]


def _displayed_date(text: str) -> date:
    match = DATE_HEADER.fullmatch(text)
    if match is None:
        raise UnsupportedLayout("Expected a full fiscal year-end date in the statement.")
    try:
        return date(int(match[3]), DATE_MONTHS[match[1].casefold()], int(match[2]))
    except (KeyError, ValueError) as exc:
        raise UnsupportedLayout("Invalid fiscal year-end date in the statement.") from exc


def _original_cover_end(document: StatementHTML) -> date | None:
    facts = document.cover_facts.get(COVER_PERIOD_END, [])
    dates: set[date] = set()
    for fact in facts:
        try:
            if isinstance(fact, CoverDateFact) and "continuedat" in fact.attrs:
                if len(facts) != 1:
                    return None
                return _continued_cover_end(document, fact)
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", fact.text):
                dates.add(date.fromisoformat(fact.text))
            elif numeric := re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", fact.text):
                dates.add(date(int(numeric[3]), int(numeric[1]), int(numeric[2])))
            else:
                dates.add(_displayed_date(fact.text))
        except ValueError:
            return None
    return next(iter(dates)) if len(dates) == 1 else None


def _continued_cover_end(document: StatementHTML, fact: CoverDateFact) -> date | None:
    continuations = document.cover_date_continuations(fact)
    if not continuations:
        return None
    parts = [part for element in (fact, *continuations) for part in element.parts]
    end = _displayed_date(EvidenceText(fact.position, parts).text)
    cik = _cover(document, "entitycentralindexkey")
    form = _cover(document, "documenttype").upper()
    focus_year, focus_period = (
        document.cover_facts.get(f"dei:{name}", []) for name in ("documentfiscalyearfocus", "documentfiscalperiodfocus")
    )
    periods = {"10-K": {"FY"}, "10-Q": {"Q1", "Q2", "Q3"}}
    if (not re.fullmatch(r"[0-9]{1,10}", cik) or not int(cik)
            or len(focus_year) != 1 or not FISCAL_YEAR.fullmatch(focus_year[0].text)
            or (form == "10-K" and end.year - int(focus_year[0].text) not in {0, 1})
            or len(focus_period) != 1 or focus_period[0].text.upper() not in periods.get(form, set())):
        return None
    for value in (fact, focus_year[0], focus_period[0]):
        if not isinstance(value, InlineFact):
            return None
        contexts = document.contexts.get(value.attrs.get("contextref") or "", [])
        if len(contexts) != 1:
            return None
        context = contexts[0]
        fields = {name: field.text for name, field in context.fields.items()}
        identifier = fields.get("xbrli:identifier", "")
        start = fields.get("xbrli:startdate", "")
        if (context.dimensioned or context.identifier_scheme not in {"http://www.sec.gov/CIK", "https://www.sec.gov/CIK"}
                or not re.fullmatch(r"[0-9]{1,10}", identifier) or int(identifier) != int(cik)
                or fields.get("xbrli:enddate") != end.isoformat()
                or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", start) or date.fromisoformat(start) >= end):
            return None
    return end


def _source_requirements(source: dict[str, Any], cik: str, company: str, end: date) -> list[str]:
    identity = REFERENCE["identity"]
    unresolved = []
    if source["provenance"]["kind"] == "synthetic":
        unresolved.append("original_filing")
    if (source["source_hash"] != identity["source_hash"] or cik != identity["cik"]
            or company != identity["company"] or end.isoformat() != identity["report_end"]):
        unresolved.append("source_identity_verification")
    supplied_company = source["company"]
    if supplied_company is not None and supplied_company.rstrip(".").casefold() != company.rstrip(".").casefold():
        unresolved.append("supplied_company_conflict")
    for field in ("form", "accession", "filing_date"):
        if source[field] not in (None, identity[field]):
            unresolved.append(f"supplied_{field}_conflict")
    if source["source_url"] not in (None, identity["source_url"], identity["reviewed_copy_url"]):
        unresolved.append("supplied_source_url_conflict")
    return unresolved


def _matches_disclosure(lines: list[str], disclosure: dict[str, Any]) -> bool:
    span = disclosure["locator"]
    try:
        excerpt = original_span(lines, span["start"], span["end_exclusive"])
    except ValueError:
        return False
    return bool(excerpt and hashlib.sha256(excerpt.encode("utf-8")).hexdigest() == disclosure["sha256"])


def _notes(lines: list[str], unresolved: list[str]) -> list[dict[str, Any]]:
    notes = []
    for note in REFERENCE["notes"]:
        if _matches_disclosure(lines, note):
            notes.append(deepcopy(note))
        else:
            unresolved.append(f'note_{note["number"]}_boundary_or_content')
    return notes


def legacy_comparison() -> dict[str, Any]:
    return {
        "status": "unresolved", "reference_status": "unresolved", "basis": None,
        "evidence": [], "scope_caveats": [], "unresolved_requirements": ["comparison_compatibility"],
    }


def _period_columns(rows: list[list[GridCell]]) -> tuple[GridCell, dict[date, GridCell]]:
    annual = _one(
        [entry for row in rows for entry in row if entry.cell.text.casefold() == "years ended"],
        "Expected one Years ended header above the revenue row.",
    )
    candidates = []
    for row in rows[annual.row:]:
        region = [entry for entry in row if entry.cell.text and entry.columns.start in annual.columns]
        if region and all(DATE_HEADER.fullmatch(entry.cell.text) for entry in region):
            candidates.append(region)
    headers = _one(candidates, "Expected one row of full dates below Years ended.")
    periods = {_displayed_date(entry.cell.text): entry for entry in headers}
    if len({end.year for end in periods}) != len(headers) or any(
        not set(entry.columns) <= set(annual.columns) for entry in headers
    ):
        raise UnsupportedLayout("The fiscal year columns are duplicated or cross the annual header.")
    return annual, periods


def _one[T](items: list[T], message: str) -> T:
    if len(items) != 1:
        raise UnsupportedLayout(message)
    return items[0]


def _inline_period(
    document: StatementHTML, inline: dict[str, str | None], cik: str,
    end: date, prior_end: date | None, *, statement: DatedStatement, weeks: int | None,
) -> tuple[date, dict[str, int]]:
    context = _one(
        document.contexts.get(inline.get("contextref") or "", []),
        "The inline XBRL period context does not resolve uniquely.",
    )
    fields = {key: field.text for key, field in context.fields.items()}
    if context.dimensioned:
        raise UnsupportedLayout("The inline XBRL context has dimensions that conflict with consolidated scope.")
    if fields.get("xbrli:identifier") != cik:
        raise UnsupportedLayout("The inline XBRL entity conflicts with the filing cover.")
    if statement.uses_original_evidence and context.identifier_scheme not in {
        "http://www.sec.gov/CIK", "https://www.sec.gov/CIK",
    }:
        raise UnsupportedLayout("The inline XBRL entity does not use an SEC CIK.")
    if fields.get("xbrli:enddate") != end.isoformat():
        raise UnsupportedLayout("The inline XBRL period conflicts with the displayed fiscal year-end.")
    raw_start = fields.get("xbrli:startdate", "")
    try:
        start = date.fromisoformat(raw_start)
    except ValueError as exc:
        raise UnsupportedLayout("Inline XBRL does not specify a valid annual start date.") from exc
    days = (end - start).days + 1
    if (days not in {364, 365, 366, 371}
            or (prior_end is not None and start != prior_end + timedelta(days=1))
            or (statement.shared_year and days not in {365, 366})
            or (weeks is not None and days != 7 * weeks)):
        raise UnsupportedLayout("Inline XBRL duration conflicts with the annual statement or fiscal calendar.")
    return start, EvidenceText(context.position).locator()


def _visible_fact(
    statement: DatedStatement, header: GridCell, end: date, base: dict[str, Any],
    *, preserve_physical_cells: bool = False, claimed_currency: str | None = None,
) -> tuple[dict[str, Any], GridCell]:
    table, rows, label, scale = statement.table, statement.rows, statement.label, statement.scale
    revenue_row = rows[label.row - 1]
    if statement.requires_separate_currency_marker:
        value = _value_cell([entry for entry in revenue_row if _normalize(entry.cell.text, 1) is not None],
                            label, header)
    else:
        value = _value_cell(revenue_row, label, header)
    if value is None:
        raise UnsupportedLayout("The revenue cell is missing from the displayed fiscal year column.")
    raw = value.cell.text
    amount = _normalize(raw, scale)
    if amount is None or amount.startswith("-"):
        raise UnsupportedLayout("Inline XBRL amount or sign conflicts with the displayed revenue amount.")
    explicit_label = (not preserve_physical_cells
                      and EXPLICIT_FISCAL_YEAR.fullmatch(statement.annual.cell.text) is not None)
    physical = preserve_physical_cells or explicit_label
    currency_locator = statement.currency_declaration
    if claimed_currency is None:
        markers = [
            entry for row in rows[header.row:label.row] for entry in row
            if entry.cell.text in {"$", "US$", "USD"} and set(entry.columns) <= set(header.columns)
        ]
        if statement.requires_separate_currency_marker:
            markers = [entry for entry in revenue_row if entry is not value
                       and entry.cell.text and set(entry.columns) <= set(header.columns)]
            if len(markers) != 1 or markers[0].cell.text not in {"$", "US$", "USD"}:
                raise UnsupportedLayout("The visible revenue column lacks an unambiguous dollar currency marker.")
        if not markers and statement.expanded_columns:
            markers = [entry for entry in revenue_row
                       if entry.cell.text.startswith("$") and _normalize(entry.cell.text, 1) is not None
                       and set(entry.columns) <= set(header.columns)]
        if markers:
            currency_locator = markers[0].locator(table, original_position=physical)
    if currency_locator is None:
        raise UnsupportedLayout("The visible statement currency could not be established.")
    assert table.heading is not None
    locators = {
        "table": table.locator(), "statement_heading": table.heading.locator(),
        "metric_label": label.locator(table, original_position=physical),
        "annual_header": (statement.external_annual_header.locator() if statement.external_annual_header
                          else (header if explicit_label else statement.annual).locator(
                              table, original_position=physical,
                          )),
        "year_header": header.locator(table, original_position=physical),
        "value": value.locator(table, original_position=physical),
        "unit_header": statement.unit_header, "currency_symbol": currency_locator,
    }
    if (statement.uses_original_evidence and not statement.expanded_columns
            and not table.separate_title and (issuer := statement.issuer_heading)):
        locators["statement_issuer"] = issuer.locator()
    if end in statement.date_prefixes:
        locators["date_prefix"] = statement.date_prefixes[end].locator(table)
    if statement.fiscal_year_focus is not None:
        locators["fiscal_year_focus"] = statement.fiscal_year_focus.locator()
    calendar_start = statement.calendar_starts.get(end)
    start = calendar_start.isoformat() if calendar_start else None
    if statement.shared_year:
        try:
            start = (end.replace(year=end.year - 1) + timedelta(days=1)).isoformat()
        except ValueError:
            pass
    year = statement.fiscal_labels.get(end, end.year)
    return {
        **base, "fact_id": revenue_fact_id(base["source_id"], year),
        "metric": "reported_consolidated_revenue", "metric_label": label.cell.text,
        "raw_amount": raw, "normalized_amount": amount, "currency": claimed_currency or "USD", "scale": scale,
        "basis": "as_reported_in_filing", "scope": "consolidated",
        "reporting_period": {"kind": "annual", "fiscal_year": year, "start": start, "end": end.isoformat()},
        "inline_xbrl": None, "locators": locators,
        **({"explicit_fiscal_label": True} if explicit_label else {}),
    }, value


def _verify_inline(
    document: StatementHTML, statement: DatedStatement, value: GridCell, end: date,
    prior_end: date | None, cik: str, fact: dict[str, Any], weeks: int | None,
) -> None:
    if (end in statement.calendar_starts
            and not value.cell.inline_facts and not document.contexts and not document.unit_measures):
        raise UnsupportedLayout(
            "The consolidated statement displays revenue for this year, "
            "but the original lacks the inline XBRL fact, context, and unit needed for verification."
        )
    tagged = _one(value.cell.inline_facts, "Expected one inline XBRL fact in the revenue cell.")
    inline = tagged.attrs
    concepts = {REVENUE_CONCEPT.casefold()}
    if statement.shared_year or statement.accepts_aggregate_revenues_tag or (
        end in statement.calendar_starts
        and statement.label.cell.text.casefold() in {"revenue", "revenues", "total revenue", "total revenues"}
    ):
        concepts.add("us-gaap:revenues")
    if statement.expanded_columns:
        concepts.update(CONTRACT_REVENUE_CONCEPTS)
    if (inline.get("name") or "").casefold() not in concepts:
        raise UnsupportedLayout("The inline XBRL concept conflicts with the total revenue row.")
    start, context = _inline_period(document, inline, cik, end, prior_end,
                                    statement=statement, weeks=weeks)
    if inline.get("scale") != str(len(str(statement.scale)) - 1):
        raise UnsupportedLayout("Inline XBRL scale conflicts with the visible statement scale.")
    formats = {"ixt:num-dot-decimal"}
    if statement.external_annual_header is not None or statement.expanded_columns:
        formats.add("ixt:numdotdecimal")
    if (inline.get("format") not in formats or inline.get("sign") is not None
            or inline.get("xsi:nil") in {"true", "1"}
            or fact["normalized_amount"] != _normalize(tagged.text, statement.scale)):
        raise UnsupportedLayout("Inline XBRL amount or sign conflicts with the displayed revenue amount.")
    measure = _one(
        document.unit_measures.get(inline.get("unitref") or "", []),
        "The inline XBRL currency unit does not resolve uniquely.",
    )
    currency = fact["currency"]
    if measure.text.casefold() != f"iso4217:{currency.lower()}":
        raise UnsupportedLayout(f"The {currency} inline XBRL unit and visible statement currency could not be reconciled.")
    if statement.expanded_columns and value.cell.text.startswith("$"):
        fact["raw_amount"] = value.cell.text.removeprefix("$").lstrip()
    fact["reporting_period"]["start"] = start.isoformat()
    fact["inline_xbrl"] = {
        "fact_element_id": inline.get("id"), "concept": inline["name"],
        "context_id": inline["contextref"], "unit_id": inline["unitref"],
    }
    fact["locators"].update(currency_measure=measure.locator(), inline_context=context, inline_fact=tagged.locator())


def _annual_facts(
    document: StatementHTML, statement: DatedStatement, periods: dict[date, GridCell],
    cik: str, base: dict[str, Any], diagnostics: list[dict[str, Any]],
    weeks: dict[int, int], qualified_years: set[int] | None = None,
) -> list[dict[str, Any]]:
    facts = []
    ordered = sorted(periods)
    for index, end in enumerate(ordered):
        calendar_start = statement.calendar_starts.get(end)
        prior_end = calendar_start - timedelta(days=1) if calendar_start else (ordered[index - 1] if index else None)
        fact = None
        year = statement.fiscal_labels.get(end, end.year)
        if (statement.fiscal_labels and statement.external_annual_header is None
                and statement.fiscal_year_focus is None):
            weekday = statement.disclosed_year_end_weekday
            prior_end = _fiscal_week_year_end(year - 1, weekday if weekday is not None else 6)
        week_count = weeks.get(year)
        try:
            fact, value = _visible_fact(statement, periods[end], end, base)
            week_cell = statement.displayed_week_cells.get(end)
            if week_cell is not None and not value.cell.inline_facts and week_count is not None:
                start = end - timedelta(weeks=week_count) + timedelta(days=1)
                if prior_end is not None and start != prior_end + timedelta(days=1):
                    raise UnsupportedLayout("The displayed week count conflicts with the preceding fiscal year-end.")
                fact["reporting_period"]["start"] = start.isoformat()
                fact["locators"]["week_count"] = week_cell.locator(statement.table)
            _verify_inline(document, statement, value, end, prior_end, cik, fact, week_count)
        except UnsupportedLayout as exc:
            diagnostics.append({"code": "unsupported_observation", "fiscal_year": year, "message": str(exc)})
            if fact is None or not statement.uses_original_evidence:
                continue
            fact.update(status="provisional",
                        unresolved_requirements=[*fact["unresolved_requirements"], "inline_xbrl_verification"])
            # An independently valid duration is useful even when another inline check fails.
            if statement.fiscal_year_focus is not None and len(value.cell.inline_facts) == 1:
                try:
                    start, context = _inline_period(
                        document, value.cell.inline_facts[0].attrs, cik, end, prior_end,
                        statement=statement, weeks=week_count,
                    )
                except UnsupportedLayout:
                    pass
                else:
                    fact["reporting_period"]["start"] = start.isoformat()
                    fact["locators"]["inline_context"] = context
        if (statement.table.separate_title or statement.original_dated_columns
                or statement.fiscal_labels) and week_count is None:
            fact.update(status="provisional",
                        unresolved_requirements=[*fact["unresolved_requirements"], "fiscal_calendar_verification"])
        if qualified_years and year in qualified_years:
            fact.update(status="provisional",
                        unresolved_requirements=[*fact["unresolved_requirements"], "applicable_notes"])
        facts.append(fact | {"comparative": end < ordered[-1]})
    return facts


def inspect_dated_revenue(
    document: StatementHTML, lines: list[str], source: dict[str, Any],
) -> dict[str, Any]:
    facts: list[dict[str, Any]] = []
    diagnostics: list[dict[str, Any]] = []
    unresolved = []
    coverage = None
    try:
        table = _one([table for table in document.tables if is_dated_statement(table)],
                      "Expected one visible consolidated statement of operations.")
        rows = [row.cells for row in table_grid(table)]
        label = _one([
            entry for row in rows for entry in row
            if entry.cell.text.casefold() in {"total net sales", "total revenue"}
        ], "Expected one total revenue row in the consolidated statement.")
        annual, periods = _period_columns(rows[:label.row - 1])
        ordered = sorted(periods)
        current = ordered[-1]
        company = _cover(document, "entityregistrantname")
        cik = _cover(document, "entitycentralindexkey")
        if (not company or not re.fullmatch(r"[0-9]{10}", cik)
                or _cover(document, "documenttype") != "10-K"
                or _displayed_date(_cover(document, "documentperiodenddate")) != current):
            raise UnsupportedLayout("The 10-K cover identity or period conflicts with the visible statement.")
        if len(document.tables) == 1 and not _shared_source_requirements(source, company, cik, current):
            coverage = statement_periods(table, annual, {end.year: header for end, header in periods.items()},
                                         label, rows)
        units = MONEY_PREAMBLE.match(table.preamble.text) if table.preamble else None
        if units is None:
            raise UnsupportedLayout("The monetary scale is missing from the visible consolidated statement.")
        scale = SCALES[units[1].casefold()]
        assert table.preamble is not None
        statement = DatedStatement(table, rows, label, annual, scale,
                                   {"table": table.number, **table.preamble.locator()})
        requirements = _source_requirements(source, cik, company, current)
        notes = _notes(lines, requirements) if cik == REFERENCE["identity"]["cik"] else []
        if not notes:
            requirements.append("applicable_notes")
        unresolved.extend(requirements)
        base = {
            "source_id": source["source_id"], "company": company,
            "filing_date": source["filing_date"], "parser_version": PARSER_VERSION,
            "evidence_version": EVIDENCE_VERSION, "applicable_notes": notes,
            "status": "provisional" if requirements else "verified",
            "unresolved_requirements": requirements,
            "parent_table_id": f'{source["source_id"]}#table-{table.number}',
        }
        weeks = {int(year): count for year, count in REFERENCE["period_weeks"].items()} if (
            cik == REFERENCE["identity"]["cik"]
        ) else {}
        facts = _annual_facts(document, statement, periods, cik, base, diagnostics, weeks)
    except UnsupportedLayout as exc:
        diagnostics.append({"code": "unsupported_layout", "message": str(exc)})
    if diagnostics:
        unresolved.append("extraction")
    reviewed = REFERENCE["comparison"]
    verified = {fact["reporting_period"]["fiscal_year"]: fact["fact_id"]
                for fact in facts if fact["status"] == "verified"}
    pair_years = (reviewed["prior_year"], reviewed["current_year"])
    comparison = legacy_comparison()
    if all(year in verified for year in pair_years):
        disclosure = reviewed["evidence"]
        if _matches_disclosure(lines, disclosure):
            comparison.update(
                status="compatible", reference_status="compatible", basis=reviewed["basis"],
                scope_caveats=[*reviewed["scope_caveats"], disclosure["scope_caveat"]],
                evidence=[deepcopy(disclosure)], unresolved_requirements=[],
                fact_ids=[verified[year] for year in pair_years],
            )
        else:
            comparison["unresolved_requirements"].append(disclosure["id"])
    unresolved.extend(comparison["unresolved_requirements"])
    return {
        "parser_version": PARSER_VERSION, "evidence_version": EVIDENCE_VERSION, "facts": facts,
        "diagnostics": diagnostics, "unresolved_requirements": unresolved,
        "comparison": comparison,
        "real_source_acceptance": not unresolved,
        **({"statement_periods": coverage} if coverage else {}),
    }


@dataclass(frozen=True)
class RepairedDatedColumns:
    rows: list[list[GridCell]]
    annual: GridCell
    periods: dict[date, GridCell]
    fiscal_labels: dict[date, int]
    focus: EvidenceText
    units: tuple[int, dict[str, int]]
    displayed_week_cells: dict[date, GridCell]


def inspect_original_revenue(
    document: StatementHTML, tables: list[Table], lines: list[str], source: dict[str, Any],
    *, selected_label: tuple[int, int] | None = None, repair: RepairedDatedColumns | None = None,
    verify_lettered_notes: bool = True,
) -> dict[str, Any]:
    """Find an annual observation and verify its evidence without a reviewed reference."""
    facts: list[dict[str, Any]] = []
    diagnostics: list[dict[str, Any]] = []
    requirements: list[str] = []
    parser_version = SHARED_YEAR_PARSER_VERSION
    comparison = legacy_comparison()
    coverage = None
    comparison_candidates: dict[str, Any] = {}
    scoped_money = False
    try:
        table = _one(tables, "Expected one visible consolidated income statement.")
        if selected_label is None and len(document.tables) != 1:
            raise UnsupportedLayout("More than one statement table could contain consolidated revenue.")
        rows = repair.rows if repair else [row.cells for row in table_grid(table)]
        if selected_label is None:
            label = _original_revenue_label(table, rows)
        else:
            row_number, cell_number = selected_label
            label = rows[row_number - 1][cell_number - 1]
        headers = rows[:label.row - 1]
        scoped_money = (selected_label is not None and repair is None
                        and _needs_scoped_money(table, headers, label, rows[label.row - 1]))
        if scoped_money and selected_label is not None:
            # Use the original-cell path, which requires monetary corroboration before retaining a fact.
            facts = _expanded_annual_facts(
                document, table, selected_label, source, lines, verify_lettered_notes=verify_lettered_notes,
                scoped_diagnostics=diagnostics,
            )
            return {
                "parser_version": DATED_COLUMNS_PARSER_VERSION, "evidence_version": SHARED_YEAR_EVIDENCE_VERSION,
                "facts": facts, "diagnostics": diagnostics, "comparison": comparison,
                "unresolved_requirements": list(dict.fromkeys(
                    requirement for fact in facts for requirement in fact["unresolved_requirements"]
                )) + (["extraction"] if diagnostics else []) + comparison["unresolved_requirements"],
                "verification_reference": None, "real_source_acceptance": False,
            }
        date_prefixes: dict[date, GridCell] = {}
        fiscal_labels: dict[date, int] = {}
        fiscal_header = any(cell.cell.text.casefold() == "fiscal" for row in headers for cell in row)
        fiscal_unit_headers = [cell for row in headers for cell in row if FISCAL_YEAR_UNITS.fullmatch(cell.cell.text)]
        disclosed_fiscal_years = False
        policy = StatementPolicies()
        company = _cover(document, "entityregistrantname")
        cik = _cover(document, "entitycentralindexkey")
        cover_end = _original_cover_end(document)
        shared_row = False
        combined_headers = [cell for row in headers for cell in row if COMBINED_YEAR_HEADER.fullmatch(cell.cell.text)]
        has_shared_header = any(SHARED_YEAR_HEADER.fullmatch(cell.cell.text) for row in headers for cell in row)
        calendar_starts: dict[date, date] = {}
        calendar_year_labels = False
        external_header = None
        displayed_week_cells: dict[date, GridCell] = {}
        calendar_note = None
        if repair is not None:
            parser_version = DATED_COLUMNS_PARSER_VERSION
            annual, periods, fiscal_labels = repair.annual, repair.periods, repair.fiscal_labels
            displayed_week_cells = repair.displayed_week_cells
        elif table.separate_title:
            parser_version = TITLED_TABLE_PARSER_VERSION
            annual, periods = _titled_table_columns(headers)
        elif any(cell.cell.text.casefold() in DATED_ANNUAL_HEADERS for row in headers for cell in row):
            parser_version = DATED_COLUMNS_PARSER_VERSION
            annual, periods, date_prefixes = _dated_columns(headers, label)
        elif fiscal_header:
            policy = statement_policy_notes(document, lines, after=table.position, layout="week_based")
            if not policy.week_based_calendar:
                raise UnsupportedLayout("The filing does not establish the calendar for its fiscal year labels.")
            if cover_end is None:
                raise UnsupportedLayout("The fiscal year-end on the filing cover is unresolved.")
            annual, periods, fiscal_labels, date_prefixes = _fiscal_week_columns(
                headers, label, cover_end,
            )
        elif fiscal_unit_headers:
            disclosed_fiscal_years = True
            annual = _one(fiscal_unit_headers, "Expected one fiscal year and units header.")
            policy = fiscal_year_policy_notes(document, lines, after=table.position)
            periods, fiscal_labels = _disclosed_fiscal_year_columns(headers, label, annual, policy)
        elif combined_headers:
            annual, periods = _combined_year_columns(headers, label, combined_headers)
        elif selected_label is not None and (external_header := _external_annual_header(table)) is not None:
            annual, periods, fiscal_labels, displayed_week_cells = _external_year_columns(headers, label, external_header)
            requirements.append("fiscal_calendar_verification")
        elif not has_shared_header and table.preamble:
            calendar_year_labels = True
            policy = reporting_period_policy(document, lines, after=table.position)
            annual, periods, calendar_starts = _disclosed_calendar_columns(headers, label, policy)
        else:
            annual = _one([cell for row in headers for cell in row if SHARED_YEAR_HEADER.fullmatch(cell.cell.text)],
                          "Expected one shared fiscal year-end above the revenue row.")
            shared_row = annual.columns.stop <= label.columns.stop
            periods = _shared_year_columns(headers, annual, label, shared_row=shared_row)
        if not table.separate_title:
            _check_revenue_columns(rows[label.row - 1], label, periods)
        current = max(periods)
        if (not company or not re.fullmatch(r"[0-9]{10}", cik)
                or _cover(document, "documenttype") != "10-K"
                or cover_end != current):
            requirements.append("source_identity_verification")
        scale, unit_locator = (repair.units if repair else
                               _original_statement_scale(table, headers, annual, external_header=external_header))
        shared_retail_year_end = _has_shared_retail_year_end(table, annual, label)
        if shared_retail_year_end:
            calendar_starts = {end: date(end.year - 1, 2, 1) for end in periods if (end.month, end.day) == (1, 31)}
        singular_annual_header = parser_version == DATED_COLUMNS_PARSER_VERSION and annual.cell.text.casefold() == "year ended"
        if singular_annual_header:
            policy = january_calendar_policy_notes(document, lines, after=table.position)
            if policy.year_end_weekday is not None:
                calendar_starts = _january_calendar_starts(periods, policy.weeks, policy.year_end_weekday, diagnostics)
            policy.weeks = {end.year: policy.weeks[end.year] for end in calendar_starts}
            company = company or policy.issuer or ""
        elif (selected_label is not None and parser_version == DATED_COLUMNS_PARSER_VERSION and not document.contexts
                and (calendar := nearest_weekday_calendar(document, lines, after=table.position))):
            rule, note = calendar
            calendar_starts = _nearest_calendar_starts(periods, rule)
            if calendar_starts:
                calendar_note = note
        statement = DatedStatement(table, rows, label, annual, scale, unit_locator,
                                   shared_year=parser_version == SHARED_YEAR_PARSER_VERSION
                                   and not (fiscal_labels or calendar_year_labels),
                                   date_prefixes=date_prefixes,
                                   original_dated_columns=parser_version == DATED_COLUMNS_PARSER_VERSION,
                                   fiscal_labels=fiscal_labels,
                                   disclosed_year_end_weekday=policy.year_end_weekday if fiscal_labels else None,
                                   calendar_starts=calendar_starts, external_annual_header=external_header,
                                   displayed_week_cells=displayed_week_cells,
                                   fiscal_year_focus=repair.focus if repair else None,
                                   requires_separate_currency_marker=shared_retail_year_end,
                                   accepts_aggregate_revenues_tag=selected_label is not None and (
                                       external_header is not None or (
                                           parser_version == DATED_COLUMNS_PARSER_VERSION
                                           and label.cell.text.casefold() in {"total revenue", "total revenues"}
                                       )
                                   ))
        issuer = statement.issuer_heading
        conflicting_heading = issuer is not None and _company_words(issuer.text, statement=True) != _company_words(company)
        if disclosed_fiscal_years:
            if conflicting_heading or not policy.issuer or _issuer_name(policy.issuer) != _issuer_name(company):
                requirements.append("statement_issuer_verification")
        elif calendar_year_labels and (
            not policy.issuer or _company_words(policy.issuer) != _company_words(company) or conflicting_heading
        ):
            requirements.append("statement_issuer_verification")
        elif not (table.separate_title or table.embedded_heading or calendar_year_labels) and (
            issuer is None or conflicting_heading
        ):
            requirements.append("statement_issuer_verification")
        if singular_annual_header and (not policy.issuer or _issuer_name(policy.issuer) != _issuer_name(company)):
            requirements.append("statement_issuer_verification")
        requirements.extend(_shared_source_requirements(source, company, cik, current))
        if not requirements:
            coverage = statement_periods(
                table, annual, {fiscal_labels.get(end, end.year): header for end, header in periods.items()},
                label, rows, date_prefixes={fiscal_labels.get(end, end.year): cell for end, cell in date_prefixes.items()},
            )
            if (shared_row or combined_headers or calendar_year_labels or fiscal_labels
                    or parser_version == DATED_COLUMNS_PARSER_VERSION) and not coverage:
                raise UnsupportedLayout("The visible fiscal year headers do not establish an unambiguous period inventory.")
        weeks: dict[int, int] = {}
        qualified_years: set[int] = set()
        acquisition_notes: list[dict[str, Any]] = []
        caveats: list[str] | None = []
        pair = sorted(periods)[-2:]
        current_year = fiscal_labels.get(current, current.year)
        if shared_retail_year_end:
            calendar_verified, evidence = january_31_retail_disclosures(
                document, lines, after=table.position, company=company, ends=set(periods),
            )
            notes = evidence.notes
            qualified_years = evidence.qualified_years | (set(end.year for end in periods) - evidence.covered_years)
            caveats = None
            if not calendar_verified:
                requirements.append("fiscal_calendar_verification")
            if evidence.gap:
                diagnostics.append({"code": "unsupported_notes", "message": evidence.gap})
            else:
                for year in sorted(qualified_years):
                    detail = ("A filing disclosure qualifies the revenue basis for this fiscal year."
                              if year in evidence.qualified_years
                              else "The applicable disclosures do not establish coverage for this reporting period.")
                    diagnostics.append({"code": "unsupported_notes", "fiscal_year": year, "message": detail})
        elif table.separate_title:
            notes, weeks, qualified_years = dated_policy_notes(document, lines, after=table.position, issuer=company)
        elif singular_annual_header:
            notes, weeks, qualified_years = policy.notes, policy.weeks, policy.qualified_years
        elif statement.original_dated_columns:
            notes, weeks, qualified_years = numbered_policy_notes(document, lines, after=table.position)
            acquisition = acquisition_revenue_notes(document, lines, after=table.position, year=current_year)
            if acquisition is None:
                qualified_years.add(current_year)
                diagnostics.append({
                    "code": "unsupported_notes", "fiscal_year": current_year,
                    "message": "The applicable acquisition disclosures could not be established.",
                })
            else:
                acquisition_notes, caveats = acquisition
        elif disclosed_fiscal_years:
            notes, weeks, qualified_years = policy.notes, policy.weeks, policy.qualified_years
        elif calendar_year_labels:
            notes, weeks, qualified_years = policy.notes, policy.weeks, policy.qualified_years
            caveats = policy.caveats
        elif combined_headers:
            policy = unnumbered_revenue_policy(document, lines, after=table.position)
            notes, qualified_years, caveats = policy.notes, policy.qualified_years, policy.caveats
        elif (reference := TOTAL_REVENUE_NOTE.fullmatch(label.cell.text)) and not table.embedded_heading:
            policy = referenced_revenue_policy(document, lines, after=table.position, number=int(reference[1]))
            notes, qualified_years, caveats = policy.notes, policy.qualified_years, policy.caveats
        elif fiscal_header or table.embedded_heading or (
            table.heading and re.fullmatch(r"statements? of consolidated income", table.heading.text, re.I)
        ):
            if not fiscal_header:
                policy = statement_policy_notes(
                    document, lines, after=table.position,
                    layout="continuing_operations" if table.embedded_heading else "transportation",
                )
            notes, weeks, qualified_years = policy.notes, policy.weeks, policy.qualified_years
            acquisition_notes, caveats = policy.comparison_notes, policy.caveats
            if table.embedded_heading:
                if not notes or not policy.issuer:
                    coverage = None
                elif _company_words(policy.issuer) != _company_words(company):
                    requirements.append("statement_issuer_verification")
                    coverage = None
            elif not _transaction_in_period(policy.transaction_date, pair[0], current):
                qualified_years.add(current_year)
                acquisition_notes, caveats = [], None
        else:
            extended_notes = cross_section_policy_notes(
                document, lines, after=table.position, comparison_years={end.year for end in pair},
            )
            if extended_notes is None:
                notes = accounting_policy_notes(
                    document, lines, after=table.position, includes_fees=any(
                        cell.cell.text.casefold() == "membership and other income"
                        for row in headers for cell in row
                    ),
                )
            else:
                notes, caveats, qualified_years = extended_notes
        for end, cell in displayed_week_cells.items():
            match = DISPLAYED_WEEKS.fullmatch(cell.cell.text)
            assert match is not None
            year = fiscal_labels[end]
            displayed = int(match[1])
            if year in weeks and weeks[year] != displayed:
                raise UnsupportedLayout("The displayed week count conflicts with the filing's calendar disclosure.")
            weeks[year] = displayed
        if len(notes) < 2:
            requirements.append("applicable_notes")
            diagnostics.append({"code": "unsupported_notes",
                                "message": "The applicable filing disclosures could not be established."})
        if calendar_note is not None:
            notes = [*notes, calendar_note]
        base = {
            "source_id": source["source_id"], "company": company or None,
            "filing_date": source["filing_date"], "parser_version": parser_version,
            "evidence_version": SHARED_YEAR_EVIDENCE_VERSION, "applicable_notes": notes,
            "status": "provisional" if requirements else "verified",
            "unresolved_requirements": requirements.copy(),
            "parent_table_id": f'{source["source_id"]}#table-{table.number}',
        }
        facts = _annual_facts(document, statement, periods, cik, base, diagnostics, weeks, qualified_years)
        for fact in facts:
            if shared_retail_year_end and fact.get("inline_xbrl"):
                fact["include_inline_period_citation"] = True
            if fact["reporting_period"]["fiscal_year"] == current_year and acquisition_notes:
                fact["applicable_notes"] = [*fact["applicable_notes"], *acquisition_notes]
        pair_years = [fiscal_labels.get(end, end.year) for end in pair]
        disclosures = comparison_disclosures(document, lines, after=table.position, years=set(pair_years))
        if disclosures:
            comparison_candidates = {"fiscal_years": pair_years, "candidates": disclosures}
        comparison = compare_original_revenue(facts, pair_years, weeks, disclosures, unresolved_notes=caveats is None)
        if comparison["status"] == "compatible" and caveats:
            comparison["scope_caveats"].extend(caveats)
    except UnsupportedLayout as exc:
        diagnostics.append({"code": "unsupported_layout", "message": str(exc)})
        if selected_label is not None and repair is None and len(tables) == 1 and not scoped_money:
            try:
                facts = _expanded_annual_facts(
                    document, tables[0], selected_label, source, lines, verify_lettered_notes=verify_lettered_notes,
                )
            except UnsupportedLayout as expanded_error:
                diagnostics.append({"code": "unsupported_layout", "message": str(expanded_error)})
            else:
                diagnostics.clear()
                requirements = facts[0]["unresolved_requirements"]
                parser_version = DATED_COLUMNS_PARSER_VERSION
    unresolved = list(dict.fromkeys([*requirements, *(
        requirement for fact in facts for requirement in fact["unresolved_requirements"]
    )]))
    return {
        "parser_version": parser_version, "evidence_version": SHARED_YEAR_EVIDENCE_VERSION,
        "facts": facts, "diagnostics": diagnostics, "comparison": comparison,
        "unresolved_requirements": [*unresolved, *(["extraction"] if diagnostics else []),
                                    *comparison["unresolved_requirements"]],
        "verification_reference": None, "real_source_acceptance": False,
        **({"statement_periods": coverage} if coverage else {}),
        **({"comparison_disclosure_candidates": comparison_candidates} if comparison_candidates else {}),
    }


@dataclass(frozen=True)
class StatementPeriodHeader:
    header: GridCell
    end: date | None = None
    prefix: GridCell | None = None


def original_statement_periods(
    document: StatementHTML, table: Table, rows: list[list[GridCell]], label: GridCell, source: dict[str, Any],
) -> dict[str, Any] | None:
    """Verify the visible annual period inventory for the selected consolidated revenue row."""
    company = _cover(document, "entityregistrantname")
    cik = _cover(document, "entitycentralindexkey")
    cover_end = _original_cover_end(document)
    if (not company or not re.fullmatch(r"[0-9]{10}", cik) or cover_end is None
            or _cover(document, "documenttype") != "10-K"):
        return None
    conflicts = _shared_source_requirements(source, company, cik, cover_end)
    if conflicts and not (
        conflicts == ["supplied_company_conflict"] and _delaware_company_variant(document, source["company"], company)
    ):
        return None
    try:
        revenue_row = rows[label.row - 1]
        headers = rows[:label.row - 1]
        focus = _statement_fiscal_focus(document, cik, cover_end)
        offset = cover_end.year - int(focus.text) if focus else 0
        annual, periods = _visible_period_headers(headers, label, cover_end, focus)
        ends = sorted(period.end for period in periods.values() if period.end is not None)
        if _expanded_statement_issuer(document, table, company, ends) is None:
            return None
        columns = {year: period.header for year, period in periods.items()}
        _check_revenue_columns(revenue_row, label, columns)
        _check_remaining_statement_columns(rows, label, columns)
        latest_year = max(periods)
        inline_periods: dict[int, tuple[date, date]] = {}
        for cell in revenue_row:
            if cell is label or not cell.cell.inline_facts:
                continue
            year = _one([year for year, header in columns.items() if set(cell.columns) <= set(header.columns)],
                        "A revenue cell does not align with one displayed fiscal year.")
            start, end = _statement_inline_dates(document, cell, cik)
            if (end.year - year != cover_end.year - latest_year
                    or (periods[year].end is not None and end != periods[year].end)
                    or (year == latest_year and end != cover_end)
                    or (year in inline_periods and inline_periods[year] != (start, end))):
                return None
            inline_periods[year] = (start, end)
        shared_retail_year_end = _has_shared_retail_year_end(table, annual, label)
        for year, (start, end) in inline_periods.items():
            previous = inline_periods.get(year - 1)
            prior_header = periods.get(year - 1)
            prior_end = prior_header.end if prior_header is not None else None
            if previous is not None:
                prior_end = previous[1]
            if prior_end is not None and (start - prior_end).days != 1:
                return None
            if shared_retail_year_end and (end.month, end.day) == (1, 31) and start != date(year - 1, 2, 1):
                return None
        prefixes = {year: period.prefix for year, period in periods.items() if period.prefix is not None}
        coverage = statement_periods(table, annual, columns, label, rows, date_prefixes=prefixes)
        if coverage is not None and focus is not None and offset and ends:
            coverage["fiscal_year_focus"] = focus.locator()
        return coverage
    except UnsupportedLayout:
        return None


def _visible_period_headers(
    rows: list[list[GridCell]], label: GridCell, cover_end: date, focus: InlineFact | None,
) -> tuple[GridCell, dict[int, StatementPeriodHeader]]:
    cells = [cell for row in rows for cell in row if cell.cell.text]
    shared = [cell for cell in cells if SHARED_YEAR_HEADER.fullmatch(cell.cell.text)]
    dated = [cell for cell in cells if STATEMENT_DATE_CAPTION.fullmatch(cell.cell.text)]
    explicit = [(int(match[1]), cell) for cell in cells if (match := EXPLICIT_FISCAL_YEAR.fullmatch(cell.cell.text))]
    if sum(map(bool, (shared, dated, explicit))) != 1:
        raise UnsupportedLayout("Expected one kind of annual statement period header.")
    fiscal_year = int(focus.text) if focus else None
    if explicit:
        annual = explicit[0][1]
        periods = {year: StatementPeriodHeader(cell) for year, cell in explicit}
        if len(periods) != len(explicit):
            raise UnsupportedLayout("The visible fiscal year labels are duplicated.")
        if fiscal_year != max(periods):
            raise UnsupportedLayout("The visible fiscal year labels conflict with the filing cover.")
    else:
        annual = _one(shared or dated, "Expected one annual statement period caption.")
        date_prefixes: dict[date, GridCell] = {}
        if shared:
            dated_periods = _shared_year_columns(rows, annual, label, shared_row=annual.columns.stop <= label.columns.stop)
            if fiscal_year is not None and fiscal_year != cover_end.year:
                raise UnsupportedLayout("The shared calendar year-end conflicts with the filing fiscal year focus.")
        else:
            if fiscal_year is None:
                raise UnsupportedLayout("The filing cover does not identify the displayed fiscal year labels.")
            _, dated_periods, date_prefixes = _dated_columns(rows, label, annual=annual)
        offset = cover_end.year - fiscal_year if fiscal_year is not None else 0
        periods = {end.year - offset: StatementPeriodHeader(cell, end, date_prefixes.get(end))
                   for end, cell in dated_periods.items()}
        ordered_ends = sorted(dated_periods)
        if (ordered_ends[-1] != cover_end
                or any((end - prior).days not in {364, 365, 366, 371}
                       for prior, end in zip(ordered_ends, ordered_ends[1:]))):
            raise UnsupportedLayout("The displayed annual dates do not align through the filing year-end.")
    years = sorted(periods)
    header_row = {period.header.row for period in periods.values()}
    if (len(years) < 2 or years != list(range(years[0], years[-1] + 1)) or len(header_row) != 1
            or any(period.header.columns.start < label.columns.stop for period in periods.values())):
        raise UnsupportedLayout("The visible fiscal year headers do not establish a complete period inventory.")
    recognized = [annual, *(period.header for period in periods.values()), *(period.prefix for period in periods.values())]
    if any(cell not in recognized and (
        cell.columns.start >= label.columns.stop or ADDITIONAL_PERIOD_LABEL.search(cell.cell.text)
        or SUBANNUAL_CAPTION.search(cell.cell.text) or FISCAL_YEAR.fullmatch(cell.cell.text)
        or EXPLICIT_FISCAL_YEAR.fullmatch(cell.cell.text)
        or (MONTH_DAY.fullmatch(cell.cell.text) and cell.cell.text.split()[0].casefold() in DATE_MONTHS)
    ) for cell in cells):
        raise UnsupportedLayout("Other period labels conflict with the displayed fiscal years.")
    return annual, periods


def _check_remaining_statement_columns(
    rows: list[list[GridCell]], label: GridCell, columns: dict[int, GridCell],
) -> None:
    if any(
        cell.columns.start >= label.columns.stop and _normalize(cell.cell.text, 1) is not None
        and not any(set(cell.columns) <= set(header.columns) for header in columns.values())
        for row in rows[label.row:] for cell in row
    ):
        raise UnsupportedLayout("A populated statement column is missing its fiscal year label.")


def _statement_fiscal_focus(document: StatementHTML, cik: str, cover_end: date) -> InlineFact | None:
    candidates = document.cover_facts.get("dei:documentfiscalyearfocus", [])
    if not candidates:
        return None
    focus = _one(candidates, "Expected a unique filing fiscal year focus.")
    if (not isinstance(focus, InlineFact) or not FISCAL_YEAR.fullmatch(focus.text)
            or cover_end.year - int(focus.text) not in {0, 1}):
        raise UnsupportedLayout("Invalid filing fiscal year focus.")
    context = _one(document.contexts.get(focus.attrs.get("contextref") or "", []),
                   "The filing fiscal year focus has no unique inline context.")
    fields = {name: field.text for name, field in context.fields.items()}
    if (context.dimensioned or context.identifier_scheme not in {"http://www.sec.gov/CIK", "https://www.sec.gov/CIK"}
            or fields.get("xbrli:identifier") != cik
            or fields.get("xbrli:enddate") != cover_end.isoformat()):
        raise UnsupportedLayout("The filing fiscal year focus conflicts with the filing cover.")
    return focus


def _statement_inline_dates(document: StatementHTML, cell: GridCell, cik: str) -> tuple[date, date]:
    context_id, end = _expanded_context(document, cell)
    context = document.contexts[context_id][0]
    identifier = context.fields.get("xbrli:identifier")
    start_field = context.fields.get("xbrli:startdate")
    try:
        start = date.fromisoformat(start_field.text if start_field else "")
    except ValueError as exc:
        raise UnsupportedLayout("The inline statement context has no valid annual start date.") from exc
    if (context.dimensioned or context.identifier_scheme not in {"http://www.sec.gov/CIK", "https://www.sec.gov/CIK"}
            or identifier is None or identifier.text != cik
            or (end - start).days + 1 not in {364, 365, 366, 371}):
        raise UnsupportedLayout("The inline context conflicts with the consolidated annual statement.")
    return start, end


def _original_revenue_label(table: Table, rows: list[list[GridCell]]) -> GridCell:
    labels = SHARED_REVENUE_LABELS | {"net revenue"} if table.separate_title else SHARED_REVENUE_LABELS
    candidates = [cell for row in rows for cell in row
                  if (cell.cell.text.casefold() in labels or TOTAL_REVENUE_NOTE.fullmatch(cell.cell.text))
                  and any(entry is not cell and entry.cell.text for entry in row)]
    if table.embedded_heading:
        candidates = [cell for cell in candidates if cell.cell.text.casefold().startswith("total ")]
    # Net sales may be a subtotal when the statement also reports total revenue.
    if not candidates:
        candidates = [cell for row in rows for cell in row if cell.cell.text.casefold() == "net sales"]
    return _one(candidates, "Expected one total revenue row in the consolidated statement.")


def _dated_columns(
    rows: list[list[GridCell]], label: GridCell, *, annual: GridCell | None = None,
) -> tuple[GridCell, dict[date, GridCell], dict[date, GridCell]]:
    if annual is None:
        annual = _one([cell for row in rows for cell in row if cell.cell.text.casefold() in DATED_ANNUAL_HEADERS],
                      "Expected one annual period header above the revenue row.")
    dated_rows = []
    for row in rows[annual.row - 1:]:
        cells = [cell for cell in row if cell is not annual and cell.cell.text
                 and cell.columns.start >= label.columns.stop]
        if any(DATE_HEADER.fullmatch(cell.cell.text) or MONTH_DAY.fullmatch(cell.cell.text)
               or FISCAL_YEAR.fullmatch(cell.cell.text) for cell in cells):
            dated_rows.append(cells)

    message = "The displayed fiscal year columns are ambiguous."
    prefixes: dict[date, GridCell] = {}
    if len(dated_rows) == 1:
        periods = {_displayed_date(cell.cell.text): cell for cell in dated_rows[0]}
    elif len(dated_rows) == 2:
        month_days, years = dated_rows
        if (len(month_days) != len(years) or not all(MONTH_DAY.fullmatch(cell.cell.text) for cell in month_days)
                or not all(FISCAL_YEAR.fullmatch(cell.cell.text) for cell in years)):
            raise UnsupportedLayout("Each split fiscal date header needs a month/day cell and a year cell.")
        periods = {}
        for prefix, year in zip(month_days, years, strict=True):
            if prefix.columns != year.columns:
                raise UnsupportedLayout("The split month/day and year headers do not align by column.")
            end = _displayed_date(f"{prefix.cell.text.rstrip(',')}, {year.cell.text}")
            periods[end], prefixes[end] = year, prefix
    else:
        raise UnsupportedLayout(message)

    headers = dated_rows[-1]
    if (len(periods) != len(headers) or len({end.year for end in periods}) != len(headers) or len(headers) < 2
            or (annual.columns.stop > label.columns.stop and not all(
                set(header.columns) <= set(annual.columns) for header in headers
            ))):
        raise UnsupportedLayout(message)
    return annual, periods, prefixes


def _expanded_scale(
    table: Table, headers: list[list[GridCell]],
) -> tuple[int, dict[str, int], bool]:
    assert table.heading is not None
    entries: list[tuple[EvidenceText, dict[str, int]]] = [
        (cell.cell, cell.locator(table)) for row in headers for cell in row
    ]
    entries.extend((block, block.locator()) for block in table.nearby if block.position >= table.heading.position)
    entries.append((table.heading, table.heading.locator()))
    scales = {}
    for entry, locator in entries:
        text = entry.text
        if match := MONTH_DAY_CAPTION.search(text):
            text = text[:match.start()].rstrip(" ,;")
        if entry is table.heading:
            units = re.search(r"\(([^()]+)\)(?:\s*\(note \d+\))?$", text, re.I)
            text = units[1] if units else text
        scale = displayed_money_scale(text)
        if scale is not None:
            scales[entry.position] = (scale, locator, bool(re.search(r"\$|\bdollars\b", text, re.I)))
    return _one(list(scales.values()), "Expected one original monetary scale for the displayed columns.")


def _scoped_statement_scale(
    table: Table, headers: list[list[GridCell]], label: GridCell, value: GridCell,
) -> tuple[int, dict[str, int], bool]:
    assert table.heading is not None
    entries: dict[tuple[int, int], tuple[EvidenceText, dict[str, int]]] = {}
    if table.preamble is not None and table.heading.position < table.preamble.position < table.position:
        entries[table.preamble.position] = (table.preamble, table.preamble.locator())
    for block in table.nearby:
        if block.position <= table.heading.position:
            continue
        if (COMPANY_CAPTION.fullmatch(block.text) or STATEMENT_DATE_CAPTION.fullmatch(block.text)
                or MONTH_DAY_CAPTION.fullmatch(block.text) or EXTERNAL_YEAR_ENDS.fullmatch(block.text)):
            continue
        if not is_monetary_caption(block.text):
            entries.clear()
            break
        entries[block.position] = (block, block.locator())
    if table.caption is not None:
        entries[table.caption.position] = (table.caption, table.caption.locator())
    amounts_started = False
    for row in headers:
        for cell in row:
            if cell.cell is not table.heading and CAPTION_SECTION.match(cell.cell.text):
                raise UnsupportedLayout("The monetary declaration belongs to a different statement section.")
        amounts_started |= _amount_row(row)
        if amounts_started:
            continue
        for cell in row:
            if _caption_covers_value(cell, label, value):
                entries[cell.cell.position] = (cell.cell, cell.locator(table, original_position=True))

    declarations = []
    shares_only = False
    for entry, locator in entries.values():
        text = entry.text.strip("()")
        shares_only |= SHARES_ONLY.fullmatch(text) is not None
        base = _share_exception_base(entry.text) or text
        if match := MONTH_DAY_CAPTION.search(base):
            base = base[:match.start()].rstrip(" ,;")
        currency = False
        if MONETARY_BASE.fullmatch(base):
            if " of " in base.casefold():
                amount_scale, _, unit = base.casefold().partition(" of ")
            else:
                unit, _, amount_scale = base.casefold().partition(" in ")
            if not USD_WORDS.fullmatch(unit):
                raise UnsupportedLayout("The visible monetary declaration conflicts with USD currency.")
            currency = True
            scale = displayed_money_scale(amount_scale)
        else:
            scale = displayed_money_scale(base)
            currency = bool(re.search(r"\$|\bdollars\b", base, re.I))
        if scale is not None:
            declarations.append((scale, locator, currency))
    if not declarations:
        if shares_only:
            raise UnsupportedLayout("The visible declaration gives a scale only for shares or per-share data.")
        raise UnsupportedLayout("No visible monetary declaration governs the revenue cell's table and column.")
    if len({scale for scale, _, _ in declarations}) != 1:
        raise UnsupportedLayout("Conflicting monetary declarations govern the revenue cell.")
    return max(declarations, key=lambda declaration: declaration[2])


def _expanded_revenue_row(
    headers: list[list[GridCell]], periods: dict[date, GridCell], row: list[GridCell],
) -> list[GridCell]:
    """Remove explicitly labelled percent-of-sales columns from a paired layout."""
    percentages = [cell for header in headers for cell in header if cell.cell.text.casefold() == "% sales"]
    if not percentages:
        return row
    amount_headers = [cell for header in headers for cell in header if cell.cell.text.casefold() == "amount"]
    paired = [
        [cell for cell in (*amount_headers, *percentages) if set(cell.columns) <= set(period.columns)]
        for period in periods.values()
    ]
    if (len(amount_headers) != len(percentages) or len(percentages) != len(periods)
            or any({cell.cell.text.casefold() for cell in cells} != {"amount", "% sales"}
                   or len(cells) != 2 or len({cell.row for cell in cells}) != 1 for cells in paired)):
        raise UnsupportedLayout("The amount and percentage subcolumns do not align with the fiscal periods.")
    for cell in row:
        if not cell.cell.text or not any(set(cell.columns) <= set(period.columns) for period in periods.values()):
            continue
        if sum(set(cell.columns) <= set(header.columns) for header in (*amount_headers, *percentages)) != 1:
            raise UnsupportedLayout("A fiscal period cell crosses the amount and percentage subcolumns.")
    return [cell for cell in row if not any(set(cell.columns) <= set(percent.columns) for percent in percentages)]


def _expanded_context(
    document: StatementHTML, value: GridCell | None,
) -> tuple[str, date]:
    if value is None:
        raise UnsupportedLayout("A displayed fiscal column has no revenue amount.")
    tag = _one(value.cell.inline_facts, "Expected one inline revenue fact per displayed fiscal column.")
    context_id = tag.attrs.get("contextref") or ""
    context = _one(document.contexts.get(context_id, []), "The inline revenue context is ambiguous.")
    end = context.fields.get("xbrli:enddate")
    try:
        return context_id, date.fromisoformat(end.text if end else "")
    except ValueError as exc:
        raise UnsupportedLayout("The inline revenue context has no valid year-end.") from exc


def _expanded_annual_facts(
    document: StatementHTML, table: Table, selection: tuple[int, int], source: dict[str, Any], lines: list[str],
    *, verify_lettered_notes: bool, scoped_diagnostics: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Reconcile unfamiliar layouts as provisional facts using the original evidence."""
    rows = [row.cells for row in table_grid(table)]
    row_number, cell_number = selection
    label = rows[row_number - 1][cell_number - 1]
    headers = rows[:row_number - 1]
    row = rows[row_number - 1]
    focus = _one(document.cover_facts.get("dei:documentfiscalyearfocus", []),
                 "Expected one filing fiscal year focus for the displayed columns.")
    cover_end = _original_cover_end(document)
    cik = _cover(document, "entitycentralindexkey")
    company = _cover(document, "entityregistrantname")
    cover_form = _cover(document, "documenttype")
    if (not isinstance(focus, InlineFact) or not FISCAL_YEAR.fullmatch(focus.text) or cover_end is None
            or not re.fullmatch(r"[0-9]{10}", cik) or cover_form not in {"", "10-K"}):
        raise UnsupportedLayout("The filing cover does not establish the current fiscal period and issuer.")
    annual_cells = [cell for header in headers for cell in header if STATEMENT_DATE_CAPTION.fullmatch(cell.cell.text)]
    prefixes: dict[date, GridCell] = {}
    anchor = None
    explicit_labels = any(EXPLICIT_FISCAL_YEAR.fullmatch(cell.cell.text) for header in headers for cell in header)
    if explicit_labels:
        _statement_fiscal_focus(document, cik, cover_end)
        annual, fiscal_headers = _visible_period_headers(headers, label, cover_end, focus)
        columns = {year: period.header for year, period in fiscal_headers.items()}
        _check_remaining_statement_columns(rows, label, columns)
        offset = cover_end.year - int(focus.text)
        periods = {_nearest_weekday_year_end(year + offset, 1, 31, 5): cell for year, cell in columns.items()}
    elif annual_cells:
        annual = _one(annual_cells, "Expected one caption for the displayed fiscal dates.")
        try:
            annual, periods, prefixes = _dated_columns(headers, label, annual=annual)
        except UnsupportedLayout as exc:
            if not annual.cell.text.casefold().endswith("ending"):
                raise
            raise UnsupportedLayout(f"The split fiscal date headers are incomplete or conflicting. {exc}") from exc
        row = _expanded_revenue_row(headers, periods, row)
    else:
        year_rows = [[cell for cell in header if cell.columns.start >= label.columns.stop
                      and FISCAL_YEAR.fullmatch(cell.cell.text)] for header in headers]
        years = _one([year_row for year_row in year_rows if year_row], "Expected one row of fiscal year labels.")
        date_captions = [(cell, match[1]) for header in headers for cell in header
                         if (match := MONTH_DAY_CAPTION.search(cell.cell.text))]
        if date_captions:
            annual, anchor = _one(date_captions, "Expected one shared fiscal year-end caption.")
            if annual.row > years[0].row or (
                annual.columns.stop > label.columns.stop
                and any(not set(cell.columns) <= set(annual.columns) for cell in years)
            ):
                raise UnsupportedLayout("The shared fiscal year-end does not cover the displayed years.")
        else:
            annual = years[0]
        periods = {}
        for cell in years:
            _, end = _expanded_context(document, _value_cell(row, label, cell))
            if end in periods:
                raise UnsupportedLayout("The displayed fiscal years reference the same inline year-end.")
            year = int(cell.cell.text)
            if anchor and end != _displayed_date(f"{anchor}, {year}"):
                raise UnsupportedLayout("The shared fiscal year-end conflicts with the inline year-end.")
            periods[end] = cell
    split_fiscal_dates = bool(prefixes) and annual.cell.text.casefold().endswith("ending")
    if split_fiscal_dates:
        _statement_fiscal_focus(document, cik, cover_end)
    recognized = [annual, *periods.values(), *prefixes.values()]
    if any(cell not in recognized and (
        ADDITIONAL_PERIOD_LABEL.search(cell.cell.text)
        or (MONTH_DAY.fullmatch(cell.cell.text) and cell.cell.text.split()[0].casefold() in DATE_MONTHS)
        or FISCAL_YEAR.fullmatch(cell.cell.text) or SUBANNUAL_CAPTION.search(cell.cell.text)
    ) for header in headers for cell in header):
        raise UnsupportedLayout("Other period labels conflict with the displayed fiscal years.")
    ends = sorted(periods)
    if (len(ends) < 2 or ends[-1] != cover_end
            or any((end - prior).days not in {364, 365, 366, 371} for prior, end in zip(ends, ends[1:]))):
        raise UnsupportedLayout("The displayed columns do not establish consecutive years through the filing year-end.")
    fiscal_labels = {end: int(focus.text) - index for index, end in enumerate(reversed(ends))}
    if any(end.year - year not in {0, 1} or (
        not annual_cells and not explicit_labels and int(periods[end].cell.text) != year
    ) for end, year in fiscal_labels.items()):
        raise UnsupportedLayout("The fiscal year labels conflict with the filing's fiscal year focus.")
    _check_revenue_columns(row, label, periods)
    rows[row_number - 1] = row
    current_context, _ = _expanded_context(document, _value_cell(row, label, periods[cover_end]))
    if current_context != focus.attrs.get("contextref"):
        raise UnsupportedLayout("The fiscal year focus does not identify the current revenue period.")
    scale, unit, declares_dollars = (
        (1, {}, False) if scoped_diagnostics is not None else _expanded_scale(table, headers)
    )
    statement = DatedStatement(
        table, rows, label, annual, scale, unit, date_prefixes=prefixes, original_dated_columns=True,
        fiscal_labels=fiscal_labels, accepts_aggregate_revenues_tag=True, fiscal_year_focus=focus,
        expanded_columns=True, currency_declaration=unit if declares_dollars else None,
    )
    week_cells: dict[date, GridCell] = {}
    for header in headers:
        for cell in header:
            if DISPLAYED_WEEKS.fullmatch(cell.cell.text):
                end = _one([end for end, period in periods.items() if set(cell.columns) <= set(period.columns)],
                           "A displayed week count does not identify one fiscal period.")
                if end in week_cells:
                    raise UnsupportedLayout("More than one week count is displayed for a fiscal period.")
                week_cells[end] = cell
    issuer = _expanded_statement_issuer(document, table, company, ends)
    incorporation = _delaware_company_variant(document, source["company"], company) if issuer else None
    requirements = ["fiscal_calendar_verification", "applicable_notes"]
    if not company or not cover_form:
        requirements.append("source_identity_verification")
    requirements.extend(_shared_source_requirements(source, company, cik, cover_end))
    base = {
        "source_id": source["source_id"], "company": company or None,
        "filing_date": source["filing_date"], "parser_version": DATED_COLUMNS_PARSER_VERSION,
        "evidence_version": SHARED_YEAR_EVIDENCE_VERSION, "applicable_notes": [], "status": "provisional",
        "unresolved_requirements": requirements,
        "parent_table_id": f'{source["source_id"]}#table-{table.number}',
    }
    calendar = None
    policies = None
    if split_fiscal_dates or explicit_labels:
        calendar, policies = numbered_retail_disclosures(
            document, lines, after=table.position, company=company, explicit_fiscal_labels=explicit_labels,
        )
    elif annual_cells:
        calendar = nearest_january_saturday_disclosure(document, lines, after=table.position, company=company)
        if verify_lettered_notes:
            policies = lettered_revenue_policies(document, lines, after=table.position, company=company)
    cover = document.cover_facts["dei:entityregistrantname"][0].locator() if company else None
    facts = []
    for index, end in enumerate(ends):
        prior = ends[index - 1] if index else None
        week_cell = week_cells.get(end)
        count = DISPLAYED_WEEKS.fullmatch(week_cell.cell.text) if week_cell else None
        displayed_weeks = int(count[1]) if count else None
        fact = None
        try:
            if scoped_diagnostics is not None:
                physical_value = _value_cell(row, label, periods[end])
                if physical_value is None:
                    raise UnsupportedLayout("The revenue cell is missing from the displayed fiscal year column.")
                scale, unit, declares_dollars = _scoped_statement_scale(table, headers, label, physical_value)
                statement = replace(statement, scale=scale, unit_header=unit,
                                    currency_declaration=unit if declares_dollars else None)
            fact, value = _visible_fact(statement, periods[end], end, base)
            _verify_inline(document, statement, value, end, prior, cik, fact, displayed_weeks)
        except UnsupportedLayout as exc:
            if scoped_diagnostics is not None:
                scoped_diagnostics.append({
                    "code": "unsupported_observation", "fiscal_year": fiscal_labels[end], "message": str(exc),
                })
                continue
            if fact is None or calendar is None:
                raise
            fact["unresolved_requirements"] = [*requirements, "inline_xbrl_verification"]
            if split_fiscal_dates or explicit_labels:
                fact["inline_xbrl_gap"] = str(exc)
            # The period context can still corroborate the calendar if only a separate inline check failed.
            try:
                tagged = _one(value.cell.inline_facts, "Expected one inline XBRL fact in the revenue cell.")
                start_date, context = _inline_period(document, tagged.attrs, cik, end, prior,
                                                     statement=statement, weeks=None)
            except UnsupportedLayout:
                pass
            else:
                fact["reporting_period"]["start"] = start_date.isoformat()
                fact["locators"]["inline_context"] = context
        if cover:
            fact["locators"]["cover_registrant"] = cover
        if issuer is not None and (explicit_labels or "inline_context" in fact["locators"]):
            fact["locators"]["statement_issuer"] = issuer.locator()
            if incorporation:
                fact["locators"]["cover_incorporation"] = incorporation.locator()
                fact["unresolved_requirements"] = [
                    requirement for requirement in fact["unresolved_requirements"]
                    if requirement != "supplied_company_conflict"
                ]
        else:
            fact["unresolved_requirements"] = [
                "statement_issuer_verification", *fact["unresolved_requirements"],
            ]
        if anchor and date.fromisoformat(fact["reporting_period"]["start"]) != _displayed_date(
            f"{anchor}, {end.year - 1}"
        ) + timedelta(days=1):
            raise UnsupportedLayout("The inline start conflicts with the displayed shared year-end.")
        if week_cell:
            fact["locators"]["week_count"] = week_cell.locator(table)
        if (calendar and calendar.locator and _matches_january_calendar(
            calendar, fiscal_labels[end], end, fact["reporting_period"]["start"], displayed_weeks,
        )):
            fact["locators"]["fiscal_calendar"] = calendar.locator
            fact["unresolved_requirements"] = [
                requirement for requirement in fact["unresolved_requirements"]
                if requirement != "fiscal_calendar_verification"
            ]
        elif calendar and calendar.locator:
            fact["fiscal_calendar_gap"] = (
                "The disclosed fiscal calendar conflicts with or omits the statement's inline reporting period."
            )
        else:
            fact["fiscal_calendar_gap"] = "An applicable fiscal calendar disclosure could not be established."
        if policies is not None:
            year = fiscal_labels[end]
            if policies.gap:
                fact["applicable_notes_gap"] = policies.gap
            elif year in policies.qualified_years:
                fact["applicable_notes_gap"] = "A filing disclosure qualifies the revenue basis for this fiscal year."
            elif year not in policies.covered_years:
                fact["applicable_notes_gap"] = "The revenue disclosures do not establish coverage for this reporting period."
            elif "fiscal_calendar" not in fact["locators"]:
                fact["applicable_notes_gap"] = "The revenue disclosures could not be matched to a verified reporting period."
            elif "statement_issuer" not in fact["locators"]:
                fact["applicable_notes_gap"] = "The accounting policies could not be tied to the statement issuer."
            else:
                fact["applicable_notes"] = policies.notes
                if policies.comparison_notes_unverified:
                    fact["comparison_notes_unverified"] = True
                fact["unresolved_requirements"] = [requirement for requirement in fact["unresolved_requirements"]
                                                   if requirement != "applicable_notes"]
                if not fact["unresolved_requirements"]:
                    fact["status"] = "verified"
        facts.append(fact | {"comparative": end < cover_end})
    return facts


def _expanded_statement_issuer(
    document: StatementHTML, table: Table, company: str, ends: list[date],
) -> EvidenceText | None:
    if not company or table.heading is None:
        return None
    heading_position = table.heading.position
    previous_table = max(
        (entry.position for entry in document.visible_tables if entry.position < min(table.position, heading_position)),
        default=(0, 0),
    )
    candidates: list[tuple[str, EvidenceText]] = []
    for block in reversed([block for block in document.blocks if previous_table < block.position < heading_position]):
        if not COMPANY_CAPTION.fullmatch(block.text):
            break
        candidates.append((block.text, block))
    candidates.extend((block.text, block) for block in document.blocks
                      if heading_position < block.position < table.position and COMPANY_CAPTION.fullmatch(block.text))
    if table.caption and COMPANY_CAPTION.fullmatch(table.caption.text):
        candidates.append((table.caption.text, table.caption))

    # An audit opinion can identify an untitled issuer by naming the statement and every displayed year-end.
    audited_statement = re.compile(
        rf"\brelated {re.escape(table.heading.text)}\b[^.]*?\bfor each of the fiscal years ended "
        rf"(?P<dates>{DATE_HEADER.pattern}(?:, {DATE_HEADER.pattern})*,? and {DATE_HEADER.pattern})\b", re.I,
    )
    opinions = []
    blocks = document.blocks
    for report, addressee, opinion, block in zip(blocks, blocks[1:], blocks[2:], blocks[3:]):
        if (report.text.casefold() != AUDIT_REPORT_HEADING or not addressee.text.casefold().startswith("to the ")
                or not FINANCIAL_STATEMENT_OPINION.fullmatch(opinion.text)):
            continue
        if (name := AUDITED_ISSUER.match(block.text)) and (reference := audited_statement.search(block.text)):
            try:
                dates = [_displayed_date(match[0]) for match in DATE_HEADER.finditer(reference["dates"])]
            except UnsupportedLayout:
                continue
            if sorted(dates) == ends:
                opinions.append((name[1], block))
    if len(opinions) > 1 or len(candidates) > 1:
        return None
    if any(_company_words(name, statement=True) != _company_words(company) for name, _ in candidates + opinions):
        return None
    evidence = candidates or opinions
    return evidence[0][1] if evidence else None


def _delaware_company_variant(
    document: StatementHTML, supplied: str | None, company: str,
) -> EvidenceText | None:
    match = re.fullmatch(r"(.+?)\s+/DE/", supplied.strip(), re.I) if supplied else None
    if not match or _company_words(match[1]) != _company_words(company):
        return None
    states = document.cover_facts.get("dei:entityincorporationstatecountrycode", [])
    return states[0] if len(states) == 1 and states[0].text.casefold() in {"delaware", "de"} else None


def _matches_january_calendar(
    calendar: FiscalCalendarDisclosure, year: int, end: date, inline_start: str | None, displayed_weeks: int | None,
) -> bool:
    disclosed_end = calendar.period_ends.get(year)
    if disclosed_end is None:
        return False
    try:
        if _displayed_date(disclosed_end) != end:
            return False
    except UnsupportedLayout:
        return False
    prior_end = _nearest_weekday_year_end(end.year - 1, 1, 31, 5)
    weeks = calendar.weeks.get(year)
    return (
        end == _nearest_weekday_year_end(end.year, 1, 31, 5)
        and weeks in {52, 53} and end - prior_end == timedelta(weeks=weeks)
        and displayed_weeks in {None, weeks}
        and inline_start == (prior_end + timedelta(days=1)).isoformat()
    )


def _january_calendar_starts(
    periods: dict[date, GridCell], weeks: dict[int, int], weekday: int, diagnostics: list[dict[str, Any]],
) -> dict[date, date]:
    def last_weekday(year: int) -> date:
        january_end = date(year, 1, 31)
        return january_end - timedelta(days=(january_end.weekday() - weekday) % 7)

    starts = {}
    for end in periods:
        week_count = weeks.get(end.year)
        if week_count is None:
            continue
        prior_end = last_weekday(end.year - 1)
        if end == last_weekday(end.year) and end - prior_end == timedelta(weeks=week_count):
            starts[end] = prior_end + timedelta(days=1)
        else:
            diagnostics.append({
                "code": "unsupported_calendar", "fiscal_year": end.year,
                "message": "The displayed fiscal year-end or week count conflicts with the disclosed January calendar.",
            })
    return starts


def _fiscal_week_columns(
    rows: list[list[GridCell]], label: GridCell, current: date,
) -> tuple[GridCell, dict[date, GridCell], dict[date, int], dict[date, GridCell]]:
    prefixes = [cell for row in rows for cell in row if cell.cell.text.casefold() == "fiscal"]
    years = [cell for row in rows for cell in row if FISCAL_YEAR.fullmatch(cell.cell.text)]
    message = "The fiscal labels and disclosed week-based calendar do not resolve to unique periods."
    if (len(years) < 2 or len(prefixes) != len(years)
            or len({cell.row for cell in prefixes}) != 1 or len({cell.row for cell in years}) != 1
            or prefixes[0].row + 1 != years[0].row):
        raise UnsupportedLayout(message)
    periods, labels, date_prefixes = {}, {}, {}
    for index, (prefix, cell) in enumerate(zip(prefixes, years, strict=True)):
        year = int(cell.cell.text)
        end = _fiscal_week_year_end(year)
        if (prefix.columns != cell.columns or cell.columns.start < label.columns.stop
                or year != current.year - 1 - index or (index == 0 and end != current)):
            raise UnsupportedLayout(message)
        periods[end], labels[end], date_prefixes[end] = cell, year, prefix
    return prefixes[0], periods, labels, date_prefixes


def _fiscal_week_year_end(fiscal_year: int, weekday: int = 6) -> date:
    january_end = date(fiscal_year + 1, 1, 31)
    days_to_week_end = weekday - january_end.weekday()
    return january_end + timedelta(days=(days_to_week_end + 3) % 7 - 3)


def _disclosed_fiscal_year_columns(
    rows: list[list[GridCell]], label: GridCell, annual: GridCell, policy: StatementPolicies,
) -> tuple[dict[date, GridCell], dict[date, int]]:
    headers = [cell for cell in rows[annual.row - 1] if cell.cell.text and cell is not annual]
    message = "The displayed fiscal years do not match the disclosed fiscal calendar."
    if (annual.columns.stop > label.columns.stop or len(headers) < 2 or any(
        not FISCAL_YEAR.fullmatch(cell.cell.text) or cell.columns.start < label.columns.stop for cell in headers
    )):
        raise UnsupportedLayout(message)
    years = [int(cell.cell.text) for cell in headers]
    weekday = policy.year_end_weekday
    if (weekday is None or years != list(range(years[0], years[0] - len(years), -1))
            or any(year not in policy.period_ends for year in years)):
        raise UnsupportedLayout(message)
    ends = [_displayed_date(policy.period_ends[year]) for year in years]
    if any(end != _fiscal_week_year_end(year, weekday) for end, year in zip(ends, years, strict=True)):
        raise UnsupportedLayout("The disclosed fiscal year-end dates conflict with the filing's calendar rule.")
    return dict(zip(ends, headers, strict=True)), dict(zip(ends, years, strict=True))


def _transaction_in_period(disclosed: str | None, prior_end: date, current_end: date) -> bool:
    if disclosed is None:
        return False
    try:
        return prior_end < _displayed_date(disclosed) <= current_end
    except UnsupportedLayout:
        return False


def _check_revenue_columns[T](row: list[GridCell], label: GridCell, periods: dict[T, GridCell]) -> None:
    """Reject values without one visible period column before verifying any observations."""
    for cell in row:
        if cell is label or not cell.cell.text:
            continue
        if sum(set(cell.columns) <= set(header.columns) for header in periods.values()) != 1:
            raise UnsupportedLayout("A revenue cell cannot be associated with one displayed fiscal year column.")


def compare_original_revenue(
    facts: list[dict[str, Any]], years: list[int], weeks: dict[int, int], disclosures: list[dict[str, Any]],
    *, unresolved_notes: bool, provisional_ids: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    prior_year, current_year = years
    supported = {fact["reporting_period"]["fiscal_year"]: fact for fact in facts
                 if fact["status"] == "verified" or fact["fact_id"] in provisional_ids}
    prior, current = supported.get(prior_year), supported.get(current_year)
    comparison = legacy_comparison()
    if prior is None or current is None:
        return comparison

    comparison["fact_ids"] = [prior["fact_id"], current["fact_id"]]
    if disclosures:
        comparison.update(
            detail="The filing says reported consolidated revenue is not comparable across these fiscal years.",
            evidence=disclosures,
        )
        return comparison
    if unresolved_notes:
        comparison["detail"] = "The filing's applicable comparison disclosures could not be established."
        return comparison
    prior_end = date.fromisoformat(prior["reporting_period"]["end"])
    if (prior_year + 1 != current_year
            or current["reporting_period"]["start"] != (prior_end + timedelta(days=1)).isoformat()):
        comparison["detail"] = "The filing does not establish consecutive annual reporting periods."
        return comparison
    if prior["inline_xbrl"]["concept"].casefold() != current["inline_xbrl"]["concept"].casefold():
        comparison["detail"] = "The two revenue cells use different inline XBRL concepts. Their comparability is unresolved."
        return comparison

    caveats = ["Growth uses reported consolidated amounts, including any effects of exchange rates or acquisitions."]
    prior_weeks, current_weeks = weeks.get(prior_year), weeks.get(current_year)
    if prior_weeks is not None and current_weeks is not None and prior_weeks != current_weeks:
        caveats.append(f"FY{prior_year} spans {prior_weeks} weeks and FY{current_year} spans "
                       f"{current_weeks} weeks. Growth uses the fiscal years as reported.")
    comparison.update(
        status="compatible",
        basis="Consecutive annual consolidated revenue amounts from the same statement and reporting basis.",
        scope_caveats=caveats,
        unresolved_requirements=[],
    )
    return comparison


def _has_shared_retail_year_end(table: Table, annual: GridCell, label: GridCell) -> bool:
    return bool(
        label.cell.text.casefold() == "net sales" and SHARED_YEAR_HEADER.fullmatch(annual.cell.text)
        and table.preamble and SHARE_AND_PER_SHARE_UNITS.fullmatch(table.preamble.text)
    )


def _original_statement_scale(
    table: Table, headers: list[list[GridCell]], annual: GridCell, *,
    external_header: EvidenceText | None = None,
) -> tuple[int, dict[str, int]]:
    if fiscal_units := FISCAL_YEAR_UNITS.fullmatch(annual.cell.text):
        return SCALES[fiscal_units[1].casefold()], annual.locator(table)
    if table.separate_title:
        declaration = DATED_MONEY_HEADER.fullmatch(annual.cell.text)
        units = SHARED_MONEY_PREAMBLE.fullmatch(declaration[1]) if declaration else None
        locator = annual.locator(table)
    else:
        declaration = SHARED_YEAR_HEADER.fullmatch(annual.cell.text)
        unit_entries: list[tuple[EvidenceText, dict[str, int]]] = [
            (cell.cell, cell.locator(table)) for row in headers for cell in row
            if cell is not annual and MONEY_PREAMBLE.match(cell.cell.text)
        ]
        if table.preamble:
            unit_entries.append((table.preamble, {"table": table.number, **table.preamble.locator()}))
        if external_header is not None:
            unit_entries.extend((block, {"table": table.number, **block.locator()})
                                for block in table.nearby if block.position > external_header.position
                                and block is not table.preamble and MONEY_PREAMBLE.match(block.text))
        if declaration and (scale := declaration[1] or declaration[3]):
            if unit_entries or (declaration[1] and declaration[3]):
                raise UnsupportedLayout("Expected one visible consolidated statement scale.")
            return SCALES[scale.casefold()], annual.locator(table)
        unit, locator = _one(unit_entries, "Expected one visible consolidated statement scale.")
        units = (SHARED_MONEY_PREAMBLE.fullmatch(unit.text) or SHARE_AND_PER_SHARE_UNITS.fullmatch(unit.text)
                 or re.fullmatch(MONEY_DECLARATION, unit.text, re.I))
    if units is None:
        raise UnsupportedLayout("The visible statement currency or scale declaration is unsupported.")
    return SCALES[units[1].casefold()], locator


def _external_annual_header(table: Table) -> EvidenceText | None:
    assert table.heading is not None
    headers = [block for block in table.nearby if table.heading.position < block.position
               and EXTERNAL_YEAR_ENDS.fullmatch(block.text)]
    return _one(headers, "Expected one external annual date list.") if headers else None


def _external_year_columns(
    headers: list[list[GridCell]], label: GridCell, annual_header: EvidenceText,
) -> tuple[GridCell, dict[date, GridCell], dict[date, int], dict[date, GridCell]]:
    ends = [_displayed_date(match[0]) for match in DATE_HEADER.finditer(annual_header.text)]
    data_rows = [[cell for cell in row if cell.cell.text and cell.columns.start >= label.columns.stop]
                 for row in headers]
    columns = _one([row for row in data_rows if any(FISCAL_YEAR.fullmatch(cell.cell.text) for cell in row)],
                   "Expected one row of fiscal years for the external annual dates.")
    if len(columns) != len(ends) or not all(FISCAL_YEAR.fullmatch(cell.cell.text) for cell in columns):
        raise UnsupportedLayout("The external annual dates do not align with the fiscal year columns.")
    years = [int(cell.cell.text) for cell in columns]
    offsets = {end.year - year for end, year in zip(ends, years, strict=True)}
    if (not offsets <= {0, 1} or not all(newer - older == 1 for newer, older in zip(years, years[1:]))
            or not all((newer - older).days in {364, 365, 366, 371} for newer, older in zip(ends, ends[1:]))):
        raise UnsupportedLayout("The external annual dates conflict with the displayed fiscal years.")
    periods = dict(zip(ends, columns, strict=True))
    week_rows = [row for row in data_rows if any(DISPLAYED_WEEKS.fullmatch(cell.cell.text) for cell in row)]
    weeks = {}
    if week_rows:
        week_row = _one(week_rows, "Expected one row of week counts for the external annual dates.")
        if len(week_row) != len(columns):
            raise UnsupportedLayout("The displayed week counts do not align with the fiscal year columns.")
        for week_cell, column, end in zip(week_row, columns, ends, strict=True):
            if not DISPLAYED_WEEKS.fullmatch(week_cell.cell.text) or not set(week_cell.columns) <= set(column.columns):
                raise UnsupportedLayout("The displayed week counts do not align with the fiscal year columns.")
            weeks[end] = week_cell
    return columns[0], periods, dict(zip(ends, years, strict=True)), weeks


def _nearest_weekday_year_end(year: int, month: int, day: int, weekday: int) -> date:
    anchor = date(year, month, day)
    return anchor + timedelta(days=(weekday - anchor.weekday() + 3) % 7 - 3)


def _nearest_calendar_starts(periods: dict[date, GridCell], rule: re.Match[str]) -> dict[date, date]:
    weekdays = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
    weekday = weekdays.index(rule[1].casefold())
    month = DATE_MONTHS.get(rule[2].casefold())
    if month is None:
        return {}

    def year_end(year: int) -> date:
        return _nearest_weekday_year_end(year, month, int(rule[3]), weekday)

    try:
        if not all(end == year_end(end.year) for end in periods):
            return {}
        return {end: year_end(end.year - 1) + timedelta(days=1) for end in periods}
    except ValueError:
        return {}


def _titled_table_columns(rows: list[list[GridCell]]) -> tuple[GridCell, dict[date, GridCell]]:
    annual = _one([cell for row in rows for cell in row if DATED_MONEY_HEADER.fullmatch(cell.cell.text)],
                  "Expected one annual period and scale header.")
    header_cells = [cell for cell in rows[annual.row - 1] if cell is not annual and cell.cell.text]
    periods = {_displayed_date(cell.cell.text): cell for cell in header_cells}
    if len({end.year for end in periods}) != len(header_cells) or len(periods) < 2:
        raise UnsupportedLayout("The displayed fiscal year columns are ambiguous.")
    return annual, periods


def _combined_year_columns(
    rows: list[list[GridCell]], label: GridCell, combined: list[GridCell],
) -> tuple[GridCell, dict[date, GridCell]]:
    annual = _one(combined, "Expected one annual header containing a full year-end.")
    match = COMBINED_YEAR_HEADER.fullmatch(annual.cell.text)
    assert match is not None
    current = _displayed_date(match[1])
    row = [cell for cell in rows[annual.row - 1] if cell.cell.text and cell.columns.stop > label.columns.stop]
    if (not row or row[0] is not annual or annual.columns.start >= label.columns.stop
            or not all(FISCAL_YEAR.fullmatch(cell.cell.text) for cell in row[1:])):
        raise UnsupportedLayout("The full year-end does not identify the first revenue column unambiguously.")
    # The first cell also spans the label. Restrict the year to the data columns.
    first = replace(annual, columns=range(label.columns.stop, annual.columns.stop))
    periods = {current: first}
    for cell in row[1:]:
        end = _displayed_date(f"{match[2]} {match[3]}, {cell.cell.text}")
        if end in periods or end > current:
            raise UnsupportedLayout("The displayed fiscal year columns are ambiguous.")
        periods[end] = cell
    if len(periods) < 2:
        raise UnsupportedLayout("Expected comparative fiscal year columns beside the full year-end.")
    if any((FISCAL_YEAR.fullmatch(cell.cell.text) or SHARED_YEAR_HEADER.fullmatch(cell.cell.text))
           and cell.columns.stop > label.columns.stop
           for other in rows if other is not rows[annual.row - 1] for cell in other):
        raise UnsupportedLayout("More than one row displays fiscal years above the consolidated revenue.")
    return annual, periods


def _disclosed_calendar_columns(
    rows: list[list[GridCell]], label: GridCell, policy: StatementPolicies,
) -> tuple[GridCell, dict[date, GridCell], dict[date, date]]:
    headers = _one([
        populated for row in rows
        if (populated := [cell for cell in row if cell.cell.text and cell.columns.stop > label.columns.stop])
        and all(cell.columns.start >= label.columns.stop and FISCAL_YEAR.fullmatch(cell.cell.text)
                for cell in populated)
    ], "Expected one row of fiscal year labels.")
    if any(FISCAL_YEAR.fullmatch(cell.cell.text) and cell.columns.stop > label.columns.stop
           for row in rows for cell in row if cell.row != headers[0].row):
        raise UnsupportedLayout("More than one row displays fiscal years above the consolidated revenue.")
    anchor_month_day, weekday = policy.calendar_anchor, policy.year_end_weekday
    if anchor_month_day is None or weekday is None:
        raise UnsupportedLayout("The applicable fiscal-calendar disclosure could not be established.")

    def year_end(year: int) -> date:
        anchor = date(year, *anchor_month_day)
        offset = (weekday - anchor.weekday() + 3) % 7 - 3
        return anchor + timedelta(days=offset)

    periods: dict[date, GridCell] = {}
    starts: dict[date, date] = {}
    for header in headers:
        year = int(header.cell.text)
        end, start = year_end(year), year_end(year - 1) + timedelta(days=1)
        if end in periods or end.year != year:
            raise UnsupportedLayout("The displayed fiscal year columns are ambiguous.")
        if (end - start).days + 1 != 7 * policy.weeks.get(year, 0):
            raise UnsupportedLayout("The displayed years conflict with the disclosed fiscal calendar.")
        periods[end] = header
        starts[end] = start
    if len(periods) < 2:
        raise UnsupportedLayout("Expected comparative fiscal years in the consolidated statement.")
    return headers[0], periods, starts


def _shared_year_columns(
    rows: list[list[GridCell]], annual: GridCell, label: GridCell, *, shared_row: bool,
) -> dict[date, GridCell]:
    match = SHARED_YEAR_HEADER.fullmatch(annual.cell.text)
    assert match is not None
    if shared_row:
        headers = [cell for cell in rows[annual.row - 1]
                   if cell.cell.text and cell.columns.start >= label.columns.stop]
        if not all(FISCAL_YEAR.fullmatch(cell.cell.text) for cell in headers):
            raise UnsupportedLayout("Expected fiscal year columns beside the shared year-end.")
        if any(FISCAL_YEAR.fullmatch(cell.cell.text) and cell.columns.stop > label.columns.stop
               for row in rows if row is not rows[annual.row - 1] for cell in row):
            raise UnsupportedLayout("More than one row displays fiscal years above the consolidated revenue.")
    else:
        candidates = [
            [cell for cell in row if cell.cell.text and cell.columns.start in annual.columns]
            for row in rows[annual.row:]
        ]
        headers = _one([row for row in candidates if row and all(FISCAL_YEAR.fullmatch(cell.cell.text)
                                                                for cell in row)],
                       "Expected one row of fiscal years below the shared year-end.")
    periods = {_displayed_date(f"{match[2]}, {cell.cell.text}"): cell for cell in headers}
    if (len(periods) != len(headers) or len(periods) < 2
            or (not shared_row and not all(set(cell.columns) <= set(annual.columns) for cell in headers))):
        raise UnsupportedLayout("The displayed fiscal year columns are ambiguous.")
    return periods


def _normalized_company(name: str) -> str:
    return " ".join(re.sub(r"[,\.]", "", name).casefold().split())


def _company_words(name: str, *, statement: bool = False) -> str:
    name = _normalized_company(re.sub(r"(?<=\w)['’](?=\w)", "", name.replace("-", " "))).removesuffix("/")
    if statement:
        name = re.sub(r" and (?:its )?subsidiaries$", "", re.sub(r"^[0-9]+ ", "", name))
        name = re.sub(r" \d{4} annual report \d+$", "", name)
    name = re.sub(r"\bco$", "company", name.removeprefix("the "))
    return re.sub(r"\bcorp$", "corporation", name)


def _issuer_name(name: str) -> str:
    return re.sub(r" (?:corp(?:oration)?|inc(?:orporated)?)$", "", _company_words(name))


def _shared_source_requirements(source: dict[str, Any], company: str | None, cik: str, end: date) -> list[str]:
    unresolved = []
    if source["provenance"]["kind"] == "synthetic":
        unresolved.append("original_filing")
    if company and source["company"] is not None and _company_words(source["company"]) != _company_words(company):
        unresolved.append("supplied_company_conflict")
    if source["form"] not in (None, "10-K"):
        unresolved.append("supplied_form_conflict")
    if source["filing_date"] is not None and source["filing_date"] < end.isoformat():
        unresolved.append("supplied_filing_date_conflict")
    if source["source_url"] is not None:
        try:
            path = urlsplit(source["source_url"]).path
        except ValueError:
            path = ""
        match = re.fullmatch(r"(?:/Archives/edgar/data)?/(\d+)/(\d{18})/[^/]+", path)
        if (not match or (cik and match[1].lstrip("0") != cik.lstrip("0"))
                or (source["accession"] is not None and source["accession"].replace("-", "") != match[2])):
            unresolved.append("supplied_source_url_conflict")
    return unresolved
