"""Discover and verify applicable notes from pinned originals during offline lookup."""

import argparse
import gzip
import json
from pathlib import Path
import re
import sys

from applicable_note_experiment import ALPHABET_ARCHIVE_SHA, BASELINE, CONTROLS_SHA, discover_policies, load_baseline
from autodesk_notes_replay import HISTORICAL_PLANNER_ALIAS
from expanded_extraction_holdout import json_bytes, write_new
from expanded_note_discovery import INAPPLICABLE, candidate_sites, retrieve
from frag.revenue_selection import FilingInventory, Selection, extract_selection, filing_inventory
from opened_note_replay import (
    SHORTLISTS, covered_groups, evaluate, inapplicable_control, negative_controls, reviewed_targets, score,
    supported_controls,
)
from revenue_extraction_fresh_replay import block_sockets, hashed_bytes
from reviewed_extraction_pilot import PHASE, RUNNER_SHA, Record, metadata, sources

SEARCH_TRACE = "unfamiliar-filing-search/q4-k-m.json.gz"
SEARCH_SHA = "6e2f50835b0e345aefe7f56c57e58c8d4946eba5f172c5008bc3468a632cab75"
CASE_YEARS = {"ADSK": (2023, 2024, 2025), "HLT": (2022, 2023, 2024),
              "LMT": (2022, 2023, 2024), "RSG": (2022, 2023, 2024)}
SAVED_SHORTLIST = "opened-note-applicability.json.gz"
SAVED_SHORTLIST_SHA = "712d4c366465df914c4fdbe2b0b69e8952ff1ec687b5d34b52f49339fcf12e86"


def pinned_selection(trace: Record, digest: str) -> Selection:
    row = trace["row"]
    match = re.fullmatch(r"T([1-9]\d*)R([1-9]\d*)", row or "")
    if (trace["source_sha256"] != digest or not match or trace["row_nominees"][:1] != [row]
            or f"T{match[1]}" not in trace["tables_opened"]):
        raise ValueError("The saved first row and opened table must come from the pinned original.")
    table = f"table-{match[1]}"
    return Selection(table, f"{table}/row-{match[2]}")


def discover(inventory: FilingInventory, selection: Selection) -> list[Record]:
    table, = (table for table in inventory.document.visible_tables if f"table-{table.number}" == selection.table_id)
    _, policies = discover_policies([block for block in inventory.document.blocks if block.position > table.position])
    return [*(policy.reopen(inventory.lines) for policy in policies), *retrieve(inventory)]


def run(*, autodesk: bool = False) -> Record:
    search = json.loads(gzip.decompress(hashed_bytes(PHASE / SEARCH_TRACE, SEARCH_SHA)))["cases"]
    issuers = ("ADSK",) if autodesk else tuple(CASE_YEARS)
    filings, replays, controls = {}, {}, {}
    inputs = {filing["ticker"]: (filing, original, questions) for filing, original, questions in sources()}
    for ticker in issuers:
        filing, original, questions = inputs[ticker]
        questions = [question for question in questions if question["fiscal_year"] in CASE_YEARS[ticker]]
        if sorted(question["fiscal_year"] for question in questions) != list(CASE_YEARS[ticker]):
            raise ValueError(f"The runner archive does not contain all requested {ticker} lookup questions.")
        source = metadata(filing)
        inventory = filing_inventory(original)
        if inventory.original_sha256 != source["source_hash"]:
            raise ValueError(f"The {ticker} original differs from its pinned hash.")
        trace = search[f"{ticker}-revenue"]
        chosen = pinned_selection(trace, inventory.original_sha256)
        selection = extract_selection(inventory, source, chosen, include_statement_periods=True)
        required = list(candidate_sites(inventory))
        records = discover(inventory, chosen)
        candidate, assessments = evaluate(inventory, original, source, selection, questions, required,
                                          planner_alias=HISTORICAL_PLANNER_ALIAS, available=records)
        filings[ticker] = {"original_sha256": inventory.original_sha256, "source_url": source["source_url"],
                           "search_row": trace["row"], "selection": selection["selected"], "discovered": records}
        replays[ticker] = original, questions, candidate, assessments
        if not autodesk:
            for name, (line, column) in INAPPLICABLE.get(ticker, {}).items():
                topic = "cash_flow" if name == "cash_flow_reclassification" else "acquisition"
                pinned = {"locator": {"line": line, "character": column + 1}}
                controls[name] = inapplicable_control(inventory, original, source, selection, questions, records,
                                                      candidate, pinned, topic)
            if ticker == "ADSK":
                latest = max(questions, key=lambda question: question["fiscal_year"])
                controls.update(negative_controls(inventory, original, source, selection, latest, records,
                                                  discover=discover))
                without_ancillary = [record for record in records if record["topic"] not in {"acquisition", "sales_model"}]
                lookups, decisions = evaluate(inventory, original, source, selection, [latest], required,
                                               planner_alias=HISTORICAL_PLANNER_ALIAS,
                                               available=without_ancillary)
                controls["missed_ancillary_discovery"] = {
                    "lookup": lookups[latest["case_id"]], **decisions[latest["fiscal_year"]],
                }
                without_hedge = [record for record in records if record["topic"] != "hedge"]
                lookups, decisions = evaluate(inventory, original, source, selection, [latest],
                                               [site for site in required if site["topic"] != "hedge"],
                                               planner_alias=HISTORICAL_PLANNER_ALIAS,
                                               available=without_hedge)
                controls["missed_hedge_discovery"] = {
                    "lookup": lookups[latest["case_id"]], **decisions[latest["fiscal_year"]],
                }
    if not autodesk:
        controls.update(supported_controls(discover))

    return score_replay(filings, replays, controls)


def score_replay(
    filings: Record, replays: dict[str, tuple[bytes, list[Record], Record, dict[int, Record]]], controls: Record,
) -> Record:
    core, expanded = [json.loads(gzip.decompress(hashed_bytes(PHASE / path, digest)))
                      for path, digest in SHORTLISTS.items()]
    baseline = load_baseline()
    saved = json.loads(gzip.decompress(hashed_bytes(PHASE / SAVED_SHORTLIST, SAVED_SHORTLIST_SHA)))
    cases = {}
    for ticker, (original, questions, candidate, assessments) in replays.items():
        digest = filings[ticker]["original_sha256"]
        references = (baseline[ticker], core["filings"][ticker], expanded["filings"][ticker])
        if any(digest != reference["original_sha256"] for reference in references):
            raise ValueError(f"The frozen reviews reference a different {ticker} original.")
        for question in questions:
            case_id = question["case_id"]
            review = expanded["cases"][case_id]
            targets = reviewed_targets(core["filings"][ticker], review)
            if targets.keys() != set(review["applicable_groups"]):
                raise ValueError(f"The frozen review is incomplete for {case_id}.")
            coverage = covered_groups(filings[ticker]["discovered"], targets)
            result = score(
                candidate[case_id], baseline[ticker]["lookups"][case_id], targets, coverage,
                assessments[question["fiscal_year"]], original, digest,
            )
            comparison = saved["cases"][case_id]["candidate"]
            cases[case_id] = {
                "applicable_groups": review["applicable_groups"], "candidate": result,
                "matches_saved_shortlist": result == comparison,
            }
    candidates = [case["candidate"] for case in cases.values()]
    totals = {
        "reviewed_group_years": sum(len(case["applicable_groups"]) for case in cases.values()),
        "discovered_group_years": sum(len(case["covered_groups"]) for case in candidates),
        "supported_group_years": sum(len(case["supported_groups"]) for case in candidates),
        "verified_answers": sum(case["numeric_answer"] and not case["incorrect_or_unsupported_numeric"]
                                for case in candidates),
        "incorrect_or_unsupported_numeric": sum(case["incorrect_or_unsupported_numeric"] for case in candidates),
    }
    hashes = {"runner_sha256": RUNNER_SHA, "search_trace": {SEARCH_TRACE: SEARCH_SHA},
              "reviews": SHORTLISTS, "baseline_traces": BASELINE, "saved_shortlist": {SAVED_SHORTLIST: SAVED_SHORTLIST_SHA}}
    if controls:
        hashes.update(control_archive_sha256=CONTROLS_SHA, alphabet_archive_sha256=ALPHABET_ARCHIVE_SHA)
    return {"inputs": hashes, "filings": filings, "cases": cases, "controls": controls, "totals": totals}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--autodesk", action="store_true", help="Run the initial Autodesk slice.")
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    write_new(args.output, gzip.compress(json_bytes(run(autodesk=args.autodesk)), mtime=0))


if __name__ == "__main__":
    main()
