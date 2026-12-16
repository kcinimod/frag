"""Run or replay model-led fiscal periods through the annual revenue lookup."""

import argparse
from collections.abc import Callable
import gzip
from io import BytesIO
import json
from pathlib import Path
import sys
from typing import Any
from zipfile import ZipFile

from frag.annual_note_claims import NoteDiscoveryCache
from frag.annual_statement_claims import interpret_statement
from frag.citations import revenue_cell_citation
from frag.filing_claims import replay_claim_call
from frag.local_model import InvalidModelResponse
from frag.lookup import ask_revenue, resolve_request
from frag.revenue_selection import Selection, extract_selection, filing_inventory, selection_stop

PHASE = Path(__file__).resolve().parents[1] / "artifacts/phase06"
sys.path.insert(0, str(PHASE))

from expanded_extraction_holdout import json_bytes, lookup_plan, write_new
from expanded_note_discovery import candidate_sites
from live_revenue_lookup import (
    REVENUE_ROW_QUESTION, SETTINGS_PATH, SETTINGS_SHA, reopen_citation,
)
from opened_note_applicability import assess
from original_note_replay import discover
from question_driven_search import NUMBERED_ROW, live_run, search
from revenue_extraction_fresh_replay import block_sockets, hashed_bytes
from reviewed_extraction_pilot import metadata

Record = dict[str, Any]
Model = Callable[[str, str, Record], str]


def replay_case(case: Record, stage: str, request: Record) -> str:
    if stage.startswith("notes-"):
        ledger = case["notes_interpretation"]
    elif stage.startswith(("period-", "money-")):
        ledger = case["period_interpretation"]
    else:
        ledger = case["search"]
    return replay_claim_call(ledger["calls"], stage, request)


def run(
    archive_bytes: bytes, model: Model, *, model_statements: bool = False, model_money: bool = False,
    model_notes: bool = False, include_selection_evidence: bool = False, expanded_original_evidence: bool = True,
    revised_claims: bool = True, interval_header_chains: bool = False, recover_fiscal_year_names: bool = False,
    note_discovery_cache: NoteDiscoveryCache | None = None, planner_alias: str | None = None,
    validate_primary_statement: bool = False,
    match_fiscal_calendar_evidence: bool = False, ground_period_absence: bool = False,
    scoped_interval_headers: bool = False, match_tagged_fiscal_year_names: bool = False,
    infer_fiscal_year_names: bool = False,
    allow_rounded_breakdown: bool = False, bounded_disclosure_review: bool = False,
    require_recognition_coverage: bool = False,
    semantic_statement_review: bool = True,
) -> Record:
    if model_money and not model_statements:
        raise ValueError("Monetary interpretation requires model-led statement selection.")
    if model_notes and not (model_statements and model_money):
        raise ValueError("Note interpretation requires model-led statement and monetary evidence.")
    if allow_rounded_breakdown and not model_notes:
        raise ValueError("Rounding-aware verification requires model-led note interpretation.")
    if (interval_header_chains or scoped_interval_headers) and not model_statements:
        raise ValueError("Interval header chains require model-led statement selection.")
    if infer_fiscal_year_names and not recover_fiscal_year_names:
        raise ValueError("Fiscal-year inference requires issuer naming recovery first.")
    if recover_fiscal_year_names and not model_statements:
        raise ValueError("Fiscal-year naming recovery requires model-led statement selection.")
    if note_discovery_cache is not None and not model_notes:
        raise ValueError("Targeted discovery requires note interpretation.")
    if validate_primary_statement and not model_statements:
        raise ValueError("Primary statement validation requires model-led statement selection.")
    if ground_period_absence and not model_statements:
        raise ValueError("Grounding period absence requires model-led statement selection.")
    cases: Record = {}
    with ZipFile(BytesIO(archive_bytes)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        sources = {source["accession"]: source for source in manifest["sources"]}
        for question in manifest["questions"]:
            case_id, year = question["case_id"], question["fiscal_year"]
            request = resolve_request(question["question"])
            if (case_id in cases or request is None or request["operation"] != "lookup"
                    or request["fiscal_year"] != year):
                raise ValueError(f"{case_id} is not a unique resolved annual lookup for fiscal year {year}.")
            filing = sources[question["accession"]]
            original = archive.read(filing["path"])
            source = metadata(filing)
            digest = source["source_hash"]
            inventory = filing_inventory(original)
            if inventory.original_sha256 != digest:
                raise ValueError(f"The original for {filing['accession']} differs from its manifest.")

            def ask(stage: str, payload: Record) -> str:
                return model(case_id, stage, payload)

            print(case_id, flush=True)
            if model_statements:
                selection = interpret_statement(inventory, source, ask, model_money=model_money, model_notes=model_notes,
                                                note_year=year, expanded_original_evidence=expanded_original_evidence,
                                                revised_claims=revised_claims, interval_header_chains=interval_header_chains,
                                                recover_fiscal_year_names=recover_fiscal_year_names,
                                                note_discovery_cache=note_discovery_cache,
                                                validate_primary_statement=validate_primary_statement,
                                                match_fiscal_calendar_evidence=match_fiscal_calendar_evidence,
                                                ground_period_absence=ground_period_absence,
                                                scoped_interval_headers=scoped_interval_headers,
                                                match_tagged_fiscal_year_names=match_tagged_fiscal_year_names,
                                                infer_fiscal_year_names=infer_fiscal_year_names,
                                                allow_rounded_breakdown=allow_rounded_breakdown,
                                                bounded_disclosure_review=bounded_disclosure_review,
                                                require_recognition_coverage=require_recognition_coverage,
                                                semantic_statement_review=semantic_statement_review)
                nomination = selection["statement_interpretation"]
            else:
                nomination = search(inventory, REVENUE_ROW_QUESTION, ask, expanded_inventory=True)
                row = nomination["row"]
                if row is None:
                    selection = selection_stop("no_candidate", "Search did not nominate a revenue row.")
                else:
                    match = NUMBERED_ROW.fullmatch(row)
                    if match is None or f"T{match[1]}" not in nomination["tables_opened"]:
                        raise ValueError(f"The nominated row is outside the opened tables for {case_id}.")
                    table = f"table-{match[1]}"
                    selection = extract_selection(inventory, source, Selection(table, f"{table}/row-{match[2]}"),
                                                  period_model=ask)
            if selection["observations"] and not model_notes:
                chosen = Selection(**selection["selected"])
                selection, _ = assess(
                    inventory, selection, discover(inventory, chosen), list(candidate_sites(inventory)),
                )
            evidence = source | {"facts": selection["observations"], **{
                key: selection[key] for key in (
                    "parser_version", "evidence_version", "diagnostics", "period_interpretation", "statement_periods",
                ) if key in selection
            }}
            planning = {}

            def planner(payload: Record) -> str:
                if planner_alias is not None:
                    payload = payload | {"model": planner_alias}
                reply = lookup_plan(payload)
                planning.update({"request": payload, "reply": reply})
                return reply

            answer = ask_revenue(evidence, question["question"], planner)
            matches = [fact for fact in evidence["facts"] if fact["reporting_period"]["fiscal_year"] == year]
            fact = matches[0] if len(matches) == 1 else None
            citation = revenue_cell_citation(fact, "revenue", include_inline_concept=True) if fact else None
            cases[case_id] = {
                "ticker": filing["ticker"], "fiscal_year": year, "original_sha256": digest,
                "search": nomination, "selection": selection["selected"],
                "period_interpretation": selection.get("period_interpretation"),
                **({"notes_interpretation": selection.get("notes_interpretation")} if model_notes else {}),
                "lookup": {"answer": answer, "fact": fact, "plan": planning or None, "original_cell": {
                    "citation": citation, "excerpt": reopen_citation(original, digest, citation),
                } if citation else None},
                "citation_excerpts": {item["id"]: reopen_citation(original, digest, item)
                                      for item in answer.get("citations", [])},
            }
            if include_selection_evidence:
                cases[case_id].update(
                    selection_stop=selection["stop"], diagnostics=selection["diagnostics"],
                    statement_periods=selection.get("statement_periods"),
                )
    return cases


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--inputs", required=True, type=Path)
    parser.add_argument("--inputs-sha256", required=True)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--model-statements", action="store_true", help="Interpret statement and row wording with the model.")
    parser.add_argument("--model-money", action="store_true", help="Interpret original monetary captions with the model.")
    parser.add_argument("--model-notes", action="store_true", help="Discover and interpret original disclosures with the model.")
    parser.add_argument("--interval-header-chains", action="store_true",
                        help="Link annual reporting intervals through per-cell original header chains.")
    parser.add_argument("--scoped-interval-headers", action="store_true",
                        help="Link annual reporting intervals through statement-scoped physical headings.")
    parser.add_argument("--recover-fiscal-year-names", action="store_true",
                        help="Recover names from original issuer evidence after establishing annual intervals.")
    parser.add_argument("--match-fiscal-calendar-evidence", action="store_true",
                        help="Match original fiscal calendar evidence to established reporting intervals.")
    parser.add_argument("--match-tagged-fiscal-year-names", action="store_true",
                        help="Match explicit fiscal-year names in original prose to the tagged intervals.")
    parser.add_argument("--infer-fiscal-year-names", action="store_true",
                        help="Disclose uniquely supported fiscal-year inferences after issuer naming recovery.")
    parser.add_argument("--allow-rounded-breakdown", action="store_true",
                        help="Accept and disclose revenue breakdowns that reconcile within published precision.")
    parser.add_argument("--bounded-disclosure-review", action="store_true",
                        help="Pilot bounded review of original context for unresolved disclosures.")
    parser.add_argument("--require-recognition-coverage", action="store_true",
                        help="Verify that original revenue recognition policies cover the consolidated amount.")
    parser.add_argument("--validate-primary-statement", action="store_true",
                        help="Validate the nominated primary annual statement and its physical revenue row.")
    parser.add_argument("--ground-period-absence", action="store_true",
                        help="Ground annual period absence in the complete statement and issuer policy.")
    args = parser.parse_args()
    if args.model_money and not args.model_statements:
        parser.error("--model-money requires --model-statements")
    if args.model_notes and not (args.model_statements and args.model_money):
        parser.error("--model-notes requires --model-statements and --model-money")
    if args.allow_rounded_breakdown and not args.model_notes:
        parser.error("--allow-rounded-breakdown requires --model-notes")
    if args.bounded_disclosure_review and not args.model_notes:
        parser.error("--bounded-disclosure-review requires --model-notes")
    if args.require_recognition_coverage and not args.model_notes:
        parser.error("--require-recognition-coverage requires --model-notes")
    if args.interval_header_chains and not args.model_statements:
        parser.error("--interval-header-chains requires --model-statements")
    if args.scoped_interval_headers and not args.model_statements:
        parser.error("--scoped-interval-headers requires --model-statements")
    if args.recover_fiscal_year_names and not args.model_statements:
        parser.error("--recover-fiscal-year-names requires --model-statements")
    if args.match_fiscal_calendar_evidence and not args.recover_fiscal_year_names:
        parser.error("--match-fiscal-calendar-evidence requires --recover-fiscal-year-names")
    if args.match_tagged_fiscal_year_names and not args.recover_fiscal_year_names:
        parser.error("--match-tagged-fiscal-year-names requires --recover-fiscal-year-names")
    if args.infer_fiscal_year_names and not args.recover_fiscal_year_names:
        parser.error("--infer-fiscal-year-names requires --recover-fiscal-year-names")
    if args.validate_primary_statement and not args.model_statements:
        parser.error("--validate-primary-statement requires --model-statements")
    if args.ground_period_absence and not args.model_statements:
        parser.error("--ground-period-absence requires --model-statements")
    archive = hashed_bytes(args.inputs, args.inputs_sha256)
    settings = json.loads(gzip.decompress(hashed_bytes(SETTINGS_PATH, SETTINGS_SHA)))["settings"]
    identity = {"runner_sha256": args.inputs_sha256, "model_settings": settings, "search_question": REVENUE_ROW_QUESTION}
    if args.model_statements:
        identity["model_statements"] = True
    if args.model_money:
        identity["model_money"] = True
    if args.model_notes:
        identity["model_notes"] = True
    infer_fiscal_year_names = args.infer_fiscal_year_names
    args.output.mkdir(parents=True, exist_ok=False)
    if args.replay:
        sys.addaudithook(block_sockets)
        retained = args.replay.read_bytes()
        saved = json.loads(gzip.decompress(retained))
        require_recognition_coverage = saved["inputs"].get("require_recognition_coverage", False)
        if args.require_recognition_coverage and not require_recognition_coverage:
            raise ValueError("The retained lookup did not require recognition coverage.")
        if require_recognition_coverage:
            identity["require_recognition_coverage"] = True
        bounded_disclosure_review = saved["inputs"].get("bounded_disclosure_review", False)
        if args.bounded_disclosure_review and not bounded_disclosure_review:
            raise ValueError("The retained lookup did not use bounded disclosure review.")
        if bounded_disclosure_review:
            identity["bounded_disclosure_review"] = True
        allow_rounded_breakdown = saved["inputs"].get("allow_rounded_breakdown", False)
        if args.allow_rounded_breakdown and not allow_rounded_breakdown:
            raise ValueError("The retained lookup did not use rounding-aware breakdown verification.")
        if allow_rounded_breakdown:
            identity["allow_rounded_breakdown"] = True
        infer_fiscal_year_names = saved["inputs"].get("infer_fiscal_year_names", False)
        if args.infer_fiscal_year_names and not infer_fiscal_year_names:
            raise ValueError("The retained lookup did not infer fiscal-year names.")
        if infer_fiscal_year_names:
            identity["infer_fiscal_year_names"] = True
        # Earlier archives replay their original model boundary and request set.
        expanded = saved["inputs"].get("expanded_original_evidence", False)
        revised = saved["inputs"].get("revised_claims", False)
        interval_header_chains = saved["inputs"].get("interval_header_chains", False)
        scoped_interval_headers = saved["inputs"].get("scoped_interval_headers", False)
        recover_fiscal_year_names = saved["inputs"].get("recover_fiscal_year_names", False)
        match_fiscal_calendar_evidence = saved["inputs"].get("match_fiscal_calendar_evidence", False)
        match_tagged_fiscal_year_names = saved["inputs"].get("match_tagged_fiscal_year_names", False)
        validate_primary_statement = saved["inputs"].get("validate_primary_statement", False)
        semantic_statement_review = saved["inputs"].get("semantic_statement_review", False)
        if semantic_statement_review:
            identity["semantic_statement_review"] = True
        ground_period_absence = saved["inputs"].get("ground_period_absence", False)
        if args.ground_period_absence and not ground_period_absence:
            raise ValueError("The retained lookup did not ground period absence.")
        if ground_period_absence:
            identity["ground_period_absence"] = True
        if args.interval_header_chains and not interval_header_chains:
            raise ValueError("The retained lookup did not use interval header chains.")
        if args.model_statements and interval_header_chains:
            identity["interval_header_chains"] = True
        if args.scoped_interval_headers and not scoped_interval_headers:
            raise ValueError("The retained lookup did not use scoped interval headers.")
        if scoped_interval_headers:
            identity["scoped_interval_headers"] = True
        if args.recover_fiscal_year_names and not recover_fiscal_year_names:
            raise ValueError("The retained lookup did not use fiscal-year naming recovery.")
        if args.match_fiscal_calendar_evidence and not match_fiscal_calendar_evidence:
            raise ValueError("The retained lookup did not match fiscal calendar evidence.")
        if match_fiscal_calendar_evidence:
            identity["match_fiscal_calendar_evidence"] = True
        if args.match_tagged_fiscal_year_names and not match_tagged_fiscal_year_names:
            raise ValueError("The retained lookup did not match tagged fiscal-year names.")
        if match_tagged_fiscal_year_names:
            identity["match_tagged_fiscal_year_names"] = True
        if args.validate_primary_statement and not validate_primary_statement:
            raise ValueError("The retained lookup did not use primary statement validation.")
        if validate_primary_statement:
            identity["validate_primary_statement"] = True
        if args.model_statements and recover_fiscal_year_names:
            identity["recover_fiscal_year_names"] = True
        if args.model_statements and expanded:
            identity["expanded_original_evidence"] = True
        if args.model_statements and revised:
            identity["revised_claims"] = True
        if saved["inputs"] != identity:
            raise ValueError("Replay inputs differ from the retained run.")

        def recorded(case_id: str, stage: str, request: Record) -> str:
            return replay_case(saved["cases"][case_id], stage, request)

        cases = run(archive, recorded, model_statements=args.model_statements, model_money=args.model_money,
                    model_notes=args.model_notes, expanded_original_evidence=expanded, revised_claims=revised,
                    interval_header_chains=interval_header_chains, recover_fiscal_year_names=recover_fiscal_year_names,
                    validate_primary_statement=validate_primary_statement,
                    match_fiscal_calendar_evidence=match_fiscal_calendar_evidence,
                    ground_period_absence=ground_period_absence, scoped_interval_headers=scoped_interval_headers,
                    match_tagged_fiscal_year_names=match_tagged_fiscal_year_names,
                    infer_fiscal_year_names=infer_fiscal_year_names,
                    allow_rounded_breakdown=allow_rounded_breakdown,
                    bounded_disclosure_review=bounded_disclosure_review,
                    require_recognition_coverage=require_recognition_coverage,
                    semantic_statement_review=semantic_statement_review)
    else:
        if args.require_recognition_coverage:
            identity["require_recognition_coverage"] = True
        if args.bounded_disclosure_review:
            identity["bounded_disclosure_review"] = True
        if args.allow_rounded_breakdown:
            identity["allow_rounded_breakdown"] = True
        if infer_fiscal_year_names:
            identity["infer_fiscal_year_names"] = True
        if args.model_statements:
            identity["expanded_original_evidence"] = True
            identity["revised_claims"] = True
        if args.interval_header_chains:
            identity["interval_header_chains"] = True
        if args.scoped_interval_headers:
            identity["scoped_interval_headers"] = True
        if args.recover_fiscal_year_names:
            identity["recover_fiscal_year_names"] = True
        if args.match_fiscal_calendar_evidence:
            identity["match_fiscal_calendar_evidence"] = True
        if args.match_tagged_fiscal_year_names:
            identity["match_tagged_fiscal_year_names"] = True
        if args.validate_primary_statement:
            identity["validate_primary_statement"] = True
        if args.ground_period_absence:
            identity["ground_period_absence"] = True
        if args.validate_primary_statement or args.ground_period_absence or infer_fiscal_year_names or args.allow_rounded_breakdown:
            identity["semantic_statement_review"] = True

        def capture(model: Model) -> Record:
            def live(case_id: str, stage: str, request: Record) -> str:
                try:
                    return model(case_id, stage, request)
                except ValueError as exc:
                    if stage.startswith(("period-", "statement-", "money-", "notes-")):
                        raise InvalidModelResponse(str(exc)) from exc
                    raise
            return run(archive, live, model_statements=args.model_statements, model_money=args.model_money,
                       model_notes=args.model_notes, interval_header_chains=args.interval_header_chains,
                       recover_fiscal_year_names=args.recover_fiscal_year_names,
                       validate_primary_statement=args.validate_primary_statement,
                       match_fiscal_calendar_evidence=args.match_fiscal_calendar_evidence,
                       ground_period_absence=args.ground_period_absence,
                       scoped_interval_headers=args.scoped_interval_headers,
                       match_tagged_fiscal_year_names=args.match_tagged_fiscal_year_names,
                       infer_fiscal_year_names=infer_fiscal_year_names,
                       allow_rounded_breakdown=args.allow_rounded_breakdown,
                       bounded_disclosure_review=args.bounded_disclosure_review,
                       require_recognition_coverage=args.require_recognition_coverage)

        cases = live_run(settings, args.output, capture)
    canonical = gzip.compress(json_bytes({"inputs": identity, "cases": cases}), mtime=0)
    if args.replay and canonical != retained:
        raise ValueError("Replay differs from the retained run.")
    write_new(args.output / "run.json.gz", canonical)


if __name__ == "__main__":
    main()
