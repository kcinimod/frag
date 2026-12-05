"""Replay the #115 discovery and applicability variants with sockets blocked."""

import argparse
from contextlib import contextmanager, nullcontext
from hashlib import sha256
import json
from pathlib import Path
import sys
from unittest.mock import patch
from zipfile import ZipFile

from trace_applicable_notes import CUSTODY, MEASUREMENT, PUBLISHED_REVISION, RECEIPT
from whole_filing_measurement import (
    FREEZE, PHASE, ROOT, RUNNER, SCORER, baseline_case, check_hash, digest, file_inputs, git,
    preflight, read_json, read_record, require, run_filing, save, worker,
)

TARGETS = frozenset({"GILD-2022", "GILD-2023", "GILD-2024", "HSY-2024", "ISRG-2022", "ISRG-2023",
                     "ISRG-2024", "KLAC-2023", "KLAC-2024", "KLAC-2025"})
PILOT = PHASE / "hershey-note-recovery"
ARMS = ("preservation", "discovery", "applicability")
RECORDS = ("discovery", "applicability", "controls", "score")
NEGATIVES = {"missing": "missing_geography", "conflicting": "conflicting_amount",
             "out_of_period": "only_other_period", "wrong_scope": "wrong_scope"}
TABLE_GAPS = {
    "conflicting_amount": "conflicts with the mapped consolidated revenue",
    "wrong_scope": "exact period, scope, concept, and units",
    "out_of_period": "covers other years",
    "misaligned_columns": "unique annual amount",
    "hedge_scope": "hedge row needs original consolidated scope",
}


@contextmanager
def broader_variant(harness, applicability, *, withhold_topic=None):
    import opened_note_applicability as original
    from disclosure_recovery_applicability import targeted_judgment
    from disclosure_recovery_candidates import discover_nominees, reopen_nominee

    baseline_discover = harness.discover
    baseline_required = harness.candidate_sites
    baseline_judgment = original.judgment
    last_inventory = None
    nominees = []

    def nominees_for(inventory):
        nonlocal last_inventory, nominees
        if last_inventory is not inventory:
            nominees = discover_nominees(inventory)
            last_inventory = inventory
        return nominees

    def discover(inventory, selection):
        previous = baseline_discover(inventory, selection)
        candidates = nominees_for(inventory)
        unchanged = [record for record in previous if not any(
            record["topic"] == item.record["topic"] and record["locator"] == item.record["locator"]
            for item in candidates
        )]
        return [*unchanged, *(reopen_nominee(inventory, item) for item in candidates
                              if item.record["topic"] != withhold_topic)]

    def required(inventory):
        return [*baseline_required(inventory), *(item.record for item in nominees_for(inventory))]

    def judgment(passage, fact, inventory, passages):
        nominee = next((item for item in nominees_for(inventory) if item.record["locator"] == passage.locator
                        and item.record["topic"] == passage.topic), None)
        fallback = baseline_judgment(passage, fact, inventory, passages)
        if fallback[0] != "unresolved" and nominee is None:
            return fallback
        return targeted_judgment(nominee, passage, fact, inventory) or fallback

    verifier = patch.object(original, "judgment", judgment) if applicability else nullcontext()
    with patch.object(harness, "discover", discover), patch.object(harness, "candidate_sites", required), verifier:
        yield


def verify_statement(previous, candidate):
    from replay_hershey_notes import FIXED_FIELDS, MAPPING_FIELDS

    for key in FIXED_FIELDS:
        require(previous[key] == candidate[key], f"Statement selection changed at {key}.")
    before, after = (case["lookup"] for case in (previous, candidate))
    require(before["original_cell"] == after["original_cell"], "The original statement cell changed.")
    require(bool(before["fact"]) == bool(after["fact"]), "The mapped observation changed availability.")
    if before["fact"]:
        for key in MAPPING_FIELDS:
            require(before["fact"].get(key) == after["fact"].get(key), f"Annual mapping changed at {key}.")


def lookup_with_fixed_nomination(harness, source, original, question, retained):
    from replay_hershey_notes import verify_fixed

    def no_model(*_args):
        raise ValueError("Synthetic disclosure controls use the unchanged original statement nomination.")

    with (broader_variant(harness, applicability=True),
          patch.object(harness, "search", return_value=retained["search"])):
        case = baseline_case(source, original, question, no_model)
    verify_fixed(retained, case)
    return case


def run_candidates(runner_path, output):
    import live_revenue_lookup as live
    import original_note_replay
    from disclosure_recovery_controls import annual_table_edits
    from hershey_note_controls import edit_at, run_controls
    from replay_hershey_notes import TARGETS as PILOT_TARGETS, disclosure_variant, lookup_variant
    from live_revenue_lookup import deterministic_lookup_record

    freeze = read_json(FREEZE)
    receipt = read_json(RECEIPT)
    check_hash(runner_path, freeze["archives"][RUNNER])
    arms = {name: {} for name in RECORDS[:2]}
    controls = {}
    with ZipFile(runner_path) as runner:
        for source, original, questions in file_inputs(runner):
            accession = source["accession"]
            path = output / "baseline" / f"{accession}.json.gz"
            check_hash(path, receipt["canonical_sha256"][f"baseline/{path.name}"])
            retained = read_record(path)
            for arm in arms:
                with (broader_variant(live, applicability=arm == "applicability"),
                      disclosure_variant(live, applicability=True, acquisition=True)):
                    record, _ = run_filing("baseline", source, original, questions, retained, None, freeze)
                require(record["calls"] == retained["calls"], "A model request or reply changed.")
                for key, case in record["cases"].items():
                    verify_statement(retained["cases"][key], case)
                arms[arm][accession] = record
            previous, candidate = (arms[arm][accession]["cases"] for arm in arms)
            require(all(previous[key]["discovered"] == case["discovered"] for key, case in candidate.items()),
                    "The applicability variant changed discovery.")
            if any(q["case_id"] in PILOT_TARGETS for q in questions):
                with broader_variant(live, applicability=True):
                    pilot_controls = run_controls(source, original, questions, retained, freeze)
                controls.update({key: pilot_controls[value] for key, value in NEGATIVES.items()})
            if any(q["case_id"] == "KLAC-2025" for q in questions):
                latest = [q for q in questions if q["case_id"] == "KLAC-2025"]
                with broader_variant(live, applicability=True, withhold_topic="hedge"):
                    controls["missing_annual_hedge"] = lookup_variant(source, original, latest, retained, freeze)
            if annual_case := [q for q in questions if q["case_id"] == "GILD-2024"]:
                question, = annual_case
                key = question["case_id"]
                for kind, edit in annual_table_edits(original, question["fiscal_year"]).items():
                    synthetic = edit_at(original, edit)
                    files = source["file_sha256"] | {"original.htm": sha256(synthetic).hexdigest()}
                    case = lookup_with_fixed_nomination(live, source | {"file_sha256": files}, synthetic,
                                                       question, retained["cases"][key])
                    controls[f"annual_table_{kind}"] = {"cases": {key: case}, "synthetic_edit": edit,
                                                        "search": "retained_original_nomination"}
    for arm, records in arms.items():
        save(output / f"{arm}.json.gz", records)

    with broader_variant(original_note_replay, applicability=True):
        positives = original_note_replay.run()
    for case in positives["cases"].values():
        candidate = case["candidate"]
        candidate["lookup"] = deterministic_lookup_record(candidate["lookup"])
    save(output / "controls.json.gz", {"negative": controls, "positive_lookups": positives})


def score_controls(originals, controls):
    from expanded_extraction_holdout import value_byte
    from hershey_note_controls import edit_at
    from live_revenue_lookup import deterministic_lookup_record
    from score_fresh_live_lookup import reopen

    result = {}
    for kind, ledger in controls["negative"].items():
        case, = ledger["cases"].values()
        edit = ledger.get("synthetic_edit")
        original = originals[case["ticker"]]
        opened = edit_at(original, edit) if edit else original
        original_hash = sha256(opened).hexdigest()
        require(case["original_sha256"] == original_hash, f"Original control hash differs for {kind}.")
        fact, answer = (case["lookup"][field] for field in ("fact", "answer"))
        _, excerpts = reopen(opened, original_hash, case, fact)
        require(fact["status"] == "provisional" and answer["status"] == "evidence_unavailable"
                and not case["lookup"]["planner_requests"], f"Unsafe answer in {kind}.")
        verdicts = case["assessment"]["decisions"]
        if kind == "out_of_period":
            breakdowns = {v["status"] for v in verdicts if v["topic"] == "revenue_breakdown"}
            require(breakdowns == {"unresolved", "inapplicable"}, "A different year supplied note support.")
        if kind == "missing_annual_hedge":
            require(any(v["topic"] == "hedge" and v["status"] == "unresolved"
                        and v["reason"].startswith("Restore the shortlisted") for v in verdicts),
                    "The original annual hedge must remain required after its passage is withheld.")
        if kind.startswith("annual_table_"):
            check = kind.removeprefix("annual_table_")
            reason = TABLE_GAPS[check]
            topic = "hedge" if check == "hedge_scope" else "revenue_breakdown"
            require(any(v["topic"] == topic and v["status"] == "unresolved" and reason in v["reason"]
                        and value_byte(opened, v["locator"]["start"]) <= edit["offset"]
                        < edit["offset"] + len(edit["new"])
                        <= value_byte(opened, v["locator"]["end_exclusive"]) for v in verdicts),
                    f"The synthetic control did not reach its intended annual table check for {kind}.")
        result[kind] = {"fact_status": fact["status"], "answer_status": answer["status"],
                        "original_sha256": original_hash, "applicability": case["assessment"],
                        "reopened_citations": excerpts}
    positives = controls["positive_lookups"]
    saved = read_record(PHASE / "original-note-replay.json.gz")
    for report in (positives, saved):
        for case in report["cases"].values():
            candidate = case["candidate"]
            candidate["lookup"] = deterministic_lookup_record(candidate["lookup"])
            del case["matches_saved_shortlist"]
    totals = positives["totals"]
    require(totals["verified_answers"] == 12 and totals["incorrect_or_unsupported_numeric"] == 0
            and positives["cases"] == saved["cases"], "Previously supported opened lookups regressed.")
    return result | {"positive_lookups": {"totals": totals, "cases": positives["cases"]}}


def score(custody, output):
    from frag.revenue_selection import filing_inventory
    from score_disclosure_recovery import score_lookup
    from score_fresh_live_lookup import summarize
    from score_whole_filing_measurement import decision, measured_case

    freeze, receipt = read_json(FREEZE), read_json(RECEIPT)
    for member in (RUNNER, SCORER):
        check_hash(custody / member, freeze["archives"][member])
    historical_path = MEASUREMENT / "score.json.gz"
    check_hash(historical_path, receipt["canonical_sha256"]["score.json.gz"])
    historical = read_record(historical_path)["cases"]["baseline"]
    ledgers = {arm: read_record(output / f"{arm}.json.gz") for arm in ARMS[1:]}
    pilot = read_record(PILOT / "applicability.json.gz")["cases"]
    raw_controls = read_record(output / "controls.json.gz")
    control_sources = {record["ticker"] for ledger in raw_controls["negative"].values()
                       for record in ledger["cases"].values()}
    control_originals = {}
    cases = {arm: dict(historical) for arm in ARMS}
    with ZipFile(custody / SCORER) as scorer, ZipFile(custody / RUNNER) as runner:
        review = json.loads(scorer.read("review.json"))
        expected = {question["case_id"]: question for question in review["expected"]}
        reviews = {filing["accession"]: filing for filing in review["reviews"]}
        for source, original, questions in file_inputs(runner):
            accession = source["accession"]
            if source["ticker"] in control_sources:
                control_originals[source["ticker"]] = original
            inventory = filing_inventory(original)
            path = output / "baseline" / f"{accession}.json.gz"
            baseline = read_record(path)["cases"]
            for question in questions:
                key = question["case_id"]
                if key not in TARGETS and key not in pilot:
                    for arm in ARMS[1:]:
                        case = ledgers[arm][accession]["cases"][key]
                        cases[arm][key] = measured_case(original, inventory.original_sha256, case, expected[key],
                                                        reviews[accession], None, None)
                    continue
                for arm in ARMS:
                    case = (pilot.get(key, baseline[key]) if arm == "preservation"
                            else ledgers[arm][accession]["cases"][key])
                    cases[arm][key] = score_lookup(original, inventory.original_sha256, case, expected[key],
                                                   reviews[accession], inventory)
    require(all(set(group) == set(expected) for group in cases.values()), "The paired score is incomplete.")
    totals = {arm: summarize(group) for arm, group in cases.items()}
    for total in totals.values():
        del total["passed"]
    comparisons = {arm: decision(cases["preservation"], cases[arm], True) for arm in ARMS[1:]}
    require(all(cases["preservation"][key]["outcome"] == "supported_answer" for key in pilot),
            "The preservation scorer failed to credit both Hershey pilot answers.")
    require(all(total["exact_annual_mappings"] == 24 for total in totals.values()), "Exact annual mapping regressed.")
    return {"targets": sorted(TARGETS), "cases": cases, "totals": totals, "paired": comparisons,
            "controls": score_controls(control_originals, raw_controls),
            "inputs": {"archives": freeze["archives"], "freeze_sha256": digest(FREEZE),
                       "baseline_receipt_sha256": digest(RECEIPT), "pilot_ledger_sha256": digest(PILOT / "applicability.json.gz")}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--custody", type=Path, default=CUSTODY)
    parser.add_argument("--compare", type=Path, help="Directory containing the canonical experiment records.")
    parser.add_argument("--worker", choices=("lookup", "score"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    output, custody = args.output.resolve(), args.custody.resolve()
    if args.worker:
        from revenue_extraction_fresh_replay import block_sockets

        sys.addaudithook(block_sockets)
        if args.worker == "lookup":
            run_candidates(custody, output)
        else:
            save(output / "score.json.gz", score(custody, output))
        return

    receipt = read_json(RECEIPT)
    require(RECEIPT.read_bytes() == git("show", f"{PUBLISHED_REVISION}:{RECEIPT.relative_to(ROOT).as_posix()}"),
            "The replay receipt differs from the #110 publication.")
    pilot = PILOT / "applicability.json.gz"
    check_hash(pilot, sha256(git("show", f"3f45a4f:{pilot.relative_to(ROOT).as_posix()}")).hexdigest())
    env = preflight(custody, output, receipt["freeze_revision"], replay=True)
    worker([str(PHASE / "whole_filing_measurement.py"), str(custody / RUNNER), str(output / "baseline"),
            "--worker", "baseline", "--replay", str(MEASUREMENT / "baseline")], env)
    worker([__file__, str(output), "--custody", str(custody / RUNNER), "--worker", "lookup"], env)
    worker([__file__, str(output), "--custody", str(custody), "--worker", "score"], env)
    for name in RECORDS:
        path = output / f"{name}.json.gz"
        if args.compare:
            check_hash(path, digest(args.compare / path.name))
        print(f"{name} SHA-256 {digest(path)}")


if __name__ == "__main__":
    main()
