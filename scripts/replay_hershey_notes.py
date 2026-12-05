"""Run the #114 standalone lookup experiment from retained #110 requests."""

import argparse
from contextlib import contextmanager, nullcontext
from pathlib import Path
import sys
from unittest.mock import patch
from zipfile import ZipFile

from trace_applicable_notes import CUSTODY, MEASUREMENT, PUBLISHED_REVISION, RECEIPT
from whole_filing_measurement import (
    FREEZE, PHASE, ROOT, RUNNER, check_hash, digest, file_inputs, git,
    preflight, read_json, read_record, require, run_filing, save, worker,
)

TARGETS = ("HSY-2022", "HSY-2023")
FIXED_FIELDS = ("search", "selection", "selection_stop", "diagnostics", "statement_periods")
MAPPING_FIELDS = ("company", "reporting_period", "scope", "currency", "scale",
                  "raw_amount", "normalized_amount", "source_locator", "inline_xbrl")


def verify_fixed(previous, candidate):
    for key in FIXED_FIELDS:
        require(previous[key] == candidate[key], f"Statement selection changed at {key}.")
    for key in MAPPING_FIELDS:
        require(previous["lookup"]["fact"].get(key) == candidate["lookup"]["fact"].get(key),
                f"Annual mapping changed at {key}.")
    before, after = (case["lookup"]["original_cell"] for case in (previous, candidate))
    expected_excerpt = before["excerpt"].replace(previous["original_sha256"], candidate["original_sha256"], 1)
    require(before["citation"] == after["citation"] and expected_excerpt == after["excerpt"],
            "The original statement cell or its context changed.")


@contextmanager
def disclosure_variant(harness, *, applicability=False, acquisition=False, available=None, nominate=None):
    import opened_note_applicability as verification
    from hershey_note_discovery import acquisition_nominees, reopened, segment_nominees

    last_inventory = None
    nominees = []
    baseline_discover = harness.discover
    baseline_required = harness.candidate_sites

    def nominees_for(inventory):
        nonlocal last_inventory, nominees
        if inventory is not last_inventory:
            last_inventory = inventory
            nominees = [item for item in segment_nominees(inventory) if nominate is None or nominate(item)]
            if acquisition:
                nominees.extend(acquisition_nominees(inventory))
        return nominees

    def discover(inventory, selection):
        return [*baseline_discover(inventory, selection), *(
            reopened(inventory, nominee) for nominee in nominees_for(inventory)
            if available is None or available(nominee)
        )]

    def required(inventory):
        return [*baseline_required(inventory), *(item.record for item in nominees_for(inventory))]

    if applicability:
        from hershey_note_applicability import targeted_judgment

        def judgment(passage, fact, inventory, passages):
            candidates = nominees_for(inventory)
            nominee = next((item for item in candidates if item.record["locator"] == passage.locator), None)
            if nominee is None:
                return baseline_judgment(passage, fact, inventory, passages)
            other_layout = "geography" if nominee.layout == "segment" else "segment"
            counterparts = [other for other in passages if any(
                item.layout == other_layout and item.record["locator"] == other.locator for item in candidates
            )]
            return targeted_judgment(nominee, passage, fact, inventory, counterparts)

        baseline_judgment = verification.judgment
        verifier = patch.object(verification, "judgment", judgment)
    else:
        verifier = nullcontext()
    with patch.object(harness, "discover", discover), patch.object(harness, "candidate_sites", required), verifier:
        yield


def lookup_variant(source, original, questions, retained, freeze, **variant):
    import live_revenue_lookup as live

    with disclosure_variant(live, **variant):
        ledger, _ = run_filing("baseline", source, original, questions, retained, None, freeze)
    for case_id, case in ledger["cases"].items():
        verify_fixed(retained["cases"][case_id], case)
    return ledger


def run_candidates(runner_path, output, discovery_only):
    freeze = read_json(FREEZE)
    check_hash(runner_path, freeze["archives"][RUNNER])
    with ZipFile(runner_path) as runner:
        source, original, questions = next(item for item in file_inputs(runner)
                                           if item[0]["ticker"] == "HSY")
    retained = read_record(output / "baseline" / f"{source['accession']}.json.gz")
    targets = [question for question in questions if question["case_id"] in TARGETS]
    discovery = lookup_variant(source, original, targets, retained, freeze)
    save(output / "discovery.json.gz", discovery)
    if discovery_only:
        return
    candidate = lookup_variant(source, original, targets, retained, freeze, applicability=True)
    for key in TARGETS:
        require(discovery["cases"][key]["discovered"] == candidate["cases"][key]["discovered"],
                f"The applicability variant changed the discovery shortlist for {key}.")
    require(discovery["calls"] == candidate["calls"], "The model transcript changed.")
    save(output / "applicability.json.gz", candidate)
    from hershey_note_controls import run_controls

    save(output / "controls.json.gz", run_controls(source, original, questions, retained, freeze))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--custody", type=Path, default=CUSTODY)
    parser.add_argument("--compare", type=Path, help="Directory containing the retained experiment outputs.")
    parser.add_argument("--discovery-only", action="store_true")
    parser.add_argument("--worker", choices=("lookup", "score"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    output, custody = args.output.resolve(), args.custody.resolve()
    if args.worker:
        from revenue_extraction_fresh_replay import block_sockets

        sys.addaudithook(block_sockets)
        if args.worker == "lookup":
            run_candidates(custody, output, args.discovery_only)
        else:
            from score_hershey_notes import score

            save(output / "score.json.gz", score(custody, output, args.discovery_only))
        return

    receipt = read_json(RECEIPT)
    require(RECEIPT.read_bytes() == git("show", f"{PUBLISHED_REVISION}:{RECEIPT.relative_to(ROOT).as_posix()}"),
            "The replay receipt differs from the #110 publication.")
    env = preflight(custody, output, receipt["freeze_revision"], replay=True)
    worker([str(PHASE / "whole_filing_measurement.py"), str(custody / RUNNER), str(output / "baseline"),
            "--worker", "baseline", "--replay", str(MEASUREMENT / "baseline")], env)
    suffix = ["--discovery-only"] if args.discovery_only else []
    worker([__file__, str(output), "--custody", str(custody / RUNNER), "--worker", "lookup", *suffix], env)
    worker([__file__, str(output), "--custody", str(custody), "--worker", "score", *suffix], env)
    names = ["discovery", "score"] if args.discovery_only else ["discovery", "applicability", "controls", "score"]
    for name in names:
        path = output / f"{name}.json.gz"
        if args.compare:
            check_hash(path, digest(args.compare / path.name))
        print(f"{name} SHA-256 {digest(path)}")


if __name__ == "__main__":
    main()
