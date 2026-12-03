"""Vary which rows Qwen may return while preserving the entire row-only prompt."""

import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from frag import revenue_selection as selection

from extractor_experiments import inline_candidates
from extractor_guidance_experiment import PHASE, ROW_ONLY_GRAMMAR, excerpt, live_run
from fresh_lookup_holdout import ROOT, block_sockets, json_bytes
from statement_scope_period_experiment import alternate_heading


def read_archive(path, expected):
    payload = path.read_bytes()
    if sha256(payload).hexdigest() != expected:
        raise ValueError(f"Original archive seal differs: {path}")
    return ZipFile(BytesIO(payload))


def candidates(inventory, shown_rows):
    """Build allowlists from original evidence without consulting the score reference."""
    rows_by_table = defaultdict(set)
    for pair in set(selection.shortlist_revenue(inventory)) | set(inline_candidates(inventory)):
        table = int(pair.table_id.removeprefix("table-"))
        number = int(pair.row_id.rsplit("-", 1)[1])
        if f"T{table}R{number}" in shown_rows:
            rows_by_table[table].add(number)
    revenue_rows, scoped_rows, preferred_rows = set(), set(), set()
    for table in inventory.document.visible_tables:
        numbers = rows_by_table.get(table.number, set())
        revenue_rows.update(f"T{table.number}R{number}" for number in numbers)
        if not numbers or not (selection._statement_heading(table) or alternate_heading(table)):
            continue
        scoped_rows.update(f"T{table.number}R{number}" for number in numbers)
        labels = selection._revenue_rows(inventory.document, table)
        totals = {number for number in numbers if labels.get(number)}
        preferred_rows.update(f"T{table.number}R{number}" for number in (totals if len(totals) == 1 else numbers))
    return {"revenue_rows": sorted(revenue_rows), "statement_scope": sorted(scoped_rows),
            "statement_and_total": sorted(preferred_rows)}


def read_cohort(name):
    root = PHASE / name
    freeze = json.loads((root / "freeze.json").read_bytes())
    cases = {}
    with read_archive(root / "runner/inputs.zip", freeze["runner_sha256"]) as runner:
        for filing in json.loads(runner.read("manifest.json"))["sources"]:
            original = runner.read(filing["path"])
            inventory = selection.filing_inventory(original)
            if inventory.original_sha256 != filing["file_sha256"]["original.htm"]:
                raise ValueError(f"Original hash differs for {filing['ticker']}")
            text, shown, _ = excerpt(inventory)
            cases[filing["ticker"]] = {"excerpt": text, "shown_rows": shown, "allowed": candidates(inventory, shown),
                                       "accession": filing["accession"], "sha256": inventory.original_sha256}
    with read_archive(root / "scorer/expected.zip", freeze["scorer_sha256"]) as review_file:
        references = {row["accession"]: row for row in json.loads(review_file.read("review.json"))["reviews"]}
    for case in cases.values():
        review = references[case["accession"]]
        case["reference"] = f'T{review["dom_table"]}R{review["dom_row"]}'
    return cases


def restricted_grammar(allowed):
    # Keep the JSON envelope and null option from the original row-only grammar.
    original_root = ROW_ONLY_GRAMMAR.splitlines()[1]
    whitespace = next(line for line in ROW_ONLY_GRAMMAR.splitlines() if line.startswith("ws ::="))
    if not allowed:
        return "\n".join((original_root.replace('(row | "null")', '"null"'), whitespace))
    choices = " | ".join(json.dumps(json.dumps(row)) for row in allowed)
    return "\n".join((original_root, "row ::= " + choices, whitespace))


def transfer_check(cases):
    totals = defaultdict(Counter)
    details = {}
    for ticker, case in cases.items():
        allowed = case["allowed"]
        details[ticker] = {"reference": case["reference"], "allowed": allowed,
                           "baseline_shown": case["reference"] in case["shown_rows"]}
        for arm, rows in allowed.items():
            totals[arm].update(eligible=len(rows), reference_kept=int(case["reference"] in rows),
                               empty=int(not rows), single=int(len(rows) == 1))
    return {"totals": totals, "cases": details}


def evaluate(run, baseline):
    originals = read_cohort("fresh-lookup")
    transfer = read_cohort("fresh-verification")
    if set(originals) & set(transfer):
        raise ValueError("The two cohorts share issuer tickers")
    transfer_record = transfer_check(transfer)
    for fixture, reference in (("absent", None), ("distractor", "T2R4")):
        path = ROOT / f"tests/fixtures/revenue-selection-{fixture}.html"
        inventory = selection.filing_inventory(path.read_bytes())
        text, shown, _ = excerpt(inventory, fixture=True)
        originals[fixture] = {"excerpt": text, "shown_rows": shown, "allowed": candidates(inventory, shown),
                              "reference": reference, "sha256": inventory.original_sha256}
    if set(originals) != set(baseline["cases"]):
        raise ValueError("Retained run has a different case inventory")
    results, totals = {}, defaultdict(Counter)
    for case_id, case in originals.items():
        retained = baseline["cases"][case_id]
        baseline_arm = retained["arms"]["row_only"]
        prompt = baseline_arm["request"]
        expected = case["reference"]
        if (expected != retained["reference_row"] or case["sha256"] != retained["sha256"]
                or case["excerpt"] != prompt["messages"][1]["content"] or prompt["grammar"] != ROW_ONLY_GRAMMAR):
            raise ValueError(f"The original row-only case differs for {case_id}")
        results[case_id] = {"reference": expected, "arms": {}}
        all_rows = {"baseline": sorted(case["shown_rows"]), **case["allowed"]}
        cache = {prompt["grammar"]: baseline_arm["reply"]}
        for arm, rows in all_rows.items():
            grammar = prompt["grammar"] if arm == "baseline" else restricted_grammar(rows)
            payload = {**prompt, "grammar": grammar}
            if grammar not in cache:
                cache[grammar] = run(case_id, arm, payload)
            reply = cache[grammar]
            row = json.loads(reply)["row"]
            if arm != "baseline" and row is not None and row not in rows:
                raise ValueError(f"Model returned a disallowed row for {case_id}/{arm}")
            valid = row == expected
            results[case_id]["arms"][arm] = {"request": payload, "reply": reply, "eligible": rows, "row": row,
                                             "correct": valid}
            if case_id in {"absent", "distractor"}:
                totals[arm]["synthetic_correct"] += int(valid)
            else:
                totals[arm].update(filing_correct=int(valid), reference_kept=int(expected in rows),
                                   eligible=len(rows), single=int(len(rows) == 1), empty=int(not rows))
        print(case_id, {arm: (len(info["eligible"]), info["row"]) for arm, info in results[case_id]["arms"].items()},
              flush=True)
    return {"cases": results, "totals": totals, "recall_transfer": transfer_record}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("quantization", choices=("q4-k-m", "q8-0"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--replay", type=Path)
    args = parser.parse_args()
    quant = "q4" if args.quantization == "q4-k-m" else "q8"
    source = (PHASE / f"extractor-experiments/{quant}-row-only.json.gz").read_bytes()
    baseline = json.loads(gzip.decompress(source))
    metadata = {"baseline_sha256": sha256(source).hexdigest(), "settings": baseline["metadata"]["settings"]}
    args.output.mkdir(parents=True, exist_ok=False)
    if args.replay:
        sys.addaudithook(block_sockets)
        saved = json.loads(gzip.decompress(args.replay.read_bytes()))
        if saved["metadata"] != metadata:
            raise ValueError("Replay metadata differs")

        def recorded(case_id, arm, request):
            retained = saved["cases"][case_id]["arms"][arm]
            if request != retained["request"]:
                raise ValueError(f"Replay request differs for {case_id}/{arm}")
            return retained["reply"]

        result = evaluate(recorded, baseline)
    else:
        result = live_run(metadata["settings"], args.output, lambda run: evaluate(run, baseline))
    payload = gzip.compress(json_bytes({"metadata": metadata, **result}), mtime=0)
    if args.replay and payload != args.replay.read_bytes():
        raise ValueError("Replay differs from the retained run")
    (args.output / "run.json.gz").write_bytes(payload)
    print(result["totals"])
    print("Recall transfer", result["recall_transfer"]["totals"])


if __name__ == "__main__":
    main()
