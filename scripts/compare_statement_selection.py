"""Replay #128 through the primary annual statement validation candidate."""

import argparse
from collections import Counter
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from lookup_model_periods import replay_case, run

from compare_fiscal_period_cohort import FREEZE_REVISION
from annual_lookup_measurement import PUBLIC, frozen_config, require
from expanded_extraction_holdout import value_byte
from prepare_fresh_live_lookup import OriginalEvidence
from revenue_extraction_fresh_replay import block_sockets
from score_annual_lookup_measurement import match_cell, score_case
from whole_filing_measurement import file_inputs, save

from frag.local_model import ModelUnavailable


EVIDENCE = PUBLIC / "statement-selection"
BASELINE_SHA = "760d78007e6db0aa7955207f75ac88bdd343e605822dde6344dd532efdb870c3"


def read_capture(archive, name):
    return json.loads(gzip.decompress(archive.read(name)))


def reopen_selection(original, evidence, case, reference, locators):
    selected = case["search"].get("selected")
    if not selected:
        return {}
    table = evidence.element(value_byte(original, selected["table"]))[0]
    title = evidence.element(value_byte(original, selected["title"]))[0]
    label = evidence.element(value_byte(original, selected["label"]))[0]
    if (selected["table"]["table"] != reference["dom_table"]
            or label != reference["label_span"]
            or evidence.text_at(title).casefold() != reference["statement_title"].casefold()):
        return {}
    matches = {}
    for expected in reference["observations"]:
        hits = [locator for locator in locators if match_cell(original, locator, reference, expected)]
        if len(hits) != 1:
            continue
        cell = evidence.element(value_byte(original, hits[0]))[0]
        if cell == expected["original_value_cell"] and (
            table["byte_start"] <= label["byte_start"] < cell["byte_start"] < cell["byte_end"] <= table["byte_end"]
        ):
            matches[str(expected["fiscal_year"])] = cell
    return {"table": table, "title": title, "label": label, "cells": matches}


def diagnose_stop(case, reference):
    ledger = case["search"]
    calls = ledger["calls"]
    table = f'table-{reference["dom_table"]}'
    nomination = calls.get(f"statement-{reference['dom_table']}", {})
    claims = json.loads(nomination["reply"])["claims"] if nomination.get("status") == "received" else []
    expected_row = f"{table}/row-{reference['dom_row']}"
    right_row = any(isinstance(claim, dict) and claim.get("row") == expected_row for claim in claims)
    review = calls.get(f"statement-review-{reference['dom_table']}")
    accepted = [
        name.removeprefix("statement-review-") for name, call in calls.items()
        if name.startswith("statement-review-") and call["status"] == "received"
        and json.loads(call["reply"])["claims"] == ["supported"]
    ]
    if not nomination:
        reason = "original_table_not_nominated_for_review"
    elif not right_row:
        reason = "original_row_not_nominated"
    elif not review or str(reference["dom_table"]) not in accepted:
        reason = "original_nomination_not_validated"
    else:
        reason = "original_accepted_with_competing_nominations"
    return {"reason": reason, "original_row": expected_row, "accepted_tables": sorted(map(int, accepted))}


def compare(inputs, reviews, capture, output):
    archived_score = read_capture(capture, "score.json.gz")["cases"]["candidate"]
    references = {item["accession"]: item for item in reviews["reviews"]}
    questions = {item["case_id"]: item for item in reviews["expected"]}
    results = {}
    recovered = set()
    preserved = set()
    with ZipFile(BytesIO(inputs)) as runner:
        for source, original, manifest_questions in file_inputs(runner):
            evidence = OriginalEvidence(original)
            reference = references[source["accession"]]
            for question in manifest_questions:
                case_id = question["case_id"]
                frozen = read_capture(capture, f"candidate/{case_id}.json.gz")
                historical = frozen["case"]
                historical_stages = {
                    stage for name in ("search", "period_interpretation", "notes_interpretation")
                    for stage in (historical[name] or {}).get("calls", {})
                }
                unavailable = []

                def ask(_, stage, request):
                    if stage in historical_stages:
                        return replay_case(historical, stage, request)
                    require(not stage.startswith("statement-"), f"Unexpected statement request at {case_id}/{stage}.")
                    unavailable.append(stage)
                    raise ModelUnavailable("No historical reply for the newly reached evidence request.")

                archive = BytesIO()
                with ZipFile(archive, "w") as single:
                    single.writestr("manifest.json", json.dumps({"sources": [source], "questions": [question]}))
                    single.writestr(source["path"], original)
                settings = dict(model_statements=True, model_money=True, model_notes=True,
                                include_selection_evidence=True, interval_header_chains=True,
                                recover_fiscal_year_names=True)
                baseline = run(archive.getvalue(), ask, **settings)[case_id]
                require(baseline == historical and not unavailable, f"Historical lookup differs for {case_id}.")
                case = run(archive.getvalue(), ask, validate_primary_statement=True, **settings)[case_id]

                dated = (baseline["period_interpretation"] or {}).get("dated_observations", [])
                original_baseline = reopen_selection(original, evidence, baseline, reference,
                                                     [item["value"] for item in dated])
                locators = case["search"].get("selected", {}).get("value_cells", [])
                original_candidate = reopen_selection(original, evidence, case, reference, locators)
                old = set(original_baseline.get("cells", {}))
                new = set(original_candidate.get("cells", {}))
                require(old <= new, f"Original cells regressed at {case_id}: {old - new}.")
                preserved.update((source["accession"], year) for year in old)
                stop = archived_score[case_id]["stage"] == "statement_selection"
                if stop:
                    recovered.update((source["accession"], year) for year in new)
                score = score_case(original, case["original_sha256"], case, questions[case_id], reference, [])
                require(score["outcome"] not in {"incorrect_numeric", "unsupported_numeric"},
                        f"Lookup returned an unsupported amount for {case_id}.")
                require(not any(link["correct_fiscal_year"] is False for link in score["links"]),
                        f"Lookup linked an incorrect reporting period for {case_id}.")
                # The full lookup ledger contains the exact requests, replies and failure statuses.
                save(output / f"{case_id}.json.gz", {"case": case, "missing_historical_replies": unavailable})
                results[case_id] = {
                    "baseline": original_baseline, "candidate": original_candidate,
                    "stop_diagnosis": diagnose_stop(baseline, reference) if stop else None,
                    "requested_cell_selected": str(question["fiscal_year"]) in new,
                    "outcome": score["outcome"], "missing_historical_replies": unavailable,
                    "reopened_answer_citations": score["reopened_citations"],
                }
    stops = [row for row in results.values() if row["stop_diagnosis"]]
    require(len(results) == 40 and len(stops) == 19, "Opened cohort differs from #128.")
    require(len(preserved) == 18 and recovered, "Selection failed the cell coverage gate.")
    totals = {
        "stops_by_reason": dict(Counter(row["stop_diagnosis"]["reason"] for row in stops)),
        "distinct_baseline_cells_preserved": len(preserved),
        "distinct_recovered_cells": len(recovered - preserved),
        "stopped_lookups_with_requested_cell_selected": sum(row["requested_cell_selected"] for row in stops),
        "outcomes": dict(Counter(row["outcome"] for row in results.values())),
        "lookups_with_missing_replies": sum(bool(row["missing_historical_replies"]) for row in results.values()),
    }
    save(output / "score.json.gz", {"totals": totals, "cases": results})
    print(json.dumps(totals, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--replay", type=Path, nargs="?", const=EVIDENCE / "captures.zip",
                        help="Compare against the retained candidate capture.")
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    _, hashes = frozen_config(FREEZE_REVISION)
    baseline = PUBLIC / "fiscal-period-regression/captures.zip"
    require(sha256(baseline.read_bytes()).hexdigest() == BASELINE_SHA, "The #128 capture changed.")
    with ZipFile(PUBLIC / "custody.zip") as custody, ZipFile(baseline) as capture:
        inputs = custody.read("runner/inputs.zip")
        review = custody.read("scorer/expected.zip")
        for name, payload in (("runner/inputs.zip", inputs), ("scorer/expected.zip", review)):
            require(sha256(payload).hexdigest() == hashes[name], f"Frozen archive changed: {name}.")
        with ZipFile(BytesIO(review)) as scorer:
            args.output.mkdir(parents=True, exist_ok=False)
            compare(inputs, json.loads(scorer.read("review.json")), capture, args.output)
    if args.replay:
        with ZipFile(args.replay) as retained:
            files = {path.name: path for path in args.output.glob("*.json.gz")}
            require(files.keys() == set(retained.namelist()), "Replay record list differs.")
            for name, path in files.items():
                require(path.read_bytes() == retained.read(name), f"Replay differs for {name}.")
        print("All 40 case records and the score match byte for byte with sockets blocked.")


if __name__ == "__main__":
    main()
