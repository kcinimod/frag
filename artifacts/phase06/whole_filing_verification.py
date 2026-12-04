"""Open whole-filing nominations through the frozen annual lookup verifier."""

from collections import defaultdict
from collections.abc import Collection

from autodesk_notes_replay import standalone_lookups
from expanded_note_discovery import candidate_sites
from frag.lookup import resolve_request
from frag.revenue_selection import (
    FilingInventory, Selection, extract_selection, selection_stop,
)
from live_revenue_lookup import deterministic_lookup_record, reopen_citation
from opened_note_applicability import assess
from original_note_replay import discover
from reviewed_extraction_pilot import Record


def point(locator: Record) -> tuple[int, int]:
    return locator["line"], locator["character"]


def nominated_disclosures(
    inventory: FilingInventory, selection: Selection, scan: Record,
    links: Collection[str], unavailable: Collection[str],
) -> tuple[list[Record], list[Record], list[Record]]:
    entries = scan["entries"]
    nominations = {key: point(entries[key]["locator"]) for key in sorted(links)}
    gaps = {point(entries[key]["locator"]) for key in unavailable}
    required = list(candidate_sites(inventory))
    discovered = []
    opened = set()
    for passage in discover(inventory, selection):
        locator = passage["locator"]
        start, end = point(locator["start"]), point(locator["end_exclusive"])
        matched = [key for key, position in nominations.items() if start <= position < end]
        if matched and not any(start <= position < end for position in gaps):
            discovered.append(passage)
            opened.update(matched)
    unresolved = [{"id": key, "locator": entries[key]["locator"],
                   "reason": "The original verifier could not establish applicability for this disclosure nomination."}
                  for key in nominations if key not in opened]
    return discovered, required, unresolved


def statement_links(
    inventory: FilingInventory, scan: Record, choice: Selection, selection: Record, links: Record,
) -> Record:
    """Check nominee relationships against the original verifier's accepted locators."""
    table_id = f"T{choice.table_id.removeprefix('table-')}"
    table, = (item for item in inventory.document.visible_tables if f"T{item.number}" == table_id)
    entries = scan["entries"]
    result: Record = {}
    for role, fields in (
        ("headers", ("year_header", "annual_header", "date_prefix")),
        ("scales", ("unit_header",)),
    ):
        targets: dict[tuple[int, int], list[int]] = defaultdict(list)
        for fact in selection["observations"]:
            for field in fields:
                locator = fact["locators"].get(field)
                if locator:
                    targets[point(locator)].append(fact["reporting_period"]["fiscal_year"])
        decisions = []
        for key in sorted(links[role]):
            entry = entries[key]
            positions = [point(entry["locator"])]
            if entry.get("table") == table_id and entry["kind"] == "row":
                positions.extend(point(cell.locator()) for cell in table.rows[entry["row"] - 1])
            matches = [position for position in positions if position in targets]
            decisions.append({
                "id": key, "locator": entry["locator"],
                "status": "confirmed" if matches else "unconfirmed",
                "fiscal_years": sorted({year for position in matches for year in targets[position]}),
                "confirmed_locators": [{"line": line, "character": column} for line, column in matches],
                "reason": None if matches else "The original verifier did not establish this link for the selected row.",
            })
        result[role] = decisions
    return result


def lookup_filing(inventory: FilingInventory, original: bytes, source: Record,
                  questions: list[Record], scan: Record) -> Record:
    digest = inventory.original_sha256
    if digest != scan["original_sha256"] or digest != source["source_hash"]:
        raise ValueError("The scan, source, and original hashes must agree.")
    links: dict[str, set[str]] = {role: set() for role in ("rows", "headers", "scales", "notes")}
    unavailable = set()
    for chunk in scan["chunks"]:
        if chunk["status"] != "completed":
            unavailable.update(chunk["body"])
            continue
        for role, identifiers in chunk["links"].items():
            links[role].update(identifiers)
    selections = []
    for identifier in sorted(links["rows"] - unavailable):
        entry = scan["entries"][identifier]
        if entry["kind"] == "row" and entry["text"]:
            table_id = f"table-{entry['table'][1:]}"
            chosen = Selection(table_id, f"{table_id}/row-{entry['row']}")
            selected = extract_selection(inventory, source, chosen, include_statement_periods=True)
            selections.append((chosen, selected))

    plausible = [(choice, selected) for choice, selected in selections
                 if selected["observations"] or selected.get("statement_periods")]
    if len(plausible) == 1:
        choice, selection = plausible[0]
    elif not plausible and len(selections) == 1:
        choice, selection = selections[0]
    else:
        choice = None
        stop = "ambiguous_candidates" if plausible else "no_candidate"
        selection = selection_stop(stop, "The scan did not establish a unique annual consolidated revenue row.")

    discovered: list[Record] = []
    assessments: dict[int, Record] = {}
    evidence_links: Record = {}
    unresolved_links: list[Record] = []
    if choice and selection["observations"]:
        discovered, required, unresolved_links = nominated_disclosures(
            inventory, choice, scan, links["notes"], unavailable,
        )
        selection, assessments = assess(inventory, selection, discovered, required)
        evidence_links = statement_links(inventory, scan, choice, selection, links)
    requirements = []
    if unresolved_links:
        requirements.append("applicable_notes")
        for fact in selection["observations"]:
            year = fact["reporting_period"]["fiscal_year"]
            assessment = assessments.setdefault(year, {"decisions": [], "gaps": []})
            assessment["gaps"].append("The scan nominated disclosures whose applicability could not be established.")
        selection["stop"] = selection["stop"] or "verification_gap"
    if unavailable:
        # A missing primary portion can contain a material disclosure or the
        # rest of a period inventory. Preserve mappings for review.
        requirements.append("filing_scan_coverage")
        selection.pop("statement_periods", None)
        selection["diagnostics"] = [*selection["diagnostics"],
                                    {"code": "filing_scan_coverage", "message": "Some filing portions were not scanned."}]
        selection["stop"] = "filing_scan_coverage"

    if requirements:
        selection["observations"] = [
            fact | {"status": "provisional",
                    "unresolved_requirements": list(dict.fromkeys([*fact["unresolved_requirements"], *requirements]))}
            for fact in selection["observations"]
        ]

    lookups = standalone_lookups(original, source, selection, questions, render_citation=reopen_citation)
    cases = {}
    for question in questions:
        case_id, year = question["case_id"], question["fiscal_year"]
        request = resolve_request(question["question"])
        if request is None or request["operation"] != "lookup" or request["fiscal_year"] != year:
            raise ValueError(f"{case_id} is not a resolved annual lookup.")
        lookup = deterministic_lookup_record(lookups[case_id])
        cases[case_id] = {
            "ticker": source["ticker"], "original_sha256": digest, "fiscal_year": year,
            "search": None, "selection": selection["selected"], "selection_stop": selection["stop"],
            "diagnostics": selection["diagnostics"], "statement_periods": selection.get("statement_periods"),
            "discovered": discovered, "assessment": assessments.get(year, {"decisions": [], "gaps": []}),
            "lookup": lookup, "statement_links": evidence_links, "unresolved_note_links": unresolved_links,
            "citation_excerpts": {
                citation["id"]: reopen_citation(original, digest, citation)
                for citation in lookup["answer"].get("citations", [])
            },
            "nominated_rows": sorted(links["rows"]),
            "checked_rows": [{"selection": selected["selected"], "stop": selected["stop"],
                              "diagnostics": selected["diagnostics"]} for _, selected in selections],
        }
    return cases
