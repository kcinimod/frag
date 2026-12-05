"""Reopen the original Autodesk FY2025 disclosure spans in two opened scans."""

import argparse
import gzip
from hashlib import sha256
from pathlib import Path
import sys

from expanded_extraction_holdout import json_bytes, write_new
from frag.citations import citation_text
from frag.revenue_selection import filing_inventory
from fresh_live_lookup_evaluation import PUBLIC, read_record
from reviewed_extraction_pilot import PHASE, Record
from revenue_extraction_fresh_replay import block_sockets
from whole_filing_lookup import VERIFIED, inputs
from whole_filing_verification import lookup_filing, point

TOPICS = {"sales_model", "acquisition", "revenue_breakdown", "hedge"}
HISTORICAL = PHASE / "whole-filing-lookup"


def trace_disclosure_links(scan: Record, decision: Record) -> Record:
    entries = scan["entries"]
    span = decision["locator"]
    start, end = point(span["start"]), point(span["end_exclusive"])
    inside = {key for key, entry in entries.items() if start <= point(entry["locator"]) < end}
    chunks = []
    for chunk in scan["chunks"]:
        if not inside.intersection([*chunk["body"], *chunk["context"]]):
            continue
        effective = chunk.get("links", {}).get("notes", [])
        model = chunk.get("model_note_links", effective)
        chunks.append({
            "id": chunk["id"], "status": chunk["status"],
            "body_in_span": [key for key in chunk["body"] if key in inside],
            "context": [entries[key] for key in chunk["context"]],
            "model_nominations": [entries[key] for key in model],
            "model_nominations_in_span": [key for key in model if key in inside],
            "forwarded_links_in_span": [key for key in effective if key in inside],
        })
    return {"decision": decision, "chunks": chunks}


def trace(candidate: Path, custody: Path) -> Record:
    ticker, year = VERIFIED
    source, original, questions = next(entry for entry in inputs(custody) if entry[0]["ticker"] == ticker)
    inventory = filing_inventory(original)
    digest = inventory.original_sha256
    question, = (item for item in questions if item["fiscal_year"] == year)
    records = {}
    for name, directory in (("historical", HISTORICAL), ("candidate", candidate)):
        path = directory / f"{ticker}.json.gz"
        scan = read_record(path)
        lookup = lookup_filing(inventory, original, source, [question], scan)[question["case_id"]]
        decisions = [item for item in lookup["assessment"]["decisions"] if item["topic"] in TOPICS]
        disclosures = []
        for item in decisions:
            citation = {"id": item["topic"], "title": item["topic"], "locator": item["locator"]}
            disclosures.append(trace_disclosure_links(scan, item) | {
                "original_excerpt": citation_text(original, digest, citation),
            })
        records[name] = {"scan_sha256": sha256(path.read_bytes()).hexdigest(), "disclosures": disclosures,
                         "assessment": lookup["assessment"], "lookup": lookup["lookup"],
                         "unresolved_note_links": lookup["unresolved_note_links"],
                         "citation_excerpts": lookup["citation_excerpts"]}
    return {"original_sha256": digest, "case_id": question["case_id"], "runs": records}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--custody", type=Path, default=PUBLIC / "custody")
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    record = trace(args.candidate, args.custody)
    write_new(args.output, gzip.compress(json_bytes(record), mtime=0))
    print(record["case_id"], record["runs"]["candidate"]["lookup"]["answer"]["status"])


if __name__ == "__main__":
    main()
