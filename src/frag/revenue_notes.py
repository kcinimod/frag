"""Locate accounting-policy evidence for the reported consolidated revenue lookup."""

import re
from dataclasses import dataclass, field
from datetime import date
from fractions import Fraction
from typing import Any, Literal

from frag.income_html import (
    ACCOUNTING_POLICIES_HEADING, BASIS_NOTE_HEADING, EvidenceText, GridCell, StatementHTML, Table, TextBlock,
    UnsupportedLayout, original_span, table_grid,
)
from frag.revenue import MONTHS

NOTES_HEADING = "notes to consolidated financial statements"
NOTE_HEADING = re.compile(r"note\s+(\d+)(?:\s*[.\-–—:]\s*\w|$)", re.I)
LETTERED_NOTE = re.compile(r"(?i:note [A-Z]\s*[.:]\s*\w)|[A-Z]\.\s*[A-Z]{2}")
LETTERED_POLICY_TITLES = (
    r"basis of presentation and summary of accounting policies|summary of significant accounting policies"
)
LETTERED_POLICY = re.compile(rf"note A\s*[.:]\s*({LETTERED_POLICY_TITLES})", re.I)
LETTER_PREFIXED_POLICY = re.compile(r"A\.\s*Summary of Significant Accounting Policies", re.I)
NOTE_UNITS = re.compile(r"\(Dollar Amounts in Thousands Except Share and Per Share Amounts\)", re.I)
LETTERED_REVENUE_NOTE = re.compile(r"([B-Z])\.\s*Revenues", re.I)
FISCAL_YEAR_SUBSECTION = re.compile(r"Fiscal Year\s+-", re.I)
REVENUE_POLICY_CONFLICT = re.compile(
    r"\b(?:revenues?|net sales|merchandise sales) (?:includes? (?:collected )?sales taxes"
    r"|(?:is|are) (?:recognized|reported|recorded) (?:gross of|before deducting) "
    r"(?:sales taxes|(?:estimated (?:future )?)?returns)"
    r"|(?:is|are) recognized (?:when cash is received|on a cash basis))\b"
    r"|\bintercompany (?:transactions|accounts|balances|revenues)(?: and (?:transactions|accounts|balances))?"
    r" (?:are|have been) (?:retained|not eliminated)\b"
    r"|\b(?:sales taxes|intercompany sales)\b[^.!?]*\b(?:are|were) included in "
    r"(?:consolidated |reported |net )?(?:sales|revenues?)\b"
    r"|\b(?:gift|stored value) cards? revenue is recognized (?:at (?:issuance|the time of sale)"
    r"|when (?:the )?cards? (?:is|are) (?:sold|issued))\b", re.I,
)
NUMBERED_POLICY = re.compile(r"1\.\s*(?:Organization and )?Summary of Significant Accounting Policies", re.I)
CONSOLIDATION = re.compile(r"(?:principles|basis) of consolidation", re.I)
BASIS_OF_PRESENTATION = re.compile(r"Basis of Presentation", re.I)
REVENUE = re.compile(r"revenue(?: recognition)?", re.I)
CONSOLIDATED_ACCOUNTS = re.compile(r"\bconsolidated financial statements(?: of [^.]+)? include the accounts\b", re.I)
ELIMINATIONS = re.compile(
    r"(?:^|\. )intercompany (?:balances|accounts) and transactions"
    r"(?: between consolidated entities)? (?:are|have been) eliminated\b", re.I,
)
NET_REVENUE = re.compile(
    r"\b(?:revenue (?:also )?excludes[^.]*\btaxes|net of sales (?:and other )?taxes|taxes are excluded from revenues?"
    r"|revenues? (?:is|are) presented net of the taxes that are collected from [^.]+ "
    r"and remitted to governmental authorities)\b",
    re.I,
)
RECOGNITION = re.compile(r"\b(?:recogniz\w+|measured)\b", re.I)
REVENUE_TERMS = re.compile(r"\b(?:revenues?|net sales)\b", re.I)
BASIS_QUALIFICATION = re.compile(
    r"\b(?:restat\w*|recast\w*|different (?:accounting )?basis)\b", re.I,
)
UNRELIABLE_AMOUNT = re.compile(
    r"\b(?:pending correction|misstat\w*|until corrected|should not be (?:used|relied on)"
    r"|correction of an error)\b", re.I,
)
UNCHANGED_CONSOLIDATED_REVENUE = re.compile(
    r"\b(?:did not (?:affect|change)|had no effect on) (?:reported )?consolidated revenues?\b", re.I,
)
EXPLICIT_REVENUE_YEAR = re.compile(
    r"^(?:(?:reported )?(?:consolidated )?(?:revenues?|net sales) for (?:fiscal(?: year)? |FY\s*)(20\d{2})\s"
    r"(?:was|were|is|are)\b|for (?:fiscal(?: year)? |FY\s*)(20\d{2}), see the consolidated revenue\b)", re.I,
)
RECAST_ASSURANCE = re.compile(
    r"^(?:this (?=did not|had no effect)|(?:this|the) (?:recast|restatement|reclassification)\b)", re.I,
)
AMOUNT_REFERENCE = re.compile(r"^(?:(?:the|this|that) (?:amount|figure)|it)\b", re.I)
COMPARISON_QUALIFICATION = re.compile(
    r"\bconsolidated (?:revenues?|net sales)\b[^.!?]*\b"
    r"(?:not (?:directly )?comparable|cannot be (?:directly )?compared)\b", re.I,
)
REPORTED_NET_SALES_QUALIFICATION = re.compile(
    r"(?:^(?:(?:reported|total) )?net sales for fiscal(?: year)? (?:19|20)\d{2}\b"
    r"|\bconsolidated net sales\b)[^.!?]*\b"
    r"(?:not (?:directly )?comparable|cannot be (?:directly )?compared|different (?:accounting|reporting) bas(?:is|es))\b",
    re.I,
)
COMPARISON_FISCAL_YEAR = re.compile(r"\b(?:FY\s*|fiscal(?: year)?\s+)((?:19|20)\d{2})\b", re.I)
MANAGEMENT_DISCUSSION = re.compile(
    r"ITEM 7\s*[.\u2013\u2014-]\s*MANAGEMENT.S DISCUSSION AND ANALYSIS "
    r"OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS", re.I,
)
REPORTED_REVENUE_CHANGE = re.compile(
    r"(?:(?:Net sales|Revenue)[^\w\s]\s*)?(?:Consolidated )?(?:Net sales|Revenue) "
    r"(increased|decreased) \$([\d,]+(?:\.\d+)?) (thousand|million|billion), or "
    r"([\d,]+(?:\.\d+)?)%, to \$([\d,]+(?:\.\d+)?) (thousand|million|billion) "
    r"in (?:fiscal(?: year)? )?(\d{4}) compared to (?:fiscal(?: year)? )?(\d{4})\.\s+",
    re.I,
)
ACQUISITION_CONTRIBUTION = re.compile(
    r"The (increase|decrease) included (?:an? )?\d+(?:\.\d+)?% (?:increase|decrease) "
    r"related to (?:the )?[^.!?]+\bacquisitions?\b", re.I,
)
NUMBERED_BASIS = re.compile(r"1\.\s*Basis of Presentation", re.I)
NUMBERED_POLICIES = re.compile(r"2\.\s*Summary of Significant Accounting Policies", re.I)
NUMBERED_ACQUISITIONS = re.compile(r"(\d+)\.\s*Acquisitions", re.I)
NUMBERED_NOTE = re.compile(r"\d+\.\s*[A-Z]")
FISCAL_WEEK_COUNTS = re.compile(
    r"\b(fiscal 20\d{2}(?:(?:,\s*|\s+and\s+)(?:and\s+)?fiscal 20\d{2})*) "
    r"(?:was|were) (?:each |a )?(52|53)-week fiscal years?\b", re.I,
)
FISCAL_DATE = r"[A-Za-z]+ \d{1,2}, \d{4}"
DATED_FISCAL_YEAR = re.compile(
    rf"\bFiscal (\d{{4}}) ended ({FISCAL_DATE}), and consisted of (52|53) weeks\.", re.I,
)
DATED_FISCAL_PAIR = re.compile(
    rf"\bFiscal (\d{{4}}) and (\d{{4}}) ended ({FISCAL_DATE}), and ({FISCAL_DATE}), "
    r"respectively, and consisted of (52|53) weeks\.", re.I,
)
FISCAL_YEAR_END_RULE = re.compile(r"\bOur fiscal year ends on the (Saturday|Sunday) nearest January 31\.", re.I)
NEAREST_WEEKDAY_RULE = re.compile(
    r"\bfiscal year is a 52- or 53-week year that ends on the "
    r"(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday) "
    r"(?:closest to|nearest) ([A-Za-z]+) (\d{1,2})\.", re.I,
)
NEAREST_JANUARY_SATURDAY = re.compile(
    r"\bfiscal year ends on the Saturday nearest(?: to)? "
    r"(?:January 31|the last day of January of each year)\.", re.I,
)
LABELED_WEEK_PERIOD = re.compile(
    rf'the fiscal year ended ({FISCAL_DATE}) \("fiscal (20\d{{2}})"\) '
    r"(?:is|was) a (52|53)-week fiscal year", re.I,
)
ORDERED_FISCAL_PERIODS = re.compile(
    rf"the fiscal years ended ({FISCAL_DATE}(?:, {FISCAL_DATE})*,? and {FISCAL_DATE}) "
    r"are referred to as (fiscal 20\d{2}(?:, fiscal 20\d{2})*,? and fiscal 20\d{2}), respectively\. ",
    re.I,
)
LABELED_WEEK_COUNTS = re.compile(
    r"Fiscal (20\d{2}(?:(?:, | and )(?:and )?20\d{2})*) (?:was a|were each) (52|53)-week years?\.",
    re.I,
)
START_YEAR_CALENDAR = re.compile(
    r"Fiscal Year - (?P<issuer>.+?) \(the .+?Company.+?\) has its fiscal year end on the Saturday nearest January 31\. "
    r"All references in these consolidated financial statements to fiscal years are to "
    r"the calendar year in which the fiscal year begins\. (?P<periods>.+)\.", re.I,
)
START_YEAR_PERIOD = re.compile(rf"fiscal (20\d{{2}}) represents the (52|53)-week period ended ({FISCAL_DATE})", re.I)
CALENDAR_PERIOD_SEPARATOR = re.compile(r"(?<=\d{4}), (?:and )?(?=fiscal )", re.I)
NET_SALES_COVERAGE = re.compile(
    r"During fiscal years (20\d{2}(?:, 20\d{2})*,? and 20\d{2}), online revenues accounted for "
    r"(\d+(?:\.\d+)?%(?:, \d+(?:\.\d+)?%)*,? and \d+(?:\.\d+)?%), respectively, of the Company's net sales\.",
    re.I,
)


@dataclass
class StatementPolicies:
    notes: list[dict[str, Any]] = field(default_factory=list)
    weeks: dict[int, int] = field(default_factory=dict)
    qualified_years: set[int] = field(default_factory=set)
    comparison_notes: list[dict[str, Any]] = field(default_factory=list)
    caveats: list[str] | None = None
    issuer: str | None = None
    week_based_calendar: bool = False
    transaction_date: str | None = None
    period_ends: dict[int, str] = field(default_factory=dict)
    year_end_weekday: int | None = None
    calendar_anchor: tuple[int, int] | None = None


def statement_policy_notes(
    document: StatementHTML, lines: list[str], *, after: tuple[int, int],
    layout: Literal["week_based", "continuing_operations", "transportation"],
) -> StatementPolicies:
    blocks = [block for block in document.blocks if block.position > after]
    if layout == "week_based":
        return _week_based_policy(lines, blocks)
    if layout == "continuing_operations":
        return _continuing_operations_policy(lines, blocks)
    return _transportation_policy(lines, blocks)


def nearest_weekday_calendar(
    document: StatementHTML, lines: list[str], *, after: tuple[int, int],
) -> tuple[re.Match[str], dict[str, Any]] | None:
    blocks = [block for block in document.blocks if block.position > after]
    section = _policy_section(
        blocks, r"^note\s+1\s*\.\s*(?:basis of presentation and |summary of )significant accounting policies$",
    )
    index = _unique_heading(section, re.compile("fiscal year", re.I))
    if index is None:
        return None
    disclosure = section[index + 1]
    rule = NEAREST_WEEKDAY_RULE.search(disclosure.text)
    note = _note(lines, "fiscal-year", section[index], disclosure.end, number=1)
    return (rule, note) if rule and note else None


@dataclass(frozen=True)
class FiscalCalendarDisclosure:
    period_ends: dict[int, str] = field(default_factory=dict)
    weeks: dict[int, int] = field(default_factory=dict)
    locator: dict[str, dict[str, int]] | None = None


def nearest_january_saturday_disclosure(
    document: StatementHTML, lines: list[str], *, after: tuple[int, int], company: str,
) -> FiscalCalendarDisclosure | None:
    blocks = [block for block in document.blocks if block.position > after]
    section = _policy_section(
        blocks,
        rf"^(?:note [A-Z]\s*[.:]\s*(?:{LETTERED_POLICY_TITLES})|{LETTER_PREFIXED_POLICY.pattern})$",
        next_note=LETTERED_NOTE,
    )
    if not section:
        return None
    unresolved = FiscalCalendarDisclosure()
    candidates = [block for block in section if block.text.casefold().startswith("basis of presentation and fiscal year.")]
    candidates.extend(block for previous, block in zip(section, section[1:]) if previous.text.casefold() == "fiscal year")
    candidates.extend(block for block in section if FISCAL_YEAR_SUBSECTION.match(block.text))
    if len(candidates) != 1:
        return unresolved
    paragraph = candidates[0]
    if FISCAL_YEAR_SUBSECTION.match(paragraph.text):
        return _start_year_calendar(lines, paragraph, company)
    rules = list(NEAREST_JANUARY_SATURDAY.finditer(paragraph.text))
    if len(rules) != 1 or re.search(r"\bfiscal year ends\b", paragraph.text[:rules[0].start()], re.I):
        return unresolved
    text = paragraph.text[rules[0].end():].strip().translate(str.maketrans("“”", '""'))
    period_ends: dict[int, str] = {}
    weeks: dict[int, int] = {}
    if ordered := ORDERED_FISCAL_PERIODS.match(text):
        dates = re.findall(FISCAL_DATE, ordered[1])
        years = [int(year) for year in re.findall(r"20\d{2}", ordered[2])]
        if len(years) != len(dates) or len(set(years)) != len(years):
            return unresolved
        period_ends.update(zip(years, dates))
        for sentence in re.split(r"(?<=\.) ", text[ordered.end():]):
            match = LABELED_WEEK_COUNTS.fullmatch(sentence)
            if match is None:
                return unresolved
            for year in map(int, re.findall(r"20\d{2}", match[1])):
                if year in weeks:
                    return unresolved
                weeks[year] = int(match[2])
    else:
        # A following forecast does not describe a displayed historical observation.
        historical = re.sub(
            rf" Fiscal 20\d{{2}} will be a (?:52|53)-week fiscal year and will end {FISCAL_DATE}\.$",
            "", text, flags=re.I,
        )
        for clause in re.split(r"\. (?=The fiscal year)|, and (?=the fiscal year)", historical.removesuffix("."), flags=re.I):
            match = LABELED_WEEK_PERIOD.fullmatch(clause)
            if match is None or int(match[2]) in weeks:
                return unresolved
            year = int(match[2])
            period_ends[year] = match[1]
            weeks[year] = int(match[3])
    locator = _disclosure_locator(lines, paragraph, paragraph.end)
    return FiscalCalendarDisclosure(period_ends, weeks, locator) if locator else unresolved


def _start_year_calendar(lines: list[str], paragraph: TextBlock, company: str) -> FiscalCalendarDisclosure:
    rule = START_YEAR_CALENDAR.fullmatch(paragraph.text)
    if rule is None or _policy_issuer(rule["issuer"]) != _policy_issuer(company):
        return FiscalCalendarDisclosure()
    period_ends: dict[int, str] = {}
    weeks: dict[int, int] = {}
    for clause in CALENDAR_PERIOD_SEPARATOR.split(rule["periods"]):
        period = START_YEAR_PERIOD.fullmatch(clause)
        if period is None:
            return FiscalCalendarDisclosure()
        year, length, end = int(period[1]), int(period[2]), period[3]
        if year in weeks or int(end[-4:]) != year + 1:
            return FiscalCalendarDisclosure()
        period_ends[year], weeks[year] = end, length
    locator = _disclosure_locator(lines, paragraph, paragraph.end)
    return FiscalCalendarDisclosure(period_ends, weeks, locator) if locator else FiscalCalendarDisclosure()


def _policy_issuer(name: str) -> str:
    return " ".join(re.sub(r"[,.]", "", name.casefold()).split()).removeprefix("the ")


def _policy_section(
    blocks: list[TextBlock], heading: str, *, next_note: re.Pattern[str] = NOTE_HEADING,
) -> list[TextBlock]:
    matches = [i for i, block in enumerate(blocks) if re.match(heading, block.text, re.I)]
    if len(matches) != 1:
        return []
    return _policy_body(blocks, matches[0], next_note)


def _policy_body(blocks: list[TextBlock], heading: int, next_note: re.Pattern[str]) -> list[TextBlock]:
    start = heading + 1
    end = next((i for i in range(start, len(blocks))
                if next_note.match(blocks[i].text) or NUMBERED_NOTE.match(blocks[i].text)), len(blocks))
    return blocks[start:end]


@dataclass
class RevenuePolicyEvidence:
    notes: list[dict[str, Any]] = field(default_factory=list)
    covered_years: set[int] = field(default_factory=set)
    qualified_years: set[int] = field(default_factory=set)
    gap: str | None = None
    comparison_notes_unverified: bool = False


def numbered_retail_disclosures(
    document: StatementHTML, lines: list[str], *, after: tuple[int, int], company: str,
    explicit_fiscal_labels: bool = False,
) -> tuple[FiscalCalendarDisclosure, RevenuePolicyEvidence]:
    """Verify the numbered accounting policies and applicable retail fiscal calendar."""
    blocks = [block for block in document.blocks if block.position > after]
    policies = _retail_policy_heading(blocks, company)
    unresolved_calendar = FiscalCalendarDisclosure()
    if policies is None:
        return unresolved_calendar, RevenuePolicyEvidence(
            gap="Missing or ambiguous Note 2 for the issuer's consolidated financial statements.",
        )
    section = _numbered_note_body(blocks, policies)
    if explicit_fiscal_labels:
        calendar = _retail_calendar_table(document, lines, section)
        evidence = _explicit_net_sales_policies(document, lines, section, blocks[policies:], set(calendar.period_ends))
    else:
        calendar = _numbered_retail_calendar(lines, section)
        evidence = _numbered_retail_policies(lines, section, blocks[policies:], set(calendar.period_ends))
    if calendar.locator is not None:
        evidence.notes.insert(0, {
            "number": 2, "id": "note-2-fiscal-year", "title": "Fiscal Year", "locator": calendar.locator,
        })
    return calendar, evidence


def _retail_policy_heading(blocks: list[TextBlock], company: str) -> int | None:
    notes = _unique_heading(blocks, re.compile(NOTES_HEADING, re.I))
    policies = _unique_heading(blocks, NUMBERED_POLICIES)
    if (notes is None or notes == 0 or policies is None or policies <= notes
            or _policy_issuer(blocks[notes - 1].text) != _policy_issuer(company)):
        return None
    return policies


def january_31_retail_disclosures(
    document: StatementHTML, lines: list[str], *, after: tuple[int, int], company: str, ends: set[date],
) -> tuple[bool, RevenuePolicyEvidence]:
    blocks = [block for block in document.blocks if block.position > after]
    policies = _retail_policy_heading(blocks, company)
    if policies is None:
        return False, RevenuePolicyEvidence(
            gap="Missing or ambiguous Note 2 for the issuer's consolidated financial statements.",
        )
    section = _numbered_note_body(blocks, policies)
    topics = (
        ("fiscal-year", "Fiscal Year-End", (
            r"^The Company operates on a fiscal year ending January 31 of each year\. "
            r"All references to fiscal years of the Company refer to the fiscal years ended on January 31 in those years\. "
            rf"For example, the Company.s fiscal {max(ends).year} ended on January 31, {max(ends).year}\.$",
        )),
        ("consolidation", "Principles of Consolidation", (
            r"^The Consolidated Financial Statements include the accounts of the Company and all of its subsidiaries\. "
            r"All intercompany transactions and accounts have been eliminated in consolidation\.",
        )),
        ("accounting-estimates", "Use of Estimates", (
            r"^The preparation of financial statements, in conformity with accounting principles "
            r"generally accepted in the United States",
        )),
        ("revenue", "Revenue Recognition", (
            r"^Merchandise: .*recognized when control of the promised goods is transferred to the customer\."
            r".*Revenue does not include taxes assessed by governmental authorities"
            r".*Revenue is recognized net of estimated customer returns\.",
            r"^Subscription Fees: .*rental fee is recognized over the monthly period",
            r"^Gift Cards: .*until the card is redeemed by the customer, at which time the Company recognizes revenue"
            r".*Gift card breakage revenue is included in net sales",
        )),
        ("sales-returns", "Sales Return Reserve", (
            r"^The Company records a sales return reserve for estimated product returns",
        )),
        ("shipping", "Shipping and Handling Revenues and Costs", (
            r"^The Company includes shipping and handling revenues in net sales",
        )),
        ("currency", "Foreign Currency", (
            r"^The financial statements of the Company.s foreign operations are translated into U\.S\. dollars",
        )),
    )
    notes = []
    calendar_verified = False
    for topic, title, patterns in topics:
        heading = _unique_heading(section, re.compile(re.escape(title), re.I))
        if heading is None:
            return calendar_verified, RevenuePolicyEvidence(gap=f"Missing or ambiguous Note 2 disclosure for {title}.")
        paragraphs = section[heading + 1:heading + 1 + len(patterns)]
        if len(paragraphs) != len(patterns) or not all(
            re.search(pattern, block.text, re.I) for pattern, block in zip(patterns, paragraphs, strict=True)
        ):
            return calendar_verified, RevenuePolicyEvidence(
                gap=f"Note 2 does not establish the applicable policy for {title}.",
            )
        note = _note(lines, topic, section[heading], paragraphs[-1].end, number=2)
        if note is None:
            return calendar_verified, RevenuePolicyEvidence(gap=f"The Note 2 disclosure for {title} cannot be reopened.")
        notes.append(note)
        if topic == "fiscal-year":
            calendar_verified = all((end.month, end.day) == (1, 31) for end in ends)

    contracts = _unique_heading(blocks, re.compile(r"3\.\s*Revenue from Contracts with Customers", re.I))
    segments = _unique_heading(blocks, re.compile(r"17\.\s*Segment Reporting", re.I))
    if contracts is None or segments is None or not policies < contracts < segments:
        return calendar_verified, RevenuePolicyEvidence(gap="Missing or ambiguous contract revenue or segment disclosures.")
    contract_body = _numbered_note_body(blocks, contracts)
    segment_body = _numbered_note_body(blocks, segments)
    references = [block for block in contract_body
                  if re.match(r"See Note 17, .Segment Reporting,. for additional information", block.text, re.I)]
    liabilities = [block for block in contract_body
                   if re.match(r"Contract liabilities represent unearned revenue", block.text, re.I)]
    eliminations = [
        (block, match) for block in segment_body
        if (match := re.match(
            r"Eliminated from Wholesale segment net sales were intercompany sales of [^.;]+? "
            r"for fiscal (20\d{2}(?:, 20\d{2})*(?:,? and 20\d{2})?), respectively\.", block.text, re.I,
        ))
    ]
    if len(references) != 1 or len(liabilities) != 1:
        return calendar_verified, RevenuePolicyEvidence(gap="Note 3 does not establish contract revenue and its segment reference.")
    if len(eliminations) != 1:
        return calendar_verified, RevenuePolicyEvidence(gap="Note 17 does not establish intercompany net sales eliminations.")
    elimination, period_list = eliminations[0]
    contract_end = max(references[0], liabilities[0], key=lambda block: block.position).end
    supplement = _complete_notes(
        _note(lines, "contract-revenue", blocks[contracts], contract_end, number=3),
        _note(lines, "segment-reporting", elimination, elimination.end, number=17, title="Segment Reporting"),
    )
    if not supplement:
        return calendar_verified, RevenuePolicyEvidence(gap="The contract revenue or segment disclosures cannot be reopened.")
    policy_blocks = [*section, *contract_body, *segment_body]
    if any(REVENUE_POLICY_CONFLICT.search(block.text) for block in policy_blocks):
        return calendar_verified, RevenuePolicyEvidence(gap="The filing contains conflicting consolidation or revenue policies.")
    years = {end.year for end in ends}
    segment_years = {int(year) for year in re.findall(r"20\d{2}", period_list[1])}
    return calendar_verified, _retail_policy_coverage(
        [*notes, *supplement], policy_blocks, blocks[policies:], years & segment_years,
    )


def _numbered_retail_calendar(lines: list[str], section: list[TextBlock]) -> FiscalCalendarDisclosure:
    fiscal = _unique_heading(section, re.compile("Fiscal Year", re.I))
    unresolved = FiscalCalendarDisclosure()
    if fiscal is None:
        return unresolved
    heading, paragraph = section[fiscal:fiscal + 2]
    rule = re.match(
        r"Our fiscal year is a 52- or 53-week year that ends on the Saturday nearest(?: to)? January 31\. ",
        paragraph.text, re.I,
    )
    if rule is None:
        return unresolved
    statements = paragraph.text[rule.end():].translate(str.maketrans("“”", '""')).removeprefix("As used herein, ")
    historical = re.compile(rf'"Fiscal (20\d{{2}})" refers to the (52|53)-week period ended ({FISCAL_DATE})', re.I)
    forecast = re.compile(
        rf'"Fiscal (20\d{{2}})" refers to the (?:52|53)[ -]week period that will end on {FISCAL_DATE}', re.I,
    )
    period_ends: dict[int, str] = {}
    weeks: dict[int, int] = {}
    forecast_years: set[int] = set()
    for statement in statements.removesuffix(".").split(". "):
        if projection := forecast.fullmatch(statement):
            forecast_years.add(int(projection[1]))
            continue
        match = historical.fullmatch(statement)
        if match is None or int(match[1]) in weeks:
            return unresolved
        year = int(match[1])
        period_ends[year], weeks[year] = match[3], int(match[2])
    for year in forecast_years & period_ends.keys():
        del period_ends[year], weeks[year]
    locator = _disclosure_locator(lines, heading, paragraph.end)
    return FiscalCalendarDisclosure(period_ends, weeks, locator) if period_ends and locator else unresolved


def _numbered_retail_policies(
    lines: list[str], section: list[TextBlock], subsequent: list[TextBlock], years: set[int],
) -> RevenuePolicyEvidence:
    topics = (
        ("consolidation", "Principles of Consolidation",
         r"consolidated financial statements include the accounts of the Company and its wholly owned subsidiaries"
         r".*\bAll intercompany transactions and balances have been eliminated in consolidation\."),
        ("accounting-estimates", "Estimates", r"accounting principles generally accepted in the U\.S\. of America"),
        ("currency", "Foreign Currency Translation", r'U\.S\. dollars \([^)]*USD[^)]*\) \(the reporting currency\)'),
        ("credit-cards", "Co-Branded and Private Label Credit Cards",
         r"recognize revenue for this funding as we fulfill our performance obligations.*component of total net revenue"),
        ("loyalty", "Customer Loyalty Program",
         r"the portion of the sales revenue attributed to the reward points is deferred and recognized "
         r"when the reward is redeemed or when the points expire"),
        ("sales-returns", "Sales Return Reserve", r"revenue is recorded net of estimated and actual sales returns"),
        ("revenue", "Revenue Recognition",
         r"recognizes revenue pursuant to ASC 606\. Revenue is recorded for store sales upon the purchase of "
         r"merchandise by customers\..*customer receipt date of the merchandise\. Shipping and handling revenues "
         r"are included in total net revenue\. Sales tax collected from customers is excluded from revenue"),
    )
    notes = []
    policy_blocks: list[TextBlock] = []
    for topic, title, pattern in topics:
        index = _unique_heading(section, re.compile(re.escape(title), re.I))
        if index is None:
            return RevenuePolicyEvidence(gap=f"Missing or ambiguous Note 2 disclosure for {title}.")
        paragraphs = section[index + 1:index + ({"loyalty": 3, "revenue": 5}.get(topic, 2))]
        policy = " ".join(block.text for block in paragraphs)
        if not re.search(pattern, policy, re.I):
            return RevenuePolicyEvidence(gap=f"Note 2 does not establish the applicable policy for {title}.")
        if topic == "revenue" and not all(re.search(clause, policy, re.I) for clause in (
            r"royalty revenue .* component of total net revenue when earned and collection is probable",
            r"defers a portion of the sales revenue attributed to loyalty points and "
            r"recognizes revenue when the points are redeemed or expire",
            r"revenue associated with .+? is recognized as the services are performed\.",
        )):
            return RevenuePolicyEvidence(gap="Note 2 does not establish the consolidated revenue components.")
        note = _note(lines, topic, section[index], paragraphs[-1].end, number=2)
        if note is None:
            return RevenuePolicyEvidence(gap=f"The Note 2 disclosure for {title} cannot be reopened.")
        notes.append(note)
        policy_blocks.extend(paragraphs)
    if any(REVENUE_POLICY_CONFLICT.search(block.text) for block in section):
        return RevenuePolicyEvidence(gap="Note 2 contains conflicting consolidation or revenue policies.")
    return _retail_policy_coverage(notes, policy_blocks, subsequent, years)


def _retail_policy_coverage(
    notes: list[dict[str, Any]], policy_blocks: list[TextBlock], subsequent: list[TextBlock], years: set[int],
) -> RevenuePolicyEvidence:
    qualified = _revenue_basis_gaps(subsequent)
    if qualified is None:
        return RevenuePolicyEvidence(gap="A revenue basis qualification has ambiguous period coverage.")
    covered = years.copy()
    restriction = re.compile(
        r"\b(?:polic(?:y|ies)|disclosures?)\b[^.!?]*?\b"
        r"(?:(?:(?:only|exclusively) appl(?:ies|y)|appl(?:ies|y) (?:only|exclusively)"
        r"|(?:is|are) (?:(?:only|exclusively) applicable|applicable (?:only|exclusively)))"
        r"|(?P<excluded>(?:does|do) not apply|(?:is|are) not applicable)) (?:to|for) (?P<years>[^.?!]+)",
        re.I,
    )
    exclusive_coverage = re.compile(
        r"\bOnly (?P<years>[^.!?]+?) (?:is|are) covered by (?:the|this) "
        r"[^.!?]*?\b(?:polic(?:y|ies)|disclosures?)\b", re.I,
    )
    direct_coverage = re.compile(
        r"\b(?:shipping and handling revenues in net sales|sales return reserve for estimated product returns) "
        r"(?:only|exclusively) (?:for|in) (?P<years>[^.!?]+)", re.I,
    )
    year_list = r"(?:(?:fiscal(?: year)? |FY\s*)?(?:19|20)\d{2})"
    for block in policy_blocks:
        limits = [(match["years"], bool(match["excluded"])) for match in restriction.finditer(block.text)]
        limits.extend((match["years"], False) for match in exclusive_coverage.finditer(block.text))
        limits.extend((match["years"], False) for match in direct_coverage.finditer(block.text))
        for coverage, excluded in limits:
            if not re.fullmatch(rf"{year_list}(?:(?:, (?:and )?| and ){year_list})*", coverage, re.I):
                return RevenuePolicyEvidence(gap="A filing policy limits applicability without clear fiscal years.")
            limited_years = {int(year) for year in re.findall(r"(?<!\d)(?:19|20)\d{2}\b", coverage)}
            if excluded:
                covered.difference_update(limited_years)
            else:
                covered.intersection_update(limited_years)
    return RevenuePolicyEvidence(notes, covered, qualified, comparison_notes_unverified=True)


def _retail_calendar_table(
    document: StatementHTML, lines: list[str], section: list[TextBlock],
) -> FiscalCalendarDisclosure:
    fiscal = _unique_heading(section, re.compile("Fiscal Year", re.I))
    unresolved = FiscalCalendarDisclosure()
    if fiscal is None or fiscal + 2 >= len(section):
        return unresolved
    heading, paragraph, following = section[fiscal:fiscal + 3]
    rule = re.fullmatch(
        r"The Company.s fiscal year ends on the Saturday closest to January 31\. This typically results in a "
        r"fifty-two week year, but occasionally gives rise to an additional week, resulting in a fifty-three "
        r"week year, as was the case in Fiscal (20\d{2})\. Fiscal years are designated in the Consolidated "
        r"Financial Statements and notes by the calendar year in which the fiscal year commences\. "
        r"All references herein to the Company.s fiscal years are as follows:", paragraph.text, re.I,
    )
    if rule is None:
        return unresolved
    rows = [[cell.cell.text for cell in row] for row in _disclosure_table_rows(document, paragraph, following)]
    if not rows or [text.casefold() for text in rows[0]] != ["fiscal year", "year ended/ ending", "number of weeks"]:
        return unresolved
    period_ends: dict[int, str] = {}
    weeks: dict[int, int] = {}
    seen: set[int] = set()
    for row in rows[1:]:
        if len(row) != 3 or not (year_label := re.fullmatch(r"Fiscal (20\d{2})", row[0], re.I)):
            return unresolved
        year = int(year_label[1])
        if year in seen:
            return unresolved
        seen.add(year)
        if (not re.fullmatch(FISCAL_DATE, row[1]) or int(row[1][-4:]) != year + 1
                or row[2] not in {"52", "53"} or (year == int(rule[1]) and row[2] != "53")):
            continue
        period_ends[year], weeks[year] = row[1], int(row[2])
    locator = _disclosure_locator(lines, heading, following.position)
    return FiscalCalendarDisclosure(period_ends, weeks, locator) if period_ends and locator else unresolved


def _disclosure_table_rows(
    document: StatementHTML, introduction: TextBlock, following: TextBlock,
) -> list[list[GridCell]]:
    tables = [table for table in document.visible_tables
              if introduction.position < table.position < following.position]
    if len(tables) != 1:
        return []
    try:
        rows = [[cell for cell in row.cells if cell.cell.text] for row in table_grid(tables[0])]
    except UnsupportedLayout:
        return []
    return [row for row in rows if row]


def _contract_revenue_years(document: StatementHTML, body: list[TextBlock]) -> set[int]:
    caption = re.compile(
        r"recognized revenue associated with the Company.s gift card program and loyalty programs for "
        r"(Fiscal 20\d{2}(?:(?:, | and )(?:and )?Fiscal 20\d{2})*):", re.I,
    )
    introductions = [(block, following, match[1]) for block, following in zip(body, body[1:])
                     if (match := caption.search(block.text))]
    if len(introductions) != 1:
        return set()
    introduction, following, labels = introductions[0]
    rows = _disclosure_table_rows(document, introduction, following)
    if (len(rows) != 3 or not rows[1][0].cell.text.startswith("Revenue associated with gift card redemptions")
            or not rows[2][0].cell.text.startswith("Revenue associated with reward redemptions")):
        return set()
    years: dict[int, GridCell] = {}
    for cell in rows[0][1:]:
        if not (label := re.fullmatch(r"Fiscal (20\d{2})", cell.cell.text, re.I)) or int(label[1]) in years:
            return set()
        years[int(label[1])] = cell
    announced = {int(year) for year in re.findall(r"20\d{2}", labels)}
    return {
        year for year in announced & years.keys()
        if all(sum(
            bool(re.fullmatch(r"\d[\d,]*", value.cell.text)) and set(value.columns) <= set(years[year].columns)
            for value in row[1:]
        ) == 1 for row in rows[1:])
    }


def _explicit_net_sales_policies(
    document: StatementHTML, lines: list[str], section: list[TextBlock], subsequent: list[TextBlock], years: set[int],
) -> RevenuePolicyEvidence:
    net_sales = (
        r"All revenues are recognized in net sales in the Consolidated Statements of Operations "
        r"and Comprehensive Income \(Loss\)\."
    )
    revenue_note = _unique_heading(subsequent, re.compile(r"3\.\s*Revenue Recognition", re.I))
    segment_note = _unique_heading(subsequent, re.compile(r"17\.\s*Segment Reporting", re.I))
    if revenue_note is None or segment_note is None or segment_note <= revenue_note:
        return RevenuePolicyEvidence(gap="Missing or ambiguous numbered revenue or segment disclosures.")
    revenue_body = _numbered_note_body(subsequent, revenue_note)
    segment_body = _numbered_note_body(subsequent, segment_note)
    contract_years = _contract_revenue_years(document, revenue_body)
    if not contract_years:
        return RevenuePolicyEvidence(gap="Note 3 does not establish the periods covered by the contract revenue table.")
    topics = (
        (2, "consolidation", "Principles of Consolidation", section, 2, (
            r"Consolidated Financial Statements include historical financial statements of, and transactions applicable to, the Company",
            r"the Company has consolidated the operating results, assets and liabilities of these VIEs",
        )),
        (2, "accounting-estimates", "Use of Estimates", section, 1, (
            r"U\.S\. generally accepted accounting principles",
        )),
        (2, "currency", "Foreign Currency Translation and Transactions", section, 1, (
            r"translated into U\.S\. Dollars \(the Company.s reporting currency\)",
        )),
        (2, "revenue", "Revenue Recognition", section, 9, (
            r"recognizes revenue from product sales when control of the good is transferred",
            r"Revenue is recorded net of estimated returns",
            r"gift card breakage is recognized proportionally with gift card redemptions in net sales",
            r"as customers accumulate points, which remains until revenue is recognized at the earlier of redemption or expiration",
            r"recognizes revenue under wholesale arrangements when control passes",
            r"franchise and license arrangements, primarily royalties earned upon the sale of merchandise",
            r"does not include tax amounts collected from customers on behalf of third parties, including sales and indirect taxes, in net sales",
            net_sales,
        )),
        (3, "contract-liabilities", "Disaggregation of revenue", revenue_body, 6, (
            net_sales, r"For information regarding the disaggregation of revenue, refer to Note 17",
            r"recognized revenue associated with the Company.s gift card program and loyalty programs for",
        )),
    )
    notes = []
    for number, topic, title, body, count, patterns in topics:
        index = _unique_heading(body, re.compile(re.escape(title), re.I))
        if index is None or len(paragraphs := body[index + 1:index + 1 + count]) != count:
            return RevenuePolicyEvidence(gap=f"Missing or ambiguous Note {number} disclosure for {title}.")
        policy = " ".join(block.text for block in paragraphs)
        if not all(re.search(pattern, policy, re.I) for pattern in patterns):
            return RevenuePolicyEvidence(gap=f"Note {number} does not establish the applicable policy for {title}.")
        note = _note(lines, topic, body[index], paragraphs[-1].end, number=number)
        if note is None:
            return RevenuePolicyEvidence(gap=f"The Note {number} disclosure for {title} cannot be reopened.")
        notes.append(note)
    segment_policy = [block for block in segment_body if block.text.startswith("Net sales by segment")]
    if len(segment_policy) != 1 or not re.search(
        r"Net sales by segment are presented by attributing revenues on the basis of the segment that fulfills the order",
        segment_policy[0].text, re.I,
    ):
        return RevenuePolicyEvidence(gap="Note 17 does not establish the basis for the disaggregated net sales.")
    if not any("All intercompany revenues are eliminated in consolidation" in block.text for block in segment_body
               if block.position < segment_policy[0].position):
        return RevenuePolicyEvidence(gap="Note 17 does not establish the elimination of intercompany revenues.")
    segment = _note(lines, "segment-reporting", subsequent[segment_note], segment_policy[0].end, number=17)
    if segment is None:
        return RevenuePolicyEvidence(gap="The Note 17 segment reporting disclosure cannot be reopened.")
    notes.append(segment)
    policy_blocks = [*section, *revenue_body, *segment_body]
    if any(REVENUE_POLICY_CONFLICT.search(block.text) for block in policy_blocks):
        return RevenuePolicyEvidence(gap="The numbered notes contain conflicting consolidation or revenue policies.")
    return _retail_policy_coverage(notes, policy_blocks, subsequent, years & contract_years)


def lettered_revenue_policies(
    document: StatementHTML, lines: list[str], *, after: tuple[int, int], company: str,
) -> RevenuePolicyEvidence:
    blocks = [block for block in document.blocks if block.position > after]
    headings = [index for index, block in enumerate(blocks)
                if LETTERED_POLICY.fullmatch(block.text) or LETTER_PREFIXED_POLICY.fullmatch(block.text)]
    if not headings:
        return RevenuePolicyEvidence(gap="Missing Note A accounting policies.")
    if len(headings) != 1:
        return RevenuePolicyEvidence(gap="Ambiguous Note A accounting policies.")
    index = headings[0]
    title = blocks[index].text
    letter_prefixed = LETTER_PREFIXED_POLICY.fullmatch(title) is not None
    notes_index = index - 1
    if letter_prefixed and notes_index >= 0 and NOTE_UNITS.fullmatch(blocks[notes_index].text):
        notes_index -= 1
    if notes_index < 0 or blocks[notes_index].text.casefold() != NOTES_HEADING:
        return RevenuePolicyEvidence(gap="Note A is outside the consolidated financial statement notes.")
    section = _policy_body(blocks, index, LETTERED_NOTE)
    if letter_prefixed:
        evidence = _letter_prefixed_policies(section, blocks, index, company)
    elif title.casefold().endswith("basis of presentation and summary of accounting policies"):
        evidence = _separate_lettered_policies(section, company)
    else:
        evidence = _inline_lettered_policies(section, company)
    if isinstance(evidence, str):
        return RevenuePolicyEvidence(gap=evidence)
    if any(REVENUE_POLICY_CONFLICT.search(block.text) for block in section):
        return RevenuePolicyEvidence(gap="Note A contains conflicting consolidation or revenue policies.")
    group, years = evidence
    qualified = _revenue_basis_gaps(blocks[index:])
    if qualified is None:
        return RevenuePolicyEvidence(gap="A revenue basis qualification has ambiguous period coverage.")
    notes = _complete_notes(*(
        _note(lines, span.topic, span.start, span.end.end, number=None, title=f"Note {span.letter} · {span.title}")
        for span in group
    ))
    if not notes:
        return RevenuePolicyEvidence(gap="The applicable disclosure spans cannot be reopened.")
    return RevenuePolicyEvidence(notes, years, qualified, comparison_notes_unverified=letter_prefixed)


@dataclass(frozen=True)
class PolicySpan:
    topic: str
    title: str
    start: TextBlock
    end: TextBlock
    letter: str = "A"


def _letter_prefixed_policies(
    section: list[TextBlock], blocks: list[TextBlock], note_start: int, company: str,
) -> tuple[list[PolicySpan], set[int]] | str:
    fiscal = [block for block in section if FISCAL_YEAR_SUBSECTION.match(block.text)]
    consolidation = [block for block in section if block.text.casefold().startswith("principles of consolidation -")]
    estimates = [block for block in section if block.text.casefold().startswith("use of estimates -")]
    revenue = [i for i, block in enumerate(section) if block.text.casefold().startswith("revenue recognition -")]
    if any(len(matches) != 1 for matches in (consolidation, estimates, revenue)):
        return "Missing or ambiguous Note A consolidation, accounting, or revenue disclosure."
    scope = re.fullmatch(
        r"Principles of Consolidation - The consolidated financial statements include the accounts of "
        r"(.+?) and its wholly-owned subsidiary\. All intercompany accounts and transactions "
        r"have been eliminated in consolidation\.", consolidation[0].text, re.I,
    )
    if scope is None or _policy_issuer(scope[1]) != _policy_issuer(company):
        return "Note A conflicts with the issuer or consolidated reporting basis."
    if not re.match(
        r"Use of Estimates - The preparation of consolidated financial statements in conformity with accounting "
        r"principles generally accepted in the United States of America requires\b", estimates[0].text, re.I,
    ):
        return "Note A does not establish the U.S. GAAP basis of the consolidated financial statements."
    policy = section[revenue[0]]
    recognition = (
        "Retail store sales are recorded, net of expected returns, upon the purchase of merchandise",
        "Online sales are recorded, net of expected returns, when the merchandise is tendered for delivery",
        "Shipping fees charged to customers are included in revenue",
        "recognizes revenue from sales made under its layaway program upon delivery",
        "Revenue is not recorded when gift cards and gift certificates are sold, but rather when a card or certificate is redeemed",
        "Gift card and gift certificate breakage is recognized as revenue in proportion to the redemption pattern",
        "Sales tax collected from customers is excluded from revenue",
    )
    if not all(clause.casefold() in policy.text.casefold() for clause in recognition):
        return "Note A revenue recognition does not corroborate consolidated net sales."
    returns_block = section[revenue[0] + 1:revenue[0] + 2]
    rewards = section[revenue[0] + 2:revenue[0] + 3]
    if not returns_block or not returns_block[0].text.casefold().startswith(
        "the company establishes a liability for estimated merchandise returns,"
    ):
        return "Missing or unsupported Note A sales return disclosure."
    if not rewards or not re.search(
        r"\bReported revenue is net of both current period reward redemptions and accruals for estimated "
        r"future rewards earned under the .+? program\.", rewards[0].text, re.I,
    ):
        return "Missing or unsupported Note A rewards disclosure."
    revenue_notes = [(i, match[1].upper()) for i, block in enumerate(blocks[note_start + 1:], note_start + 1)
                     if (match := LETTERED_REVENUE_NOTE.fullmatch(block.text))]
    if len(revenue_notes) != 1:
        return "Missing or ambiguous consolidated revenues note."
    index, letter = revenue_notes[0]
    revenues_section = _policy_body(blocks, index, LETTERED_NOTE)
    if any(REVENUE_POLICY_CONFLICT.search(block.text) for block in revenues_section):
        return "The consolidated revenues note contains conflicting revenue policies."
    coverage = [(block, match) for block in revenues_section
                if (match := NET_SALES_COVERAGE.match(block.text))]
    if len(coverage) != 1:
        return "The consolidated revenues note does not establish fiscal-year coverage for net sales."
    coverage_block, coverage_match = coverage[0]
    years = [int(year) for year in re.findall(r"20\d{2}", coverage_match[1])]
    if len(set(years)) != len(years) or len(years) != coverage_match[2].count("%"):
        return "The consolidated revenues note has ambiguous fiscal-year coverage."
    return [
        *(PolicySpan("fiscal-year", "Fiscal year", block, block) for block in fiscal),
        PolicySpan("consolidation", "Principles of consolidation", consolidation[0], consolidation[0]),
        PolicySpan("accounting-estimates", "U.S. GAAP and accounting estimates", estimates[0], estimates[0]),
        PolicySpan("revenue", "Revenue recognition", policy, policy),
        PolicySpan("sales-returns", "Estimated sales returns", returns_block[0], returns_block[0]),
        PolicySpan("rewards", "Rewards redemptions and accruals", rewards[0], rewards[0]),
        PolicySpan("revenue-scope", "Consolidated net sales", blocks[index], coverage_block, letter=letter),
    ], set(years)


def _separate_lettered_policies(
    section: list[TextBlock], company: str,
) -> tuple[list[PolicySpan], set[int]] | str:
    topics = ("Basis of Presentation", "Revenue Recognition", "Deferred Gift Card Revenue", "Sales Return Reserve")
    matches = [[i for i, block in enumerate(section) if block.text.casefold() == title.casefold()]
               for title in topics]
    if any(len(indices) > 1 for indices in matches):
        return "Ambiguous Note A consolidation or revenue disclosures."
    if any(not indices or indices[0] + 1 >= len(section) for indices in matches):
        return "Missing Note A consolidation or revenue disclosure."
    basis, revenue, cards, returns = (indices[0] for indices in matches)
    if not (basis < revenue and revenue + 2 < cards and cards + 1 < returns):
        return "Note A revenue disclosures do not form a single consolidated policy."
    if not re.match(
        rf"The Consolidated Financial Statements and Notes thereto of {re.escape(company)} \(referred to as "
        r"[^)]+\) have been prepared in accordance with accounting principles generally accepted in the United States "
        r"of America \([^)]+\) and include the Consolidated Financial Statements of all of .+? subsidiaries, "
        r"all of which are wholly owned\. All of the Company's activities are conducted by .+? and are consolidated "
        r"in these Consolidated Financial Statements\. All intercompany transactions have been eliminated in consolidation\.",
        section[basis + 1].text, re.I,
    ):
        return "Note A conflicts with the issuer or consolidated reporting basis."
    sales = section[revenue + 2].text
    if (section[revenue + 1].text.casefold() != "net sales"
            or not re.match(r"Net sales consist primarily of merchandise sales, which are recorded net of a reserve "
                            r"for estimated returns, any discounts and sales taxes,", sales, re.I)
            or not re.search(r"\brecognized at the point of sale\b.*\bonline are recognized when the product has been shipped\b",
                             sales, re.I)):
        return "Note A revenue recognition does not corroborate consolidated net sales."
    if (not re.match(r"Proceeds from the sale of gift cards .* are deferred until the customers use the cards",
                     section[cards + 1].text, re.I)
            or not re.search(r"\bwhen estimating the amount of revenue to recognize\b", section[returns + 1].text, re.I)):
        return "Note A gift card or sales return disclosures do not corroborate consolidated net sales."
    breakage = [(block, match[1]) for block in section[cards + 2:returns]
                if (match := re.search(r"\bRevenue recognized from breakage was ([^.]+)\.$", block.text, re.I))]
    if len(breakage) != 1:
        return "Missing or ambiguous Note A gift card breakage disclosure."
    breakage_block, amounts = breakage[0]
    year_labels = re.findall(r"\$[\d,]+ million in fiscal (20\d{2})\b", amounts, re.I)
    if len(year_labels) != len(set(year_labels)):
        return "Ambiguous fiscal years in the Note A gift card breakage disclosure."
    years = set(map(int, year_labels))
    return [
        PolicySpan("consolidation", topics[0], section[basis], section[basis + 1]),
        PolicySpan("revenue", topics[1], section[revenue], section[revenue + 2]),
        PolicySpan("gift-cards", topics[2], section[cards], section[cards + 1]),
        PolicySpan("gift-card-breakage", "Gift card breakage", breakage_block, breakage_block),
        PolicySpan("sales-returns", topics[3], section[returns], section[returns + 1]),
    ], years


def _inline_lettered_policies(
    section: list[TextBlock], company: str,
) -> tuple[list[PolicySpan], set[int]] | str:
    basis = [block for block in section if block.text.casefold().startswith("basis of presentation")]
    estimates = [block for block in section if block.text.casefold().startswith("use of accounting estimates")]
    revenue = [i for i, block in enumerate(section) if block.text.casefold().startswith("revenue recognition")]
    if len(basis) > 1 or len(estimates) > 1 or len(revenue) > 1:
        return "Ambiguous Note A consolidation or revenue disclosures."
    if not basis or not estimates or not revenue or revenue[0] + 1 >= len(section):
        return "Missing Note A consolidation or revenue disclosure."
    if (not re.match(rf"Business\. {re.escape(company)} and its subsidiaries\b", section[0].text, re.I)
            or not re.match(r"Basis of presentation and fiscal year\. The consolidated financial statements include "
                            r"the accounts of the Company and its subsidiaries, all of which are wholly-owned\. "
                            r"Intercompany transactions and accounts have been eliminated\.", basis[0].text, re.I)):
        return "Note A conflicts with the issuer or consolidated reporting basis."
    if not re.match(
        r"Use of accounting estimates\. The preparation of consolidated financial statements in conformity "
        r"with Generally Accepted Accounting Principles in the United States of America \([^)]+\) requires\b",
        estimates[0].text, re.I,
    ):
        return "Note A does not establish the U.S. GAAP basis of the consolidated financial statements."
    policy, cards = section[revenue[0]:revenue[0] + 2]
    if not re.match(r"Revenue recognition\. The Company recognizes revenue at the point of sale, net of sales taxes "
                    r"collected and an allowance for estimated future returns\.", policy.text, re.I):
        return "Note A revenue recognition does not corroborate consolidated sales."
    if not re.match(r"Sales of stored value cards are deferred until they are redeemed for the purchase of Company "
                    r"merchandise\.", cards.text, re.I):
        return "Missing or unsupported Note A stored value card disclosure."
    coverage = re.search(r"Breakage was not material to the consolidated financial statements in fiscal "
                         r"((?:20\d{2}[, ]+)*(?:and )?20\d{2})\.$", cards.text, re.I)
    year_labels = re.findall(r"20\d{2}", coverage[1]) if coverage else []
    if len(year_labels) != len(set(year_labels)):
        return "Ambiguous fiscal years in the Note A stored value card disclosure."
    return [
        PolicySpan("consolidation", "Basis of presentation and fiscal year", basis[0], basis[0]),
        PolicySpan("accounting-estimates", "U.S. GAAP and accounting estimates", estimates[0], estimates[0]),
        PolicySpan("revenue", "Revenue recognition", policy, policy),
        PolicySpan("stored-value-cards", "Stored value cards", cards, cards),
    ], set(map(int, year_labels))


def _policy_excerpt(
    lines: list[str], section: list[TextBlock], topic: str, pattern: str, *, number: int = 1,
) -> dict[str, Any] | None:
    matches = [i for i, block in enumerate(section) if re.search(pattern, block.text, re.I)]
    if len(matches) != 1:
        return None
    index = matches[0]
    block = section[index]
    end = block.end
    if end is not None and index + 1 < len(section):
        following = section[index + 1].position
        # Include intervening whitespace when the next paragraph begins immediately after this one.
        if following > end and not original_span(lines, EvidenceText(end).locator(),
                                                  EvidenceText(following).locator()).strip():
            end = following
    return _note(lines, topic, block, end, number=number, title=topic.replace("-", " ").capitalize())


def _week_based_policy(lines: list[str], blocks: list[TextBlock]) -> StatementPolicies:
    policy = _policy_section(blocks, r"^1\.\s*summary of significant accounting policies$")
    calendar = [block.text for block in policy if re.search(
        r"^Our consolidated financial statements include our accounts and those of our subsidiaries\. "
        r"Intercompany balances and transactions are eliminated in consolidation\. "
        r"Our fiscal year is a 52- or 53-week period ending on the Sunday nearest to January 31\.", block.text, re.I,
    )]
    if len(calendar) != 1:
        return StatementPolicies()
    weeks = {}
    ambiguous_years = set()
    for years, duration in re.findall(
        r"(fiscal 20\d{2}(?: and fiscal 20\d{2})*) includes? (52|53) weeks", calendar[0], re.I,
    ):
        for year in map(int, re.findall(r"20\d{2}", years)):
            if year in weeks:
                ambiguous_years.add(year)
            weeks[year] = int(duration)
    weeks = {year: count for year, count in weeks.items() if year not in ambiguous_years}
    qualified = _revenue_basis_gaps(blocks)
    notes = _complete_notes(
        _policy_excerpt(lines, policy, "consolidation", r"^Our consolidated financial statements include our accounts"),
        _policy_excerpt(lines, policy, "revenue", r"^We recognize revenue, net of expected returns and sales tax,"),
    ) if qualified is not None else []
    return _transaction_policy(
        lines, blocks, StatementPolicies(notes=notes, weeks=weeks, qualified_years=qualified or set(),
                                        week_based_calendar=True),
        heading=r"^(\d+)\.\s*acquisitions$", topic="acquisition",
        pattern=(r"^The acquisition was accounted for .*? and (?P<business>[\w .,&'-]+?)[’']s results of operations "
                 r"have been consolidated .*? effective (?P<date>[A-Za-z]+ \d+, (?P<year>20\d{2}))\."),
        caveat="{business} results are included from the acquisition date in {year}.",
    )


def january_calendar_policy_notes(
    document: StatementHTML, lines: list[str], *, after: tuple[int, int],
) -> StatementPolicies:
    blocks = [block for block in document.blocks if block.position > after]
    section = _policy_section(blocks, r"^note 1\s*-\s*organization and summary of significant accounting policies$")
    calendar = _unique_heading(section, re.compile(r"Fiscal Year", re.I))
    scope = _unique_heading(section, CONSOLIDATION)
    revenue = _unique_heading(section, REVENUE)
    if calendar is None or scope is None or revenue is None:
        return StatementPolicies()
    calendar_text = section[calendar + 1].text
    rule = re.match(r"We operate on a 52- or 53-week year, ending on the last (Saturday|Sunday) in January\.",
                    calendar_text, re.I)
    issuer = re.fullmatch(
        r"Our consolidated financial statements include the accounts of (.+?) and our wholly-owned subsidiaries\. "
        r"All intercompany balances and transactions have been eliminated in consolidation\.", section[scope + 1].text, re.I,
    )
    qualified_years = _revenue_basis_gaps(blocks)
    if rule is None or issuer is None or qualified_years is None:
        return StatementPolicies()
    weeks: dict[int, int] = {}
    for years, count in re.findall(
        r"\bfiscal years? (20\d{2}(?:(?:,\s*|\s+)(?:and\s+)?20\d{2})*) "
        r"(?:were|are|was|is) (?:both |all |a )?(52|53)-week years?\b", calendar_text[rule.end():], re.I,
    ):
        for year in map(int, re.findall(r"20\d{2}", years)):
            if year in weeks:
                return StatementPolicies()
            weeks[year] = int(count)

    policy = section[revenue + 1]
    if re.search(r"recognition of revenue when, or as, we satisfy a performance obligation", policy.text, re.I):
        revenue_note = _note(lines, "revenue", section[revenue], policy.end)
    elif (policy.text.casefold() == "product revenue" and revenue + 2 < len(section)
          and re.match(r"We recognize revenue from product sales when persuasive evidence of an arrangement exists",
                       section[revenue + 2].text, re.I)):
        revenue_note = _note(lines, "revenue", section[revenue], section[revenue + 2].end)
    else:
        revenue_note = None
    notes = _complete_notes(
        _note(lines, "fiscal-year", section[calendar], section[calendar + 1].end),
        _note(lines, "consolidation", section[scope], section[scope + 1].end),
        revenue_note,
    )
    if notes:
        comparative = _policy_excerpt(
            lines, section, "comparative-presentation",
            r"^Certain prior fiscal year balances have been reclassified to conform to the current fiscal year presentation\.$",
        )
        if comparative:
            notes.insert(-1, comparative)
    return StatementPolicies(
        notes=notes,
        weeks=weeks, qualified_years=qualified_years, issuer=issuer[1],
        year_end_weekday=5 if rule[1].casefold() == "saturday" else 6,
    )


def fiscal_year_policy_notes(
    document: StatementHTML, lines: list[str], *, after: tuple[int, int],
) -> StatementPolicies:
    blocks = [block for block in document.blocks if block.position > after]
    policy = _policy_section(blocks, r"^1\.\s*summary of accounting policies$")
    calendar = [block for block in policy if re.match(r"Fiscal year\s*[-–—]", block.text, re.I)]
    scope = [match for block in policy if (match := re.match(
        r"Consolidation\s*[-–—] The consolidated financial statements include the balances of (.+?) "
        r"and its subsidiaries after elimination of intercompany balances and transactions\.", block.text, re.I,
    ))]
    if len(calendar) != 1:
        return StatementPolicies()
    rule = FISCAL_YEAR_END_RULE.findall(calendar[0].text)
    if len(rule) != 1:
        return StatementPolicies()
    weekday = 5 if rule[0].casefold() == "saturday" else 6
    periods = [(year, end, weeks) for year, end, weeks in DATED_FISCAL_YEAR.findall(calendar[0].text)]
    for year, prior_year, end, prior_end, weeks in DATED_FISCAL_PAIR.findall(calendar[0].text):
        periods.extend([(year, end, weeks), (prior_year, prior_end, weeks)])
    week_counts = {int(year): int(weeks) for year, _, weeks in periods}
    if len(week_counts) != len(periods):
        return StatementPolicies()
    ends = {int(year): end for year, end, _ in periods}
    qualified = _revenue_basis_gaps(blocks)
    notes: list[dict[str, Any]] = []
    revenue = _unique_heading(blocks, re.compile(r"(\d+)\.\s*Revenues", re.I))
    if qualified is not None and len(scope) == 1 and revenue is not None:
        heading = blocks[revenue]
        revenue_section = _numbered_note_body(blocks, revenue)
        overview = [block for block in revenue_section if re.match(
            r"Merchandise sales represent the vast majority of our revenues\..*\bother sources\b", block.text, re.I,
        )]
        recognition = [block for block in revenue_section if re.match(
            r"Merchandise sales\s*[-–—] .*\btotal revenues do not include sales tax\b.*\brecognized net of expected returns\b",
            block.text, re.I,
        )]
        if len(overview) == len(recognition) == 1 and overview[0].position < recognition[0].position:
            notes = _complete_notes(
                _policy_excerpt(lines, policy, "consolidation", r"^Consolidation\s*[-–—]"),
                _policy_excerpt(lines, policy, "fiscal-year", r"^Fiscal year\s*[-–—]"),
                _note(lines, "revenue", heading, recognition[0].end, number=int(heading.text.split(".")[0])),
            )
    return StatementPolicies(notes=notes, weeks=week_counts, qualified_years=qualified or set(),
                             issuer=scope[0][1] if len(scope) == 1 else None, period_ends=ends,
                             year_end_weekday=weekday)


def _continuing_operations_policy(lines: list[str], blocks: list[TextBlock]) -> StatementPolicies:
    policy = _policy_section(blocks, r"^note 1\. basis of presentation and summary of significant accounting policies$")
    discontinued = _policy_section(blocks, r"^note 2\. businesses held for sale and discontinued operations\b")
    qualified = _revenue_basis_gaps(blocks)
    separations = [match["issuer"] for block in policy if (match := re.search(
        r"^(?:On [A-Za-z]+ \d+, \d{4}(?: and [A-Za-z]+ \d+, \d{4})?, )"
        r"(?P<issuer>[^,]+), (?:now operating as [^,]+, )?completed the previously announced separation of .*?"
        r"excluded from both continuing operations and segment results for all periods presented", block.text, re.I,
    ))]
    if qualified is None or len(separations) != 1:
        return StatementPolicies()
    notes = _complete_notes(
        _policy_excerpt(lines, policy, "basis",
                        r"^We have reclassified certain prior-year amounts .*? tables are presented in U\.S\. dollars in millions"),
        _policy_excerpt(lines, policy, "separations",
                        r"have been excluded from both continuing operations and segment results for all periods presented"),
        _policy_excerpt(lines, policy, "consolidation",
                        r"^Consolidation\. Our financial statements consolidate all of our affiliates.*"
                        r"All intercompany balances and transactions have been eliminated"),
        _policy_excerpt(lines, policy, "equipment-revenue", r"^Revenue from the sale of equipment\. We recognize revenue"),
        _policy_excerpt(lines, policy, "services-revenue", r"^Revenue from the sale of services\..*We recognize revenue"),
        _policy_excerpt(lines, policy, "service-arrangements",
                        r"^We recognize revenue as we perform under the arrangements using the percentage of completion method"),
        _policy_excerpt(lines, policy, "insurance-revenue", r"^Insurance\..*Insurance revenue is comprised"),
        _policy_excerpt(lines, discontinued, "discontinued-operations",
                        r"^Discontinued operations primarily comprise .*reported as discontinued operations for all periods"
                        r" presented .*adjusted on a retrospective basis", number=2),
    )
    return StatementPolicies(notes=notes, qualified_years=qualified, issuer=separations[0], caveats=[
        "Both periods use the filing's continuing-operations basis after retrospective presentation of discontinued operations.",
    ])


def _transportation_policy(lines: list[str], blocks: list[TextBlock]) -> StatementPolicies:
    policy = _policy_section(blocks, r"^note 1\. summary of accounting policies$")
    revenue = _policy_section(blocks, r"^note 2\. revenue recognition$")
    qualified = _revenue_basis_gaps(blocks)
    notes = _complete_notes(
        _policy_excerpt(lines, policy, "consolidation", r"^The accompanying consolidated financial statements .*?"
                        r"include the accounts .*? consolidated subsidiaries .*?All intercompany balances and transactions"
                        r" have been eliminated"),
        _policy_excerpt(lines, revenue, "revenue", r"^We generally recognize revenue over time as we perform services", number=2),
        _policy_excerpt(lines, revenue, "forwarding-and-logistics", r"^For our freight forwarding contracts, .*?"
                        r"In our Logistics business .*?we recognize revenue", number=2),
    ) if qualified is not None else []
    return _transaction_policy(
        lines, blocks, StatementPolicies(notes=notes, qualified_years=qualified or set()),
        heading=r"^note (\d+)\. acquisitions & dispositions$", topic="divestiture",
        pattern=(r"^On (?P<date>[A-Za-z]+ \d+, (?P<year>20\d{2})), we completed the divestiture of "
                 r"(?P<business>[\w .,&'-]+?),"),
        caveat="Reported growth includes the effect of the {business} divestiture in {year}.",
    )


def _transaction_policy(
    lines: list[str], blocks: list[TextBlock], policy: StatementPolicies, *,
    heading: str, topic: str, pattern: str, caveat: str,
) -> StatementPolicies:
    section = _policy_section(blocks, heading)
    matches = [match for block in section if (match := re.search(pattern, block.text, re.I))]
    numbers = [match[1] for block in blocks if (match := re.match(heading, block.text, re.I))]
    if len(matches) == len(numbers) == 1:
        note = _policy_excerpt(lines, section, topic, pattern, number=int(numbers[0]))
        if note:
            policy.transaction_date = matches[0]["date"]
            policy.comparison_notes = [note]
            policy.caveats = [caveat.format(business=matches[0]["business"], year=matches[0]["year"])]
    return policy


def referenced_revenue_policy(
    document: StatementHTML, lines: list[str], *, after: tuple[int, int], number: int,
) -> StatementPolicies:
    blocks = [block for block in document.blocks if block.position > after]
    presentation = _policy_section(blocks, r"^note 1[.:\s-]+presentation$")
    revenue = _policy_section(blocks, rf"^note {number}[.:\s-]+revenue$")
    qualified = _revenue_basis_gaps(blocks)
    if len(presentation) < 2 or not revenue or qualified is None:
        return StatementPolicies()
    opening = presentation[0]
    text = f"{opening.text} {presentation[1].text}"
    if not re.search(r"our consolidated subsidiaries, and our consolidated VIEs", text, re.I):
        return StatementPolicies()
    comparative = re.search(
        r"reclassified certain prior year amounts in our consolidated financial statements to conform "
        r"to the current year presentation\.", text, re.I,
    )
    if not comparative or not re.match(r"The following tables disaggregate our revenue by major source", revenue[0].text, re.I):
        return StatementPolicies()
    notes = _complete_notes(
        _note(lines, "presentation", opening, presentation[1].end, title="Presentation and reclassifications"),
        _note(lines, "revenue", revenue[0], revenue[0].end, number=number, title="Revenue by source"),
    )
    return StatementPolicies(notes=notes, qualified_years=qualified, caveats=[])


def unnumbered_revenue_policy(
    document: StatementHTML, lines: list[str], *, after: tuple[int, int],
) -> StatementPolicies:
    blocks = [block for block in document.blocks if block.position > after]
    scope = _unique_heading(blocks, re.compile(r"consolidation", re.I))
    revenue = _unique_heading(blocks, re.compile(r"revenue recognition", re.I))
    qualified = _revenue_basis_gaps(blocks)
    if scope is None or revenue is None or not scope < revenue < len(blocks) - 2 or qualified is None:
        return StatementPolicies()
    scope_text = blocks[scope + 1].text
    sources, recognition = blocks[revenue + 1:revenue + 3]
    if (not CONSOLIDATED_ACCOUNTS.search(scope_text) or "equity method" not in scope_text.casefold()
            or not re.search(r"revenues consist of sales by .+? restaurants and fees from restaurants", sources.text, re.I)
            or not re.search(r"presented net of sales tax and other sales-related taxes", recognition.text, re.I)
            or not RECOGNITION.search(recognition.text)):
        return StatementPolicies()
    rounding = [block for block in blocks[scope + 2:revenue] if re.search(
        r"changed its rounding presentation to the nearest whole number in millions.+?applied to all prior year amounts",
        block.text, re.I,
    )]
    if len(rounding) != 1:
        return StatementPolicies()
    notes = _complete_notes(
        _note(lines, "consolidation-and-presentation", blocks[scope], rounding[0].end,
              number=None, title="Consolidation and rounding presentation"),
        _note(lines, "revenue", blocks[revenue], recognition.end, number=None),
    )
    return StatementPolicies(notes=notes, qualified_years=qualified, caveats=[])


def reporting_period_policy(
    document: StatementHTML, lines: list[str], *, after: tuple[int, int],
) -> StatementPolicies:
    blocks = [block for block in document.blocks if block.position > after]
    section = _policy_section(blocks, r"^2\s*\.?\s*summary of significant accounting policies$")
    scope = _unique_heading(section, CONSOLIDATION)
    calendar = _unique_heading(section, re.compile(r"reporting period", re.I))
    comparative = _unique_heading(section, re.compile(r"reclassifications", re.I))
    revenue = _unique_heading(section, REVENUE)
    if scope is None or calendar is None:
        return StatementPolicies()
    scope_text = section[scope + 1].text
    issuer = re.search(r"include the accounts of (.+?) and its majority-owned or controlled subsidiaries", scope_text, re.I)
    calendar_text = section[calendar + 1].text
    weekdays = set(re.findall(
        r"fiscal year ends on the (saturday|sunday) closest to september 30\b", calendar_text.casefold(),
    ))
    counts = re.findall(
        r"\bfiscal (20\d{2}(?:(?:,\s*(?:and\s+)?|\s+and\s+)20\d{2})*) "
        r"(?:was|were) (?:a |each )?(fifty-two|fifty-three|52|53)[ -]week years?\b", calendar_text, re.I,
    )
    if len(weekdays) != 1 or not counts:
        return StatementPolicies()
    weeks: dict[int, int] = {}
    for years, count in counts:
        duration = 52 if count.casefold() in {"52", "fifty-two"} else 53
        for year in map(int, re.findall(r"20\d{2}", years)):
            if weeks.setdefault(year, duration) != duration:
                return StatementPolicies()
    qualified = _revenue_basis_gaps(blocks)
    notes = []
    if (issuer and ELIMINATIONS.search(scope_text) and qualified is not None and comparative is not None
            and revenue is not None and re.search(
                r"reclassifications have been made in .+? financial statements and notes to conform",
                section[comparative + 1].text, re.I,
            )):
        notes = _complete_notes(
            _note(lines, "consolidation", section[scope], section[scope + 1].end, number=2),
            _note(lines, "fiscal-year", section[calendar], section[calendar + 1].end, number=2),
            _note(lines, "comparative-presentation", section[comparative], section[comparative + 1].end, number=2),
            _policy_excerpt(lines, section[revenue + 1:], "revenue",
                            r"Affiliate fees are recognized as the programming is provided", number=2),
        )
    return StatementPolicies(
        notes=notes, weeks=weeks, qualified_years=qualified or set(), issuer=issuer[1] if issuer else None,
        year_end_weekday=5 if "saturday" in weekdays else 6, calendar_anchor=(9, 30),
        caveats=[],
    )


def comparison_disclosures(
    document: StatementHTML, lines: list[str], *, after: tuple[int, int], years: set[int],
    match_pair: bool = False,
) -> list[dict[str, Any]]:
    """Locate explicit qualifications of comparability for the selected annual periods."""
    disclosures: list[dict[str, Any]] = []
    for block in document.blocks:
        if block.position <= after:
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", block.text):
            if not (COMPARISON_QUALIFICATION.search(sentence)
                    or (match_pair and REPORTED_NET_SALES_QUALIFICATION.search(sentence))):
                continue
            fiscal_years = COMPARISON_FISCAL_YEAR.findall(sentence) if match_pair else []
            mentioned_years = {int(year) for year in (fiscal_years or re.findall(r"\b(?:19|20)\d{2}\b", sentence))}
            if mentioned_years and years.isdisjoint(mentioned_years):
                continue
            if match_pair and len(mentioned_years) > 1 and not years <= mentioned_years:
                continue
            locator = _disclosure_locator(lines, block, block.end)
            if locator:
                disclosures.append({
                    "id": f"comparison_qualification_{len(disclosures) + 1}",
                    "interpretation": "The disclosure qualifies the comparability of reported consolidated revenue.",
                    "locator": locator,
                })
            break
    return disclosures


def reported_acquisition_comparison(
    document: StatementHTML, lines: list[str], years: list[int], amounts: tuple[Fraction, Fraction],
) -> list[dict[str, Any]]:
    """Reopen original acquisition attribution after matching the printed annual comparison."""
    prior, current = amounts
    if prior <= 0 or current == prior:
        return []
    blocks = document.blocks
    item = _unique_heading(blocks, MANAGEMENT_DISCUSSION)
    if item is None:
        return []
    body = _policy_body(blocks, item, re.compile(r"ITEM (?:7A|8)\s*[.\u2013\u2014-]", re.I))
    change = current - prior
    direction = "increased" if change > 0 else "decreased"
    scales = {"thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000}

    def matches_precision(printed: str, value: Fraction) -> bool:
        places = len(printed.partition(".")[2])
        return Fraction(printed.replace(",", "")) == Fraction(f"{value:.{places}f}")

    evidence = []
    for block in body:
        statement = REPORTED_REVENUE_CHANGE.match(block.text)
        if statement is None:
            continue
        movement, delta, delta_scale, percent, value, value_scale, latest, earlier = statement.groups()
        contribution = ACQUISITION_CONTRIBUTION.match(block.text[statement.end():])
        if (movement.casefold() != direction or [int(earlier), int(latest)] != years
                or contribution is None or contribution[1].casefold() != direction.removesuffix("d")
                or not matches_precision(delta, abs(change) / scales[delta_scale.casefold()])
                or not matches_precision(percent, abs(change) / prior * 100)
                or not matches_precision(value, current / scales[value_scale.casefold()])):
            continue
        if locator := _disclosure_locator(lines, block, block.end):
            evidence.append({"id": "reported_acquisition_contribution", "locator": locator})
    return evidence if len(evidence) == 1 else []


def retail_net_sales_comparison(
    document: StatementHTML, lines: list[str], years: list[int], weeks: dict[int, int],
    period_ends: dict[int, date], amounts: tuple[Fraction, Fraction],
) -> list[dict[str, Any]]:
    """Reopen Item 7's reported net sales change and discussion for an annual pair."""
    prior, current = years
    prior_amount, current_amount = amounts
    if not prior_amount:
        return []
    expected_percent = format((current_amount - prior_amount) / prior_amount * 100, ".1f")
    blocks = document.blocks
    item = _unique_heading(blocks, re.compile(
        r"ITEM 7\s*[-–—]\s*MANAGEMENT'S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS",
        re.I,
    ))
    if item is None:
        return []
    start = blocks[item].position
    body = _policy_body(blocks, item, re.compile(r"ITEM (?:7A|8)\s*[-–—]", re.I))
    heading = _unique_heading(body, re.compile(rf"Fiscal {current} Compared to Fiscal {prior}", re.I))
    if heading is None or heading + 1 >= len(body):
        return []
    title, discussion = body[heading:heading + 2]
    months = {number: name for name, number in MONTHS.items()}
    dates = {year: f"{months[end.month]} {end.day}, {end.year}" for year, end in period_ends.items()}
    # The earlier pair refers to its own 10-K, while Item 7 still tabulates its reported change here.
    referral = re.match(
        rf"A discussion of fiscal {prior} and year-over-year comparisons between fiscal {current} and fiscal {prior} "
        rf"can be found in PART II, ITEM 7, .*Annual Report on Form 10-K for the fiscal year ended {dates[current]}\b",
        discussion.text, re.I,
    )
    reported_prior = re.escape(f"${prior_amount / 1_000_000_000:.3f} billion")
    reported_current = re.escape(f"${current_amount / 1_000_000_000:.3f} billion")
    full_years = re.match(
        rf"Net sales for the {weeks[current]}-week fiscal year ended {dates[current]}, "
        rf"decreased {re.escape(expected_percent.removeprefix('-'))}% to {reported_current} "
        rf"from net sales of {reported_prior} "
        rf"for the {weeks[prior]}-week fiscal year ended {dates[prior]}\.", discussion.text, re.I,
    )
    if not (referral or (expected_percent.startswith("-") and full_years)):
        return []
    discussion_locator = _disclosure_locator(lines, title, discussion.end)
    changes = [
        locator for table in document.visible_tables if start < table.position < title.position
        if (locator := _retail_net_sales_change(lines, table, prior, current, expected_percent))
    ]
    if discussion_locator is None or len(changes) != 1:
        return []
    return [
        {"id": "year_to_year_net_sales", "locator": changes[0]},
        {"id": "year_to_year_discussion", "locator": discussion_locator},
    ]


def _retail_net_sales_change(
    lines: list[str], table: Table, prior: int, current: int, expected_percent: str,
) -> dict[str, Any] | None:
    if not table.complete or table.nested:
        return None
    try:
        rows = table_grid(table)
    except UnsupportedLayout:
        return None
    cells = [cell for row in rows for cell in row.cells if cell.cell.text]
    headings = [cell for cell in cells if cell.cell.text.casefold() == f"fiscal year {prior} to {current}"]
    if len(headings) != 1:
        return None
    heading = headings[0]
    increases = [cell for cell in cells if cell.row < heading.row and cell.cell.text == "Percentage Increase"
                 and set(heading.columns) <= set(cell.columns)]
    decreases = [cell for cell in cells if cell.row < heading.row and cell.cell.text == "(Decrease)"
                 and set(heading.columns) <= set(cell.columns)]
    labels = [cell for cell in cells if cell.row > heading.row and cell.cell.text.casefold() == "net sales"
              and cell.columns.start == 1]
    if len(increases) != 1 or len(decreases) != 1 or len(labels) != 1 or increases[0].row >= decreases[0].row:
        return None
    label = labels[0]
    amounts = [cell.cell.text for cell in rows[label.row - 1].cells if cell.cell.text
               and set(cell.columns) <= set(heading.columns)]
    displayed = f"({expected_percent[1:]})" if expected_percent.startswith("-") else expected_percent
    if amounts != [displayed, "%"] or label.row >= len(rows):
        return None
    next_row = rows[label.row].cells
    return _disclosure_locator(lines, increases[0].cell, next_row[0].cell.position if next_row else None)


def accounting_policy_notes(
    document: StatementHTML, lines: list[str], *, after: tuple[int, int], includes_fees: bool,
) -> list[dict[str, Any]]:
    # Use the body of the notes after the statement, bounded by the next numbered note.
    blocks = [block for block in document.blocks if block.position > after]
    sections = [i for i, block in enumerate(blocks[:-1])
                if block.text.casefold() == NOTES_HEADING
                and (NUMBERED_POLICY.fullmatch(blocks[i + 1].text)
                     or (re.match(r"note\s+1\b", blocks[i + 1].text, re.I)
                         and "policies" in blocks[i + 1].text.casefold()))]
    if len(sections) != 1:
        return []
    start = sections[0] + 2
    numbered = NUMBERED_POLICY.fullmatch(blocks[start - 1].text) is not None
    # A later disclosure may qualify the amounts or basis established by these policies.
    basis_gaps = _revenue_basis_gaps(blocks[start:])
    if basis_gaps is None or basis_gaps:
        return []
    end = next((i for i in range(start, len(blocks)) if NOTE_HEADING.match(blocks[i].text)
                or (numbered and NUMBERED_NOTE.match(blocks[i].text))), None)
    if end is None:
        return []
    policy = blocks[start:end]
    consolidation = _unique_heading(policy, BASIS_OF_PRESENTATION if numbered else CONSOLIDATION)
    revenue = _unique_heading(policy, REVENUE)
    if consolidation is None or revenue is None:
        return []
    return _accounting_policy_evidence(lines, policy[consolidation:], policy[revenue:], includes_fees=includes_fees)


def _accounting_policy_evidence(
    lines: list[str], scope: list[TextBlock], revenue: list[TextBlock], *, includes_fees: bool,
) -> list[dict[str, Any]]:
    """Check the original text at the discovered accounting policy headings."""
    if len(scope) < 2 or len(revenue) < 2:
        return []
    if not (CONSOLIDATED_ACCOUNTS.search(scope[1].text) and ELIMINATIONS.search(scope[1].text)):
        return []

    scope_end, revenue_end = 1, 1
    if includes_fees:
        scope_end, revenue_end = 2, 4
        if (len(scope) <= scope_end or len(revenue) <= revenue_end
                or revenue[1].text.casefold() != "net sales"
                or revenue[3].text.casefold() != "membership fee revenue"
                or "membership and other income" not in revenue[4].text.casefold()
                or "fiscal year ending" not in scope[scope_end].text.casefold()):
            return []
    revenue_policy = " ".join(block.text for block in revenue[1:revenue_end + 1])
    # A page footer and navigation link can interrupt one policy paragraph.
    page_break = revenue[revenue_end + 1:revenue_end + 4]
    if (not NET_REVENUE.search(revenue_policy) and len(page_break) == 3
            and page_break[0].text.isdecimal() and page_break[1].text.casefold() == "table of contents"
            and page_break[2].text[:1].islower()):
        revenue_policy += " " + page_break[2].text
        revenue_end += 3
    if not (NET_REVENUE.search(revenue_policy) and RECOGNITION.search(revenue_policy)):
        return []
    # A following policy heading provides a visible boundary for the consolidation text.
    if len(scope) > scope_end + 1 and scope[scope_end + 1].text.casefold() == "use of estimates":
        scope_end += 1
    evidence = [
        _note(lines, "consolidation", scope[0], scope[scope_end].end),
        _note(lines, "revenue", revenue[0], revenue[revenue_end].end),
    ]
    return [note for note in evidence if note is not None]


def dated_policy_notes(
    document: StatementHTML, lines: list[str], *, after: tuple[int, int], issuer: str,
) -> tuple[list[dict[str, Any]], dict[int, int], set[int]]:
    blocks = [block for block in document.blocks if block.position > after]
    basis = _unique_heading(blocks, BASIS_NOTE_HEADING)
    policies = _unique_heading(blocks, ACCOUNTING_POLICIES_HEADING)
    if basis is None or policies is None or basis >= policies:
        return [], {}, set()
    qualified_years = _revenue_basis_gaps(blocks[basis:])
    if qualified_years is None:
        return [], {}, set()
    scope = blocks[basis + 1].text
    accounts = re.search(r"\bour consolidated financial statements include the accounts of (.+?) and our\b",
                         scope, re.I)
    registered_name = " ".join(issuer.rstrip(".").casefold().split())
    short_name = re.sub(r"\s+(?:corporation|corp|incorporated|inc)$", "", registered_name)
    if (accounts is None or accounts[1].casefold() not in {registered_name, short_name}
            or not re.search(r"\bwe have eliminated intercompany accounts and transactions\b", scope, re.I)):
        return [], {}, set()
    weeks: dict[int, int] = {}
    for years, duration in re.findall(
        r"\b(20\d{2}(?: and 20\d{2})?) (?:was|were) (?:a )?(52|53)-week fiscal years?\b", scope, re.I,
    ):
        for year in re.findall(r"\d{4}", years):
            if int(year) in weeks:
                return [], {}, set()
            weeks[int(year)] = int(duration)
    policy = blocks[policies + 1:]
    revenue = _unique_heading(policy, REVENUE)
    if (revenue != 0 or len(policy) < 4
            or not re.search(r"\brecognize net product revenue\b.*\btransfer of control\b", policy[1].text, re.I)
            or not re.match(r"We measure revenue\b", policy[2].text, re.I)
            or not re.search(r"\bpayments to our customers through cooperative advertising programs\b",
                             policy[3].text, re.I)
            or not re.search(r"\breduction in revenue\b", policy[3].text, re.I)):
        return [], {}, set()
    evidence = [
        _note(lines, "consolidation", blocks[basis], blocks[policies].position),
        _note(lines, "revenue", policy[0], policy[3].end, number=2),
    ]
    return [note for note in evidence if note is not None], weeks, qualified_years


def cross_section_policy_notes(
    document: StatementHTML, lines: list[str], *, after: tuple[int, int], comparison_years: set[int],
) -> tuple[list[dict[str, Any]], list[str] | None, set[int]] | None:
    """Resolve split or cross-referenced notes. A missing caveat list leaves comparison unresolved."""
    blocks = [block for block in document.blocks if block.position > after]
    sections = [i for i, block in enumerate(blocks[:-1]) if block.text.casefold() == NOTES_HEADING
                and re.match(r"note 1\b", blocks[i + 1].text, re.I)]
    if not sections:
        return None
    if len(sections) != 1:
        return [], [], set()
    heading = sections[0] + 1
    split_title = blocks[heading].text.casefold() == "note 1"
    cross_referenced = re.fullmatch(
        r"note 1:\s*business and summary of significant accounting policies", blocks[heading].text, re.I,
    )
    if not split_title and not cross_referenced:
        return None
    qualified_years = _revenue_basis_gaps(blocks[heading:])
    if qualified_years is None:
        return [], [], set()
    end = next((i for i in range(heading + 1, len(blocks)) if NOTE_HEADING.match(blocks[i].text)), None)
    if end is None:
        return [], [], set()
    policy = blocks[heading + 1:end]
    if split_title:
        if not policy or policy[0].text.casefold() != "summary of significant accounting policies":
            return [], [], set()
        notes = _split_policy_note(lines, policy)
        return notes, [], qualified_years
    rest = blocks[end:]
    notes = _cross_referenced_revenue_notes(lines, policy, rest)
    if not notes:
        return [], [], qualified_years
    refranchising = _refranchising_note(lines, rest, comparison_years)
    if refranchising is None:
        return notes, None, qualified_years
    return [*notes, refranchising], ["Reported net operating revenues reflect bottling refranchising."], qualified_years


def _split_policy_note(lines: list[str], policy: list[TextBlock]) -> list[dict[str, Any]]:
    basis = _unique_heading(policy, BASIS_OF_PRESENTATION)
    revenue = _unique_heading(policy, REVENUE)
    if basis is None or revenue is None or revenue + 2 >= len(policy):
        return []
    scope, recognition, promotions = policy[basis + 1], policy[revenue + 1], policy[revenue + 2]
    contradictory_promotions = any(re.search(
        r"sales are recorded (?:gross of|without deducting) trade promotion spending", block.text, re.I,
    ) for block in policy)
    if not (
        re.search(r"consolidated financial statements include the company and its controlled subsidiaries", scope.text, re.I)
        and re.search(r"intercompany transactions are eliminated", scope.text, re.I)
        and re.search(r"revenue is recognized .* when .* transfer\b", recognition.text, re.I)
        and NET_REVENUE.search(recognition.text)
        and re.search(r"sales are recorded net of trade promotion spending", promotions.text, re.I)
        and not contradictory_promotions
    ):
        return []
    return _complete_notes(
        _note(lines, "consolidation", policy[basis], scope.end),
        _note(lines, "revenue", policy[revenue], promotions.end),
    )


def _cross_referenced_revenue_notes(
    lines: list[str], policy: list[TextBlock], rest: list[TextBlock],
) -> list[dict[str, Any]]:
    consolidation = _unique_heading(policy, CONSOLIDATION)
    recognition = _unique_heading(policy, REVENUE)
    if consolidation is None or recognition is None or consolidation >= recognition:
        return []
    scope = policy[consolidation + 1:recognition]
    primary_beneficiary = [block for block in scope if re.search(
        r"for which we were determined to be the primary beneficiary\. As a result, we have consolidated", block.text, re.I,
    )]
    eliminations = [block for block in scope if re.search(
        r"we eliminate from our financial results all significant intercompany transactions", block.text, re.I,
    )]
    reference = re.search(r"\bRefer to Note (\d+)\.", policy[recognition + 1].text, re.I)
    if len(primary_beneficiary) != 1 or len(eliminations) != 1 or reference is None:
        return []
    revenue_number = int(reference[1])
    revenue = _unique_heading(rest, re.compile(rf"note {revenue_number}:\s*net operating revenues", re.I))
    if revenue is None:
        return []
    revenue_end = next((i for i in range(revenue + 1, len(rest)) if NOTE_HEADING.match(rest[i].text)), len(rest))
    policies = [block for block in rest[revenue + 1:revenue_end] if re.match(
        r"Revenue is recognized when performance obligations .* are satisfied\.", block.text, re.I,
    ) and re.search(r"upon transfer of control .* revenue is recognized", block.text, re.I)]
    if len(policies) != 1:
        return []
    scope_end = max(primary_beneficiary[0], eliminations[0], key=lambda block: block.position).end
    return _complete_notes(
        _note(lines, "consolidation", policy[consolidation], scope_end),
        _note(lines, "revenue", rest[revenue], policies[0].end, number=revenue_number),
    )


def _refranchising_note(
    lines: list[str], notes: list[TextBlock], years: set[int],
) -> dict[str, Any] | None:
    heading = _unique_heading(notes, re.compile(r"NOTE 2:\s*ACQUISITIONS AND DIVESTITURES", re.I))
    if heading is None:
        return None
    end = next((i for i in range(heading + 1, len(notes)) if NOTE_HEADING.match(notes[i].text)), len(notes))
    disclosures = [
        (block, {int(year) for year in re.findall(r"\b(?:19|20)\d{2}\b", block.text)})
        for block in notes[heading + 1:end]
        if re.search(r"\bcompany (?:refranchised|completed refranchising of) its bottling operations\b",
                     block.text, re.I)
    ]
    if not any(max(years) in mentioned for _, mentioned in disclosures):
        return None
    divestitures = [block for block, mentioned in disclosures if years & mentioned]
    return _note(lines, "refranchising", divestitures[0], divestitures[-1].end, number=2,
                 title="Bottling refranchising")


def _complete_notes(*notes: dict[str, Any] | None) -> list[dict[str, Any]]:
    evidence = [note for note in notes if note is not None]
    return evidence if len(evidence) == len(notes) else []


def numbered_policy_notes(
    document: StatementHTML, lines: list[str], *, after: tuple[int, int],
) -> tuple[list[dict[str, Any]], dict[int, int], set[int]]:
    blocks = [block for block in document.blocks if block.position > after]
    basis = _unique_heading(blocks, NUMBERED_BASIS)
    policies = _unique_heading(blocks, NUMBERED_POLICIES)
    if basis is None or basis == 0 or policies is None or basis >= policies:
        return [], {}, set()
    qualified_years = _revenue_basis_gaps(blocks[basis:])
    scope = blocks[basis + 1].text
    if (qualified_years is None or blocks[basis - 1].text.casefold() != NOTES_HEADING
            or not re.search(r"consolidated financial statements include our accounts and those of our subsidiaries",
                             scope, re.I)
            or not re.search(r"\ball intercompany accounts and transactions have been eliminated\b", scope, re.I)):
        return [], {}, set()
    weeks: dict[int, int] = {}
    for years, duration in FISCAL_WEEK_COUNTS.findall(scope):
        for year in re.findall(r"20\d{2}", years):
            if int(year) in weeks:
                return [], {}, set()
            weeks[int(year)] = int(duration)

    policy = _numbered_note_body(blocks, policies)
    recognition = [
        (heading, paragraph) for heading, paragraph in zip(policy, policy[1:])
        if re.match(r"\([a-z]\)\s*Revenue Recognition\b", heading.text, re.I)
        and re.match(r"We recognize revenue upon transfer of control\b.*\bconsideration we expect to receive",
                     paragraph.text, re.I)
    ]
    if len(recognition) != 1:
        return [], {}, set()
    heading, paragraph = recognition[0]
    evidence = [
        _note(lines, "consolidation", blocks[basis], blocks[policies].position),
        _note(lines, "revenue", heading, paragraph.end, number=2),
    ]
    return [note for note in evidence if note is not None], weeks, qualified_years


def acquisition_revenue_notes(
    document: StatementHTML, lines: list[str], *, after: tuple[int, int], year: int,
) -> tuple[list[dict[str, Any]], list[str]] | None:
    """Gather acquisition evidence or report that relevant disclosures could not be resolved."""
    blocks = [block for block in document.blocks if block.position > after]
    headings = [(index, match) for index, block in enumerate(blocks)
                if (match := NUMBERED_ACQUISITIONS.fullmatch(block.text))]
    if not headings:
        return [], []
    if len(headings) != 1:
        return None
    acquisition, heading = headings[0]
    number = int(heading[1])
    evidence = []
    caveats = []
    relevant = False
    for block in _numbered_note_body(blocks, acquisition):
        if str(year) in block.text and re.search(r"\b(?:revenue|pro forma financial information)\b", block.text, re.I):
            relevant = True
        contribution = re.fullmatch(
            rf"Our Consolidated Statements of Operations for fiscal {year} includes? revenue of .+?"
            r" attributable to ([\w][\w .,&'-]*?) since the date of acquisition\.", block.text, re.I,
        )
        if contribution:
            note = _note(lines, "acquisition-revenue", block, block.end, number=number)
            if note:
                evidence.append(dict(note, title="Acquisition revenue in the consolidated statement"))
                caveats.append(f"FY{year} includes {contribution[1]} revenue from the acquisition date.")
        elif re.search(r"\bunaudited pro forma financial information\b.*\bas though the acquisition\b",
                       block.text, re.I) and re.search(
            rf"\bpro forma financial information for fiscal {year}\b", block.text, re.I,
        ):
            note = _note(lines, "pro-forma-revenue", block, block.end, number=number)
            if note:
                evidence.append(dict(note, title="Supplemental pro forma reporting basis"))
    if {note["id"] for note in evidence} == {
        f"note-{number}-acquisition-revenue", f"note-{number}-pro-forma-revenue",
    } and len(evidence) == 2:
        return evidence, [
            *caveats, f"Supplemental pro forma results use the combination period described in Note {number}.",
        ]
    return None if relevant else ([], [])


def _numbered_note_body(blocks: list[TextBlock], heading: int) -> list[TextBlock]:
    end = next((index for index in range(heading + 1, len(blocks)) if NUMBERED_NOTE.match(blocks[index].text)),
               len(blocks))
    return blocks[heading + 1:end]


def _revenue_basis_gaps(blocks: list[TextBlock]) -> set[int] | None:
    """Return explicitly qualified years, or None for a qualification of unclear scope."""
    qualified_years: set[int] = set()
    for block in blocks:
        sentences = re.split(r"(?<=[.!?])\s+", block.text)
        for sentence, following in zip(sentences, [*sentences[1:], ""], strict=True):
            if not REVENUE_TERMS.search(sentence):
                continue
            unreliable = UNRELIABLE_AMOUNT.search(sentence) or (
                AMOUNT_REFERENCE.match(following) and UNRELIABLE_AMOUNT.search(following)
            )
            qualified = BASIS_QUALIFICATION.search(sentence)
            assurance = UNCHANGED_CONSOLIDATED_REVENUE.search(sentence) or (
                RECAST_ASSURANCE.match(following) and UNCHANGED_CONSOLIDATED_REVENUE.search(following)
            )
            if unreliable or (qualified and not assurance):
                year = EXPLICIT_REVENUE_YEAR.match(sentence)
                if year is None:
                    return None
                qualified_years.add(int(year[1] or year[2]))
    return qualified_years


def _unique_heading(blocks: list[TextBlock], pattern: re.Pattern[str]) -> int | None:
    matches = [i for i, block in enumerate(blocks[:-1]) if pattern.fullmatch(block.text)]
    return matches[0] if len(matches) == 1 else None


def _note(
    lines: list[str], topic: str, start: TextBlock, end: tuple[int, int] | None, *,
    number: int | None = 1, title: str | None = None,
) -> dict[str, Any] | None:
    locator = _disclosure_locator(lines, start, end)
    if locator is None:
        return None
    prefix = "note" if number is None else f"note-{number}"
    return {"number": number, "id": f"{prefix}-{topic}", "title": title or start.text, "locator": locator}


def _disclosure_locator(
    lines: list[str], start: EvidenceText, end: tuple[int, int] | None,
) -> dict[str, Any] | None:
    if end is None:
        return None
    locator = {"start": start.locator(), "end_exclusive": EvidenceText(end).locator()}
    try:
        original_span(lines, locator["start"], locator["end_exclusive"])
    except ValueError:
        return None
    return locator
