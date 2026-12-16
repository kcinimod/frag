"""Replay the three Autodesk lookups and the saved #86 selection proposals offline."""

import argparse
from collections.abc import Callable
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from types import FrameType
from zipfile import ZipFile

from expanded_extraction_holdout import json_bytes, lookup_plan, write_new
from revenue_extraction_fresh_replay import block_sockets, hashed_bytes
from reviewed_extraction_pilot import RUNNER, RUNNER_SHA, Record, metadata
from reviewed_extraction_transfer import answers as repair_answers

from frag import revenue_notes
from frag.citations import citation_text, revenue_cell_citation
from frag.filing_repair import EXAMPLE_SYSTEM_PROMPT, run_filing_repair
from frag.lookup import ask_revenue
from frag.revenue_selection import FilingInventory, filing_inventory, run_rules
from frag.verification import inspect_revenue

ACCESSION = "0000769397-25-000019"
ORIGINAL_SHA = "8f8296f88b288b775baf5f8b312d44201ad339f401493eba726e9d5430e98de1"
TRANSFER = Path(__file__).with_name("reviewed-extraction") / "transfer.json.gz"
TRANSFER_SHA = "34db030d0ef1608157336bad7215a81870d1624102b3a9f2c73018095f0e7a8e"
HISTORICAL_PLANNER_ALIAS = "frag-qwen25-15b-q4km"


def filing_inputs() -> tuple[bytes, Record, list[Record]]:
    with ZipFile(BytesIO(hashed_bytes(RUNNER, RUNNER_SHA))) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        filing, = (source for source in manifest["sources"] if source["accession"] == ACCESSION)
        original = archive.read(filing["path"])
    original_hash = sha256(original).hexdigest()
    if original_hash != ORIGINAL_SHA or original_hash != filing["file_sha256"]["original.htm"]:
        raise ValueError("The original differs from the pinned Autodesk filing.")
    questions = [question for question in manifest["questions"] if question["accession"] == ACCESSION]
    return original, metadata(filing), questions


def trace_selection(
    inventory: FilingInventory, source: Record, *, record_policy_checks: bool = False,
) -> tuple[Record, list[Record]]:
    """Observe the discovery helpers without substituting notes or changing their results."""
    helpers = {helper.__code__: helper.__name__ for helper in (
        revenue_notes.cross_section_policy_notes, revenue_notes.accounting_policy_notes,
    )}
    discovery: list[Record] = []

    def observe(frame: FrameType, event: str, result: object) -> None:
        if event == "return" and frame.f_code in helpers:
            blocks = frame.f_locals["blocks"]
            sections = frame.f_locals["sections"]
            check = {
                "helper": helpers[frame.f_code],
                "heading_checks": [
                    {"heading": block.text, "locator": block.locator(),
                     "next_block": {"text": next_block.text, "locator": next_block.locator()},
                     "accepted": index in sections}
                    for index, (block, next_block) in enumerate(zip(blocks, blocks[1:]))
                    if block.text.casefold() == revenue_notes.NOTES_HEADING
                ],
                "matching_sections": len(sections),
                "result": result,
            }
            if record_policy_checks:
                # An absent key means that check was never reached. None for a
                # heading means the search ran and found no unique match.
                for key in ("split_title", "cross_referenced", "basis_gaps", "end",
                            "consolidation", "revenue"):
                    if key in frame.f_locals:
                        value = frame.f_locals[key]
                        if key == "end" and value is not None:
                            value = {"text": blocks[value].text, "locator": blocks[value].locator()}
                        if key == "cross_referenced":
                            value = value is not None
                        if isinstance(value, set):
                            value = sorted(value)
                        check[key] = value
            discovery.append(check)

    previous = sys.getprofile()
    sys.setprofile(observe)
    try:
        selection = run_rules(inventory, source, include_statement_periods=True)
    finally:
        sys.setprofile(previous)
    return selection, discovery


def disclosure_inventory(inventory: FilingInventory) -> Record:
    """Record visible filing blocks and revenue rows for comparison after the run."""
    return {
        "visible_blocks": [
            {"text": block.text, "locator": block.locator()} for block in inventory.document.blocks
        ],
        "net_revenue_rows": [
            {"table": table.number, "row": number,
             "cells": [{"text": cell.text, "locator": cell.locator()} for cell in row if cell.text]}
            for table in inventory.document.visible_tables
            for number, row in enumerate(table.rows, start=1)
            if any(cell.text.casefold() in {"net revenue", "total net revenue"} for cell in row)
        ],
    }


def standalone_lookups(
    original: bytes, source: Record, selection: Record, questions: list[Record], *,
    render_citation: Callable[[bytes, str, Record], str | Record] = citation_text,
    planner_alias: str | None = None,
) -> Record:
    """Run local lookup controls with the recorded alias when replaying a historical capture."""
    evidence = {
        "facts": selection["observations"],
        **{key: selection[key] for key in (
            "diagnostics", "unresolved_requirements", "parser_version", "evidence_version", "statement_periods",
        ) if key in selection},
    }
    outcomes = {}
    for question in questions:
        requests: list[Record] = []

        def planner(payload: Record) -> str:
            request = payload if planner_alias is None else payload | {"model": planner_alias}
            requests.append(request)
            return lookup_plan(request)

        answer = ask_revenue(source | evidence, question["question"], planner)
        facts = [item for item in evidence["facts"]
                 if item["reporting_period"]["fiscal_year"] == question["fiscal_year"]]
        fact = facts[0] if len(facts) == 1 else None
        citation = revenue_cell_citation(fact, "revenue", include_inline_concept=True) if fact else None
        outcomes[question["case_id"]] = {
            "question": question["question"], "fact": fact, "answer": answer, "planner_requests": requests,
            "original_cell": {"citation": citation, "excerpt": render_citation(
                original, source["source_hash"], citation)}
            if citation else None,
        }
    return outcomes


def saved_repairs(original: bytes, source: Record, questions: list[Record]) -> Record:
    """Replay both #86 arms using the exact recorded responses and verify the saved requests."""
    history = json.loads(gzip.decompress(hashed_bytes(TRANSFER, TRANSFER_SHA)))["results"][source["accession"]]
    repair_source = source | inspect_revenue(original, source)
    replays = {}
    for arm, record in history.items():
        saved = record["repair"]
        if json.loads(saved["model_input"])["reviewed_examples"]:
            raise ValueError(f"The saved {source['accession']} {arm} request used a reviewed example.")
        replay = run_filing_repair(original, repair_source, saved=saved, selection_examples=())
        model = saved["model"]
        messages = [
            {"role": "system", "content": EXAMPLE_SYSTEM_PROMPT},
            {"role": "user", "content": replay["model_input"]},
        ]
        if (not replay["matched"] or model["request"]["messages"] != messages
                or repair_answers(original, repair_source, replay, questions) != record["lookup"]):
            raise ValueError(f"The saved {source['accession']} {arm} replay differs.")
        replays[arm] = {**replay, "request": model["request"], "answers": record["lookup"]["answers"]}
    return replays


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    original, source, questions = filing_inputs()
    inventory = filing_inventory(original)
    selection, discovery = trace_selection(inventory, source)
    result = {
        "accession": ACCESSION, "original_sha256": ORIGINAL_SHA, "source_url": source["source_url"],
        "runner_sha256": RUNNER_SHA, "saved_transfer_sha256": TRANSFER_SHA,
        "selection": selection, "note_discovery": discovery,
        "lookups": standalone_lookups(original, source, selection, questions, planner_alias=HISTORICAL_PLANNER_ALIAS),
        "disclosure_inventory": disclosure_inventory(inventory),
        "saved_repair": saved_repairs(original, source, questions),
    }
    write_new(args.output, gzip.compress(json_bytes(result), mtime=0))


if __name__ == "__main__":
    main()
