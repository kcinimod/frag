"""JSON ingest/inspect commands. Filing content is read only as bytes."""

import argparse
import json
import os
import sqlite3
import sys
from functools import partial
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Sequence

from frag.collection import (
    DEFAULT_MAX_CALLS, DEFAULT_MAX_SECONDS, GROWTH_CONTEXT_LIMIT,
    CollectionIndex, RecoveryBudget, ask_collection, replay_collection,
)
from frag.extraction_examples import ReviewedExample, load_approved_examples
from frag.filing_acquisition import acquire_annual_filing
from frag.growth import calculate_growth
from frag.filing_repair import run_filing_repair
from frag.filing_repair_model import RUNTIME, WEIGHTS, propose_filing_locators
from frag.local_model import propose_lookup, propose_question, question_model_alias, review_recognition
from frag.lookup import Planner, ask_revenue, replay_revenue
from frag.quarterly_acquisition import acquire_quarterly_filing
from frag.sec import download_microsoft_filing
from frag.store import SourceError, SourceMetadata, SourceStore


def _write_validation_record(path: Path, record: dict[str, Any]) -> None:
    body = (json.dumps(record, indent=2) + "\n").encode("utf-8")
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, prefix=".frag-lookup-", delete=False) as output:
            temporary = Path(output.name)
            output.write(body)
        # Publish the complete file without replacing another run.
        if os.name == "nt":
            temporary.rename(path)
        else:
            os.link(temporary, path)
    except FileExistsError as exc:
        raise SourceError("Choose a new validation record path.") from exc
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _read_question(question: str | None) -> str:
    if question is not None:
        return question
    if sys.stdin.isatty():
        print("Question: ", end="", file=sys.stderr, flush=True)
    return sys.stdin.readline().rstrip("\r\n")


def _repair_examples(path: Path | None) -> tuple[ReviewedExample, ...] | None:
    if path is None:
        return None
    try:
        return load_approved_examples(path)
    except (KeyError, TypeError, ValueError) as exc:
        raise SourceError(f"Invalid reviewed extraction example library: {exc}") from exc


def main(argv: Sequence[str] | None = None, *, intent_model: Planner | None = propose_question) -> int:
    parser = argparse.ArgumentParser(prog="frag")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("ingest", help="Preserve local HTML and extract supported revenue evidence")
    ingest.add_argument("path", type=Path)
    ingest.add_argument("--store", type=Path, required=True)
    ingest.add_argument("--provenance", choices=("local_original", "synthetic"), required=True)
    for field in ("company", "accession", "form", "filing-date", "source-url"):
        ingest.add_argument("--" + field)
    download = commands.add_parser("download", help="Download or reuse Microsoft's FY2023 10-K")
    download.add_argument("--store", type=Path, required=True)
    inspect = commands.add_parser("inspect", help="Inspect one source or list all sources")
    inspect.add_argument("source_id", nargs="?")
    inspect.add_argument("--store", type=Path, required=True)
    growth = commands.add_parser("growth", help="Calculate verified fiscal-year revenue growth")
    growth.add_argument("source_id")
    growth.add_argument("prior_year", type=int)
    growth.add_argument("current_year", type=int)
    growth.add_argument("--store", type=Path, required=True)
    ask = commands.add_parser("ask", help="Ask for verified annual revenue or revenue growth in a selected filing")
    ask.add_argument("source_id")
    ask.add_argument("question", nargs="?", help="Question text. Omit to read from standard input.")
    ask.add_argument("--store", type=Path, required=True)
    ask.add_argument("--record", type=Path, help="Save an explicit validation run to a new JSON file")
    replay = commands.add_parser("replay-ask", aliases=["replay-lookup"], help="Validate and execute a saved chatbot plan offline")
    replay.add_argument("record", type=Path)
    replay.add_argument("--store", type=Path, required=True)
    collection_index = commands.add_parser("index-collection", help="Build and show the validated local index snapshot")
    collection_index.add_argument("--store", type=Path, required=True)
    collection = commands.add_parser("ask-collection", help="Ask for annual or quarterly revenue, or annual revenue growth")
    collection.add_argument("question", nargs="?", help="Question text. Omit to read from standard input.")
    collection.add_argument("--store", type=Path, required=True)
    collection.add_argument("--record", type=Path, help="Save the candidates and outcome to a new JSON file")
    collection.add_argument("--context-limit", type=int, default=GROWTH_CONTEXT_LIMIT,
                            help="Maximum evidence records selected for a growth question")
    collection.add_argument("--initial-fact-limit", type=int, help="Limit facts retained on the first pass")
    collection.add_argument("--initial-context-limit", type=int,
                            help="Maximum evidence records available to the first pass")
    collection.add_argument("--mode", choices=("one-pass", "bounded"), default="one-pass")
    collection.add_argument("--max-calls", type=int, default=DEFAULT_MAX_CALLS,
                            help="Maximum follow-up and calculation calls in bounded mode")
    collection.add_argument("--max-seconds", type=float, default=DEFAULT_MAX_SECONDS,
                            help="Elapsed time limit for bounded question actions")
    collection_replay = commands.add_parser("replay-collection", help="Reproduce a saved collection run offline")
    collection_replay.add_argument("record", type=Path)
    collection_replay.add_argument("--store", type=Path, required=True)
    repair = commands.add_parser("repair-filing", help="Diagnose and retry extraction with local locator proposals")
    repair.add_argument("source_id")
    repair.add_argument("--store", type=Path, required=True)
    repair.add_argument("--record", type=Path, required=True)
    repair.add_argument("--runtime", type=Path, default=RUNTIME)
    repair.add_argument("--weights", type=Path, default=WEIGHTS)
    repair.add_argument("--port", type=int, default=18170)
    repair.add_argument("--reviewed-examples", type=Path, help="Opt into repair with a versioned example library")
    repair_replay = commands.add_parser("replay-filing-repair", help="Compare a saved extraction repair offline")
    repair_replay.add_argument("record", type=Path)
    repair_replay.add_argument("--store", type=Path, required=True)
    repair_replay.add_argument("--reviewed-examples", type=Path, help="Use the example library from the saved pilot run")
    serve = commands.add_parser("serve", help="Run the browser workspace on localhost")
    serve.add_argument("--store", type=Path, required=True)
    serve.add_argument("--assets", type=Path, default=Path("web/dist"))
    serve.add_argument("--verify-recognition-coverage", action="store_true",
                       help="Require source-backed revenue recognition coverage in Ask.")
    serve.add_argument("--port", type=int, default=5000)
    args = parser.parse_args(argv)
    try:
        store = SourceStore(args.store)
        if args.command == "ingest":
            result = store.ingest(
                args.path,
                provenance=args.provenance,
                metadata=SourceMetadata(
                    company=args.company, accession=args.accession, form=args.form,
                    filing_date=args.filing_date, source_url=args.source_url,
                ),
            )
        elif args.command == "download":
            result = download_microsoft_filing(store, os.environ.get("SEC_USER_AGENT"))
        elif args.command == "inspect":
            result = store.inspect(args.source_id)
        elif args.command == "growth":
            result = calculate_growth(
                store.inspect(args.source_id), args.prior_year, args.current_year, include_statement_context=True,
            )
        elif args.command == "ask":
            record: dict[str, Any] | None = {} if args.record else None
            if args.record and args.record.exists():
                raise SourceError("Choose a new validation record path.")
            source, original = store.inspect_with_original(args.source_id)
            result = ask_revenue(source, _read_question(args.question), propose_lookup, record=record,
                                 intent_model=intent_model, original=original)
            if args.record and record is not None:
                _write_validation_record(args.record, record)
        elif args.command in ("replay-ask", "replay-lookup"):
            saved = json.loads(args.record.read_text(encoding="utf-8"))
            identity = saved.get("source") if isinstance(saved, dict) else None
            if not isinstance(identity, dict) or not isinstance(identity.get("source_id"), str):
                raise SourceError("The validation record must identify its preserved filing.")
            source, original = store.inspect_with_original(identity["source_id"])
            result = replay_revenue(source, saved, original=original)
        elif args.command == "index-collection":
            result = CollectionIndex.build(store.with_annual_reviews()).manifest
        elif args.command == "ask-collection":
            collection_record: dict[str, Any] | None = {} if args.record else None
            if args.record and args.record.exists():
                raise SourceError("Choose a new validation record path.")
            question = _read_question(args.question)
            result = ask_collection(SourceStore(store.root, annual_review_model=review_recognition),
                                    question, record=collection_record,
                                    context_limit=args.context_limit, initial_fact_limit=args.initial_fact_limit,
                                    initial_context_limit=args.initial_context_limit,
                                    mode=args.mode, budget=RecoveryBudget(args.max_calls, args.max_seconds),
                                    intent_model=intent_model,
                                    acquire=partial(acquire_annual_filing, user_agent=os.environ.get("SEC_USER_AGENT")),
                                    acquire_quarter=partial(acquire_quarterly_filing,
                                                            user_agent=os.environ.get("SEC_USER_AGENT")))
            if args.record and collection_record is not None:
                _write_validation_record(args.record, collection_record)
        elif args.command == "replay-collection":
            result = replay_collection(store, json.loads(args.record.read_text(encoding="utf-8")))
        elif args.command == "repair-filing":
            if args.record.exists():
                raise SourceError("Choose a new validation record path.")
            if not 1 <= args.port <= 65535:
                raise SourceError("Port must be between 1 and 65535.")
            source, original = store.inspect_with_original(args.source_id)
            model = partial(propose_filing_locators, runtime=args.runtime, weights=args.weights, port=args.port)
            examples = _repair_examples(args.reviewed_examples)
            if examples is not None:
                model = partial(model, reviewed_examples=True)
            result = run_filing_repair(original, source, model=model, selection_examples=examples)
            _write_validation_record(args.record, result)
        elif args.command == "replay-filing-repair":
            saved = json.loads(args.record.read_text(encoding="utf-8"))
            if (not isinstance(saved, dict) or type(saved.get("version")) is not int
                    or saved["version"] not in (1, 2) or not isinstance(saved.get("source_id"), str)):
                raise SourceError("Expected a filing repair record with a supported version and preserved source ID.")
            examples = _repair_examples(args.reviewed_examples)
            if (saved["version"] == 2) != (examples is not None):
                raise SourceError("Use --reviewed-examples for a version 2 pilot record.")
            source, original = store.inspect_with_original(saved["source_id"])
            result = run_filing_repair(original, source, saved=saved, selection_examples=examples)
            print(json.dumps(result, sort_keys=True))
            return 0 if result["matched"] else 1
        else:
            from frag.web import create_app

            if not (args.assets / "index.html").is_file():
                raise SourceError("Browser build is missing. Run npm.cmd --prefix web run build.")
            if not 1 <= args.port <= 65535:
                raise SourceError("Port must be between 1 and 65535.")
            recognition_model = review_recognition if args.verify_recognition_coverage else None
            create_app(store, args.assets, intent_model=intent_model, recognition_model=recognition_model,
                       recognition_model_id=question_model_alias(),
                       annual_review_model=review_recognition, discovery_agents=True).run(
                           host="127.0.0.1", port=args.port,
                       )
            return 0
    except (SourceError, OSError, sqlite3.Error, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0
