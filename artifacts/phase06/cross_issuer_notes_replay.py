"""Trace nine annual revenue lookups and replay their saved #86 proposals offline."""

import argparse
import gzip
from hashlib import sha256
from pathlib import Path
import sys

from autodesk_notes_replay import (
    HISTORICAL_PLANNER_ALIAS, TRANSFER_SHA, disclosure_inventory, saved_repairs, standalone_lookups, trace_selection,
)
from expanded_extraction_holdout import json_bytes, write_new
from revenue_extraction_fresh_replay import block_sockets
from reviewed_extraction_pilot import RUNNER_SHA, Record, metadata, sources

from frag.revenue_selection import filing_inventory

ACCESSIONS = {
    "0001585689-25-000008",
    "0000936468-25-000009",
    "0001060391-25-000091",
}


def cross_issuer_trace() -> Record:
    filings = {}
    for filing, original, questions in sources():
        accession = filing["accession"]
        if accession not in ACCESSIONS:
            continue
        source = metadata(filing)
        if sha256(original).hexdigest() != source["source_hash"]:
            raise ValueError(f"The original differs from the manifest for {accession}.")
        inventory = filing_inventory(original)
        selection, discovery = trace_selection(inventory, source, record_policy_checks=True)
        annual_questions = [question for question in questions if question["fiscal_year"] in (2022, 2023, 2024)]
        filings[filing["ticker"]] = {
            "accession": accession, "original_sha256": source["source_hash"],
            "source_url": source["source_url"], "selection": selection,
            "note_discovery": discovery,
            "disclosure_inventory": disclosure_inventory(inventory),
            "lookups": standalone_lookups(original, source, selection, annual_questions,
                                          planner_alias=HISTORICAL_PLANNER_ALIAS),
            "saved_repair": saved_repairs(original, source, questions),
        }
    if {filing["accession"] for filing in filings.values()} != ACCESSIONS:
        raise ValueError("The runner archive is missing a target filing.")
    return {"runner_sha256": RUNNER_SHA, "saved_transfer_sha256": TRANSFER_SHA, "filings": filings}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    write_new(args.output, gzip.compress(json_bytes(cross_issuer_trace()), mtime=0))


if __name__ == "__main__":
    main()
