"""Offline table and row selection for reported consolidated revenue."""

from dataclasses import asdict, dataclass, replace
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
import re
from typing import Any

from frag.annual_periods import interpret_periods
from frag.dated_revenue import (
    ADJACENT_STATEMENT_PERIODS, COMPANY_CAPTION, CONTRACT_REVENUE_CONCEPTS, SHARED_REVENUE_LABELS, TOTAL_REVENUE_NOTE,
    compare_original_revenue, displayed_money_scale, inspect_original_revenue, is_monetary_caption,
    original_statement_periods,
)
from frag.income_html import (
    Cell, EvidenceText, GridCell, GridRow, StatementHTML, Table, UnsupportedLayout,
    is_statement_heading, table_grid,
)
from frag.filing_claims import Model
from frag.revenue import CURRENCY_MARKERS, _normalize
from frag.revenue_notes import comparison_disclosures, retail_net_sales_comparison

REVENUE_LABELS = SHARED_REVENUE_LABELS | {"net revenue", "net revenues", "net sales"}
OPERATING_REVENUE_TOTAL = re.compile(r"total operating revenues?")
COMPONENT_LABEL = re.compile(r"\b(?:subtotals?|segments?|divisions?)\b", re.I)
REVENUE_WORD = re.compile(r"\b(?:sales|revenues?)\b")
STATEMENT_CONTEXT = re.compile(
    r"^(?:\((?:in|dollars in|amounts in)\s|(?:for the )?(?:fiscal )?years? ended\b)"
    r"|\b(?:inc\.?|corp\.?|corporation|company)(?: and (?:subsidiaries|subsidiary companies))?$", re.I,
)
STATEMENT_TITLE = re.compile(
    r"consolidated (?:statements? of (?:income|earnings|operations"
    r"(?: and comprehensive (?:income(?: \(loss\))?|loss))?)|income statements?|results of operations)",
    re.I,
)


@dataclass(frozen=True)
class FilingInventory:
    original_sha256: str
    document: StatementHTML
    lines: list[str]

    def record(self) -> list[dict[str, Any]]:
        """Serialize the common inventory without financial shortlisting."""
        return [_table_record(table) for table in self.document.visible_tables]

    def inline_definitions(self) -> dict[str, Any]:
        """Expose original context and unit definitions for Inline XBRL references."""
        return {
            "contexts": {
                key: [
                    {
                        "locator": EvidenceText(context.position).locator(),
                        "fields": {name: _text_record(value) for name, value in context.fields.items()},
                        "dimensioned": context.dimensioned, "identifier_scheme": context.identifier_scheme,
                    }
                    for context in contexts
                ]
                for key, contexts in self.document.contexts.items()
            },
            "unit_measures": {
                key: [_text_record(measure) for measure in measures]
                for key, measures in self.document.unit_measures.items()
            },
        }


def filing_inventory(original: bytes) -> FilingInventory:
    html = original.decode("utf-8-sig")
    document = StatementHTML(inventory=True)
    document.feed(html)
    document.close()
    for previous, table in zip(document.visible_tables, document.visible_tables[1:]):
        if not previous.complete or previous.nested or previous.number + 1 != table.number or table.nearby:
            continue
        cells = [cell for row in previous.rows for cell in row if cell.text]
        if len(cells) == 1 and _consolidated_heading(cells[0].text):
            table.preceding_title = cells[0]
    return FilingInventory(sha256(original).hexdigest(), document, html.split("\n"))


@dataclass(frozen=True)
class Selection:
    table_id: str
    row_id: str


def _candidate_rows(inventory: FilingInventory) -> Iterator[tuple[Table, dict[int, bool]]]:
    for table in inventory.document.visible_tables:
        if _statement_heading(table):
            yield table, _revenue_rows(inventory.document, table)


def shortlist_revenue(inventory: FilingInventory) -> list[Selection]:
    """Return every plausible pair before the rules rank them."""
    return [_selection(table, row) for table, rows in _candidate_rows(inventory) for row in rows]


def run_rules(
    inventory: FilingInventory, source: dict[str, Any], *, verify_lettered_notes: bool = True,
    include_statement_periods: bool = False,
) -> dict[str, Any]:
    """Shortlist plausible statement rows and select a unique strongest total."""
    candidates: list[Selection] = []
    strongest: list[Selection] = []
    for table, rows in _candidate_rows(inventory):
        candidates.extend(_selection(table, row) for row in rows)
        strongest.extend(_selection(table, row) for row in _strongest_rows(rows))
    if len(strongest) == 1:
        selection = strongest[0]
        result = extract_selection(
            inventory, source, selection, verify_lettered_notes=verify_lettered_notes,
            include_statement_periods=include_statement_periods
            and all(candidate.table_id == selection.table_id for candidate in candidates),
        )
    else:
        stop = "ambiguous_candidates" if strongest else "no_candidate"
        result = selection_stop(stop, "Rules did not find a unique consolidated revenue row.")
    return {**result, "candidates": [asdict(candidate) for candidate in candidates]}


def standalone_revenue_evidence(
    inventory: FilingInventory, source: dict[str, Any], prior_year: int, current_year: int,
) -> dict[str, Any]:
    """Supply the filing answer interfaces with standalone facts and one requested comparison."""
    result = run_rules(inventory, source, include_statement_periods=True)
    facts = result["observations"]
    years = [prior_year, current_year]
    pair = [fact for fact in facts if fact["status"] == "verified"
            and fact["reporting_period"]["fiscal_year"] in years]
    calendar = pair[0]["locators"].get("fiscal_calendar") if pair else None
    shared_calendar = (calendar is not None and len(pair) == 2
                       and all(fact["locators"].get("fiscal_calendar") == calendar for fact in pair))
    weeks = {}
    if shared_calendar:
        for fact in pair:
            period = fact["reporting_period"]
            days = (date.fromisoformat(period["end"]) - date.fromisoformat(period["start"])).days + 1
            if days % 7 == 0:
                weeks[period["fiscal_year"]] = days // 7
    disclosures = comparison_disclosures(
        inventory.document, inventory.lines, after=(0, 0), years=set(years), match_pair=True,
    )
    unresolved_notes = not shared_calendar or any(fact.get("comparison_notes_unverified") for fact in pair)
    discussion = []
    if not disclosures and len(weeks) == 2 and all(
        fact.get("comparison_notes_unverified")
        and any(note["id"] == "note-revenue-scope" for note in fact["applicable_notes"])
        for fact in pair
    ):
        prior, current = sorted(pair, key=lambda fact: fact["reporting_period"]["fiscal_year"])
        period_ends = {
            fact["reporting_period"]["fiscal_year"]: date.fromisoformat(fact["reporting_period"]["end"])
            for fact in pair
        }
        discussion = retail_net_sales_comparison(
            inventory.document, inventory.lines, years, weeks, period_ends,
            (Fraction(prior["normalized_amount"]), Fraction(current["normalized_amount"])),
        )
        unresolved_notes = not discussion
    comparison = compare_original_revenue(facts, years, weeks, disclosures, unresolved_notes=unresolved_notes)
    comparison["evidence"].extend(discussion)
    comparison["pair_kind"] = ADJACENT_STATEMENT_PERIODS
    if shared_calendar:
        comparison["evidence"].append({"id": "fiscal_calendar_disclosure", "locator": calendar})
    return {
        "source_id": f"sha256:{inventory.original_sha256}",
        "source_hash": inventory.original_sha256,
        "parser_version": result.get("parser_version"),
        "evidence_version": result.get("evidence_version"),
        "facts": facts,
        "diagnostics": result["diagnostics"],
        "comparison": comparison,
        **({"statement_periods": result["statement_periods"]} if "statement_periods" in result else {}),
    }


def extract_selection(
    inventory: FilingInventory, source: dict[str, Any], selection: Selection,
    *, verify_lettered_notes: bool = True, include_statement_periods: bool = False,
    period_model: Model | None = None,
) -> dict[str, Any]:
    """Resolve a selector's IDs and apply the original-evidence checks to the chosen cells."""
    table = next((table for table in inventory.document.visible_tables
                  if f"table-{table.number}" == selection.table_id), None)
    if table is None:
        return selection_stop("invalid_selection", "The selected table ID is absent.", selection)
    row = next((row for row in range(1, len(table.rows) + 1)
                if _selection(table, row) == selection), None)
    if row is None:
        return selection_stop("invalid_selection", "The selected row ID is absent from the table.", selection)
    verified_heading = _statement_heading(table)
    heading = verified_heading
    if heading is None and period_model is not None:
        # Keep period interpretation available when the legacy scope gate cannot
        # classify a caption or a period affix beside a statement title.
        heading = next((item for item in (table.caption, table.heading, *reversed(table.nearby))
                        if item is not None and STATEMENT_TITLE.search(item.text)), None)
    if heading is None or not _supports_consolidated_total(inventory.document, table, row):
        return selection_stop("unsupported_scope", "The selection does not establish a consolidated revenue total.",
                        selection)
    try:
        rows = table_grid(table)
    except UnsupportedLayout as exc:
        return selection_stop("unsupported_layout", str(exc), selection)
    label = revenue_row_label(rows[row - 1].cells)
    statement = replace(table, heading=heading)
    if period_model is not None:
        try:
            result, interpretation = interpret_periods(
                inventory, statement, [row.cells for row in rows], label,
                {**source, "source_id": source.get("source_id", f"sha256:{inventory.original_sha256}")},
                period_model,
            )
        except UnsupportedLayout as exc:
            return selection_stop("unsupported_layout", str(exc), selection)
        if verified_heading is None:
            result["unresolved_requirements"].append("statement_scope_verification")
            for fact in result["facts"]:
                fact["unresolved_requirements"].append("statement_scope_verification")
        return selection_result(selection, result) | {"period_interpretation": interpretation}
    result = inspect_original_revenue(
        inventory.document, [statement], inventory.lines,
        {**source, "source_id": f"sha256:{inventory.original_sha256}"},
        selected_label=(label.row, label.physical_cell),
        verify_lettered_notes=verify_lettered_notes,
    )
    selected = selection_result(selection, result)
    if include_statement_periods:
        coverage = original_statement_periods(inventory.document, statement, [row.cells for row in rows], label, source)
        if coverage is not None and all(
            str(fact["reporting_period"]["fiscal_year"]) in coverage["period_headers"] for fact in result["facts"]
        ):
            selected["statement_periods"] = coverage
    return selected


def revenue_row_label(row: list[GridCell]) -> GridCell:
    """Keep an unlabeled total's leading blank cell outside the amount columns."""
    visible = [cell for cell in row if cell.cell.text and cell.cell.text.upper() not in CURRENCY_MARKERS]
    if not row[0].cell.text and visible and all(
        cell.cell.inline_facts and _normalize(cell.cell.text, 1) is not None for cell in visible
    ):
        return row[0]
    return next(cell for cell in row if cell.cell.text)


def selection_result(selection: Selection, result: dict[str, Any]) -> dict[str, Any]:
    observations = result["facts"]
    observed_years = {fact["reporting_period"]["fiscal_year"] for fact in observations}
    missing_observations = any(
        diagnostic["code"] == "unsupported_observation" and diagnostic.get("fiscal_year") not in observed_years
        for diagnostic in result["diagnostics"]
    )
    if not observations or missing_observations or any(
        fact["reporting_period"]["start"] is None for fact in observations
    ):
        stop = "extraction_gap"
    elif any(fact["status"] != "verified" for fact in observations) or result["diagnostics"]:
        stop = "verification_gap"
    else:
        stop = None
    return {
        "selected": asdict(selection), "stop": stop, "observations": observations,
        "diagnostics": result["diagnostics"], "unresolved_requirements": result["unresolved_requirements"],
        "parser_version": result["parser_version"], "evidence_version": result["evidence_version"],
    }


def selection_stop(stop: str, message: str, selection: Selection | None = None) -> dict[str, Any]:
    return {
        "selected": asdict(selection) if selection else None, "stop": stop, "observations": [],
        "diagnostics": [{"code": stop, "message": message}], "unresolved_requirements": [stop],
    }


def _selection(table: Table, row: int) -> Selection:
    table_id = f"table-{table.number}"
    return Selection(table_id, f"{table_id}/row-{row}")


def _statement_heading(table: Table) -> EvidenceText | None:
    if (table.caption and table.caption.text and not STATEMENT_CONTEXT.search(table.caption.text)
            and not (COMPANY_CAPTION.fullmatch(table.caption.text) or is_monetary_caption(table.caption.text))):
        return table.caption if _consolidated_heading(table.caption.text) else None
    if table.embedded_heading:
        return table.heading
    if table.heading and _consolidated_heading(table.heading.text):
        return table.heading
    for row in table.rows:
        for cell in row:
            if _consolidated_heading(cell.text):
                return cell
        if any(re.search(r"\d", cell.text) for cell in row if not re.fullmatch(r"statement \d+", cell.text, re.I)):
            break
    for block in reversed(table.nearby):
        if _consolidated_heading(block.text):
            return block
        if not STATEMENT_CONTEXT.search(block.text) and not is_monetary_caption(block.text):
            break
    return table.preceding_title


def _consolidated_heading(text: str) -> bool:
    if is_statement_heading(text, allow_short_income_heading=False):
        return True
    title = STATEMENT_TITLE.search(text)
    if title is None:
        return False
    prefix, suffix = text[:title.start()].strip(), text[title.end():].strip()
    if prefix and not (STATEMENT_CONTEXT.search(prefix) or prefix.casefold().endswith(" and subsidiaries")):
        return False
    if not suffix:
        return True
    units = re.fullmatch(r"(\([^()]+\))(?:\s*\(note \d+\))?", suffix, re.I)
    return bool(
        (units and displayed_money_scale(units[1]) is not None)
        or re.fullmatch(r"for the years? ended [A-Za-z]+ \d{1,2},?", suffix, re.I)
    )


def _supports_consolidated_total(document: StatementHTML, table: Table, selected_row: int) -> bool:
    """Check the chosen label and competing totals independently of candidate shortlisting."""
    totals = []
    revenue_rows = []
    for row_number, row in enumerate(table.rows, 1):
        texts = [cell.text for cell in row if cell.text]
        if (not texts or not any(_normalize(text, 1) is not None for text in texts[1:])
                or _has_dimensioned_context(document, row)):
            continue
        label = texts[0].casefold()
        if is_explicit_revenue_total(label) or _corroborated_total(document, table, row_number, label):
            totals.append(row_number)
        elif label in REVENUE_LABELS or _tagged_annual_revenue(document, row):
            revenue_rows.append(row_number)
    return (totals or revenue_rows) == [selected_row]


def is_explicit_revenue_total(label: str) -> bool:
    """Identify labels that explicitly name a revenue total."""
    label = label.casefold()
    return bool(TOTAL_REVENUE_NOTE.fullmatch(label) or OPERATING_REVENUE_TOTAL.fullmatch(label)
                or (label in REVENUE_LABELS and label.startswith("total ")))


def _revenue_rows(document: StatementHTML, table: Table) -> dict[int, bool]:
    candidates = {}
    for row_number, row in enumerate(table.rows, 1):
        texts = [cell.text for cell in row if cell.text]
        if (not texts or sum(_normalize(text, 1) is not None for text in texts[1:]) < 2
                or _has_dimensioned_context(document, row)):
            continue
        label = texts[0].casefold()
        if label in REVENUE_LABELS or TOTAL_REVENUE_NOTE.fullmatch(label):
            candidates[row_number] = label.startswith("total ")
        elif _corroborated_total(document, table, row_number, label):
            candidates[row_number] = True
        elif _tagged_annual_revenue(document, row):
            candidates[row_number] = False
    return candidates


def _has_dimensioned_context(document: StatementHTML, row: list[Cell]) -> bool:
    return any(context.dimensioned for cell in row for fact in cell.inline_facts
               for context in document.contexts.get(fact.attrs.get("contextref") or "", []))


def _inline_amount_cells(row: list[Cell]) -> list[Cell]:
    return [cell for cell in row[1:] if cell.inline_facts and _normalize(cell.text, 1) is not None]


def _corroborated_total(document: StatementHTML, table: Table, row_number: int, label: str) -> bool:
    row = table.rows[row_number - 1]
    if OPERATING_REVENUE_TOTAL.fullmatch(label):
        return _tagged_annual_revenue(document, row)
    if (not label.startswith("total ") or not REVENUE_WORD.search(label)
            or not _tagged_annual_revenue(document, row, aggregate=True)):
        return False
    # An unfamiliar total needs independent support from the adjacent statement rows.
    total = _inline_amount_cells(row)
    components = []
    for preceding in reversed(table.rows[:row_number - 1]):
        cells = _inline_amount_cells(preceding)
        if len(cells) != len(total):
            break
        if not all(_same_revenue_period(document, component, amount)
                   for component, amount in zip(cells, total, strict=True)):
            return False
        components.append([Decimal(_normalize(cell.text, 1) or "0") for cell in cells])
    return len(components) >= 2 and all(
        Decimal(_normalize(cell.text, 1) or "0") == sum(amounts)
        for cell, amounts in zip(total, zip(*components, strict=True), strict=True)
    )


def _same_revenue_period(document: StatementHTML, component: Cell, total: Cell) -> bool:
    if len(component.inline_facts) != 1:
        return False
    attrs = component.inline_facts[0].attrs
    total_attrs = total.inline_facts[0].attrs
    if ((attrs.get("name") or "").casefold() not in CONTRACT_REVENUE_CONCEPTS | {"us-gaap:revenues"}
            or attrs.get("unitref") != total_attrs.get("unitref") or attrs.get("scale") != total_attrs.get("scale")):
        return False
    context = document.contexts.get(attrs.get("contextref") or "", [])
    if len(context) != 1:
        return False
    total_context = document.contexts[total_attrs.get("contextref") or ""][0]
    for key in ("xbrli:identifier", "xbrli:startdate", "xbrli:enddate"):
        field = context[0].fields.get(key)
        if field is None or field.text != total_context.fields[key].text:
            return False
    return True


def _tagged_annual_revenue(document: StatementHTML, row: list[Cell], *, aggregate: bool = False) -> bool:
    """Recognize unfamiliar labels through consistent company-wide annual revenue tags."""
    visible = [cell for cell in row if cell.text]
    amounts = [cell for cell in visible[1:] if _normalize(cell.text, 1) is not None]
    if len(amounts) < 2 or COMPONENT_LABEL.search(visible[0].text):
        return False
    registrants = document.cover_facts.get("dei:entitycentralindexkey", [])
    if len(registrants) != 1 or not re.fullmatch(r"[0-9]{10}", registrants[0].text):
        return False
    concepts = CONTRACT_REVENUE_CONCEPTS | {"us-gaap:revenues"} if aggregate else CONTRACT_REVENUE_CONCEPTS
    ends = set()
    for cell in amounts:
        if len(cell.inline_facts) != 1:
            return False
        fact = cell.inline_facts[0].attrs
        if (fact.get("name") or "").casefold() not in concepts:
            return False
        contexts = document.contexts.get(fact.get("contextref") or "", [])
        measures = document.unit_measures.get(fact.get("unitref") or "", [])
        if len(contexts) != 1 or len(measures) != 1 or measures[0].text.casefold() != "iso4217:usd":
            return False
        context = contexts[0]
        fields = {name: value.text for name, value in context.fields.items()}
        if (context.dimensioned or fields.get("xbrli:identifier") != registrants[0].text
                or context.identifier_scheme not in {"http://www.sec.gov/CIK", "https://www.sec.gov/CIK"}):
            return False
        try:
            start = date.fromisoformat(fields.get("xbrli:startdate", ""))
            end = date.fromisoformat(fields.get("xbrli:enddate", ""))
        except ValueError:
            return False
        if (end - start).days + 1 not in {364, 365, 366, 371}:
            return False
        ends.add(end)
    return len(ends) == len(amounts)


def _strongest_rows(candidates: dict[int, bool]) -> list[int]:
    return [row for row, total in candidates.items() if total] or list(candidates)


def _text_record(entry: EvidenceText | None) -> dict[str, Any] | None:
    return {"text": entry.text, "locator": entry.locator()} if entry else None


def _table_record(table: Table) -> dict[str, Any]:
    grid: list[GridRow] = []
    grid_error = None
    try:
        grid = table_grid(table, inventory=True)
    except UnsupportedLayout as exc:
        grid_error = str(exc)
    return {
        "table_id": f"table-{table.number}",
        "html_id": table.html_id,
        "locator": table.locator(),
        "nearby": [_text_record(block) for block in table.nearby],
        "heading": _text_record(table.heading),
        "preamble": _text_record(table.preamble),
        "caption": _text_record(table.caption),
        "complete": table.complete,
        "nested": table.nested,
        "grid_error": grid_error,
        "rows": [
            {
                "row_id": _selection(table, row_number).row_id,
                "html_id": html_id,
                "locator": EvidenceText(position).locator(),
                "width": grid[row_number - 1].width if grid else None,
                "cells": [
                    _cell_record(table, cell, row_number, cell_number, grid)
                    for cell_number, cell in enumerate(row, 1)
                ],
            }
            for row_number, (row, (position, html_id)) in enumerate(
                zip(table.rows, table.row_sources, strict=True), 1
            )
        ],
    }


def _cell_record(
    table: Table, cell: Cell, row_number: int, cell_number: int, grid: list[GridRow],
) -> dict[str, Any]:
    placement = grid[row_number - 1].cells[cell_number - 1] if grid else None
    return {
        "text": cell.text,
        "locator": placement.locator(table) if placement else {
            **cell.locator(), "table": table.number, "row": row_number, "cell": cell_number,
        },
        "column": placement.columns.start if placement else None,
        "colspan": cell.attrs.get("colspan"),
        "rowspan": cell.attrs.get("rowspan"),
        "inline_facts": [
            {"text": fact.text, "locator": fact.locator(), "attributes": fact.attrs}
            for fact in cell.inline_facts
        ],
    }
