"""Run or replay original-filing annual lookups from a runner-only archive."""

import argparse
from collections.abc import Callable
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from autodesk_notes_replay import standalone_lookups
from expanded_extraction_holdout import json_bytes, write_new
from expanded_note_discovery import candidate_sites
from frag.citations import citation_text
from frag.lookup import resolve_request
from frag.revenue_selection import (
    Selection, extract_selection, filing_inventory, run_rules, selection_stop,
)
from frag.store import SourceError
from opened_note_replay import evaluate
from original_note_replay import CASE_YEARS, discover
from question_driven_search import NUMBERED_ROW, live_run, search
from revenue_extraction_fresh_replay import block_sockets, hashed_bytes
from reviewed_extraction_pilot import PHASE, RUNNER, RUNNER_SHA, Record, metadata

SETTINGS_PATH = PHASE / "qwen3-4b-comparison/q4-k-m-run.json.gz"
SETTINGS_SHA = "d305034eb6a5823c95d629b3f0c219232b1274d4c42d3dc71d02a43bc1de319a"
OPENED_ABSENCE = ("LMT", 2021)
REVENUE_ROW_QUESTION = "Which row reports annual consolidated revenue in the primary consolidated statement?"
Model = Callable[[str, str, Record], str]


def opened_periods(slice_name: str) -> list[tuple[str, int]]:
    tickers = ("ADSK",) if slice_name == "autodesk" else tuple(CASE_YEARS)
    periods = [(ticker, year) for ticker in tickers for year in CASE_YEARS[ticker]]
    if slice_name == "all":
        periods.append(OPENED_ABSENCE)
    return periods


def deterministic_lookup_record(lookup: Record) -> Record:
    """Keep the plan inputs used by the rules-based lookup planner."""
    return lookup | {"planner_requests": [
        {key: value for key, value in request.items() if key != "model"}
        for request in lookup["planner_requests"]
    ]}


def reopen_citation(original: bytes, digest: str, citation: Record) -> str | Record:
    """Retain an original-evidence failure as part of a sealed lookup record."""
    try:
        return citation_text(original, digest, citation)
    except SourceError as error:
        return {"source_error": str(error)}


def run(
    archive_bytes: bytes, model: Model | None, *, opened: str | None = None, verbatim: bool = False,
) -> Record:
    cases: Record = {}
    render_citation = citation_text if opened else reopen_citation
    with ZipFile(BytesIO(archive_bytes)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        sources = {source["accession"]: source for source in manifest["sources"]}
        questions = manifest["questions"]
        if opened:
            by_ticker_year = {
                (sources[question["accession"]]["ticker"], question["fiscal_year"]): question
                for question in questions
            }
            questions = [by_ticker_year[period] for period in opened_periods(opened)]
        for question in questions:
            filing = sources[question["accession"]]
            original = archive.read(filing["path"])
            source = metadata(filing)
            inventory = filing_inventory(original)
            if inventory.original_sha256 != source["source_hash"]:
                raise ValueError(f"The original for {filing['accession']} differs from its manifest.")
            case_id, year = question["case_id"], question["fiscal_year"]
            if case_id in cases:
                raise ValueError(f"Duplicate case ID {case_id}")
            request = resolve_request(question["question"])
            if request is None or request["operation"] != "lookup" or request["fiscal_year"] != year:
                raise ValueError(f"{case_id} is not a resolved annual lookup for fiscal year {year}.")
            print(case_id, flush=True)
            nomination, disclosures, assessment = None, [], {"decisions": [], "gaps": []}
            if model is None:
                selection = run_rules(inventory, source, include_statement_periods=True)
                lookups = standalone_lookups(original, source, selection, [question], render_citation=render_citation)
            else:
                nomination = search(
                    inventory, question["question"] if verbatim else REVENUE_ROW_QUESTION,
                    lambda stage, payload: model(case_id, stage, payload),
                    expanded_inventory=True,
                )
                row = nomination["row"]
                if row is None:
                    selection = selection_stop("no_candidate", "Search did not nominate a revenue row.")
                else:
                    match = NUMBERED_ROW.fullmatch(row)
                    if match is None or f"T{match[1]}" not in nomination["tables_opened"]:
                        raise ValueError(f"The nominated row is outside the opened tables for {case_id}.")
                    table = f"table-{match[1]}"
                    chosen = Selection(table, f"{table}/row-{match[2]}")
                    selection = extract_selection(inventory, source, chosen, include_statement_periods=True)
                    if selection["observations"]:
                        disclosures = discover(inventory, chosen)
                if selection["observations"]:
                    lookups, decisions = evaluate(
                        inventory, original, source, selection, [question],
                        list(candidate_sites(inventory)), planner_alias=None, available=disclosures,
                        render_citation=render_citation,
                    )
                    assessment = decisions.get(year, assessment)
                else:
                    lookups = standalone_lookups(original, source, selection, [question],
                                                 render_citation=render_citation)
            lookup = deterministic_lookup_record(lookups[case_id])
            cases[case_id] = {
                "ticker": filing["ticker"], "original_sha256": inventory.original_sha256, "fiscal_year": year,
                "search": nomination, "selection": selection["selected"], "selection_stop": selection["stop"],
                "diagnostics": selection["diagnostics"], "statement_periods": selection.get("statement_periods"),
                "discovered": disclosures, "assessment": assessment, "lookup": lookup,
                "citation_excerpts": {
                    citation["id"]: render_citation(original, inventory.original_sha256, citation)
                    for citation in lookup["answer"].get("citations", [])
                },
            }
    return cases


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for run.json.gz and the live server log.")
    intake = parser.add_mutually_exclusive_group(required=True)
    intake.add_argument("--opened", choices=("autodesk", "all"))
    intake.add_argument("--inputs", type=Path, help="Sealed runner archive containing originals and questions.")
    parser.add_argument("--inputs-sha256", help="Required SHA-256 for a sealed archive.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--rules", action="store_true")
    modes.add_argument("--replay", type=Path)
    parser.add_argument("--verbatim-search", action="store_true", help="Repeat the first opened diagnostic.")
    args = parser.parse_args()
    if bool(args.inputs) != bool(args.inputs_sha256):
        parser.error("--inputs and --inputs-sha256 must be supplied together")
    digest = args.inputs_sha256 or RUNNER_SHA
    archive_bytes = hashed_bytes(args.inputs or RUNNER, digest)
    settings = None if args.rules else json.loads(gzip.decompress(hashed_bytes(SETTINGS_PATH, SETTINGS_SHA)))["settings"]
    identity = {"runner_sha256": digest, "opened": args.opened, "model_settings": settings}
    if settings is not None and not args.verbatim_search:
        identity["search_question"] = REVENUE_ROW_QUESTION
    args.output.mkdir(parents=True, exist_ok=False)
    if args.rules or args.replay:
        sys.addaudithook(block_sockets)
    if args.replay:
        retained = args.replay.read_bytes()
        previous = json.loads(gzip.decompress(retained))
        if previous["inputs"] != identity:
            raise ValueError("Replay inputs differ from the retained run.")

        def recorded(case_id: str, stage: str, request: Record) -> str:
            call = previous["cases"][case_id]["search"]["calls"][stage]
            if call["request"] != request:
                raise ValueError(f"Replay request changed for {case_id}/{stage}.")
            return str(call["reply"])

        cases = run(archive_bytes, recorded, opened=args.opened, verbatim=args.verbatim_search)
    elif args.rules:
        cases = run(archive_bytes, None, opened=args.opened)
    else:
        cases = live_run(settings, args.output, lambda model: run(
            archive_bytes, model, opened=args.opened, verbatim=args.verbatim_search,
        ))
    canonical = gzip.compress(json_bytes({"inputs": identity, "cases": cases}), mtime=0)
    if args.replay and canonical != retained:
        raise ValueError(f"Replay differs from the retained run ({sha256(canonical).hexdigest()}).")
    write_new(args.output / "run.json.gz", canonical)


if __name__ == "__main__":
    main()
