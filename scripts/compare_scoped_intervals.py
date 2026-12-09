"""Capture or replay the fixed-cell original annual interval comparison (#137)."""

import argparse
from collections import Counter
from contextlib import nullcontext
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from statistics import median, quantiles
import sys
from zipfile import ZipFile

from compare_fiscal_period_cohort import ROOT, interval_links
from compare_targeted_notes import content
from lookup_model_periods import replay_case, run

from annual_lookup_measurement import ALIAS, PUBLIC, require
from expanded_extraction_holdout import json_bytes
from live_revenue_lookup import SETTINGS_PATH, SETTINGS_SHA
from revenue_extraction_fresh_replay import block_sockets
from revenue_selection_acceptance import runtime_hashes
from whole_filing_measurement import ModelCalls, check_hash, file_inputs, local_server, read_record, save


TARGETS = {"ABBV-2024", "ALGN-2024", "J-2025", "XYL-2024"}
REGRESSION = {"AVT-2025", "SFM-2024"}
STAGE = "period-scoped-interval-chains"
BASELINE_STAGE = "period-interval-chains"
BASELINE_SHA = "5c8461d1c104b5881cb6e425b69daccc5ddcef76d9dc69a437a6fbb345bec144"
CUSTODY_SHA = "dd61aa528076f9aa6d8d2abb2bd7c2a23a87cad8957be7eada9d19388ec9f796"
BASELINE = PUBLIC / "combined-gap-recovery/captures.zip"
FIXED = ("value", "raw_amount", "columns", "start", "end", "inline_context")


def baseline_call(record, timings):
    index, = (index for index, stage in enumerate(record["stages"]) if stage == BASELINE_STAGE)
    return record["calls"][index] | {"timing": timings["requests"][index]}


def focused_lookup(source, original, question, before, model):
    archive = BytesIO()
    with ZipFile(archive, "w") as selected:
        selected.writestr("manifest.json", json_bytes({"sources": [source], "questions": [question]}))
        selected.writestr(source["path"], original)

    def ask(_, stage, request):
        return content(model(request)) if stage == STAGE else replay_case(before, stage, request)

    return run(
        archive.getvalue(), ask, model_statements=True, validate_primary_statement=True,
        include_selection_evidence=True, scoped_interval_headers=True,
    )[question["case_id"]]


def metrics(calls):
    seconds = [call["timing"]["wall_seconds"] for call in calls if not call.get("reused")]
    counts = Counter()
    for call in calls:
        counts["calls"] += 1
        if call.get("reused"):
            counts["reused_replies"] += 1
            continue
        finish = call["reply"].get("finish_reason")
        counts["truncations"] += finish == "length"
        counts["failures"] += finish not in {"stop", "length"}
    return dict(counts) | {
        "median_seconds": median(seconds),
        "inclusive_p95_seconds": quantiles(seconds, n=20, method="inclusive")[-1],
        "total_seconds": sum(seconds),
    }


def compare(output, selector, retained):
    custody = PUBLIC / "custody.zip"
    check_hash(custody, CUSTODY_SHA)
    check_hash(BASELINE, BASELINE_SHA)
    scores = {}
    with (
        ZipFile(custody) as frozen,
        ZipFile(BytesIO(frozen.read("runner/inputs.zip"))) as inputs,
        ZipFile(BytesIO(frozen.read("scorer/expected.zip"))) as scorer,
        ZipFile(BASELINE) as baseline,
    ):
        references = {item["accession"]: item for item in json.loads(scorer.read("review.json"))["reviews"]}
        for source, original, questions in file_inputs(inputs):
            for question in questions:
                key = question["case_id"]
                if key not in TARGETS | REGRESSION:
                    continue
                path = f"candidate/{key}"
                previous = json.loads(gzip.decompress(baseline.read(f"{path}.json.gz")))
                historical = baseline_call(previous, json.loads(baseline.read(f"{path}-timings.json")))
                before = previous["case"]
                saved = read_record(retained / f"{key}.json.gz") if retained else None
                model = ModelCalls(ALIAS, selector, saved["calls"] if saved else [])
                candidate = focused_lookup(source, original, question, before, model)
                model.finish()
                timings = saved["timings"] if saved else model.timings
                record = {"case": candidate, "calls": model.calls, "timings": timings}
                save(output / f"{key}.json.gz", record)
                require(candidate["selection"] == before["selection"]
                        and candidate["search"]["selected"] == before["search"]["selected"],
                        f"{key} selected original statement or cells changed.")
                require(candidate["original_sha256"] == before["original_sha256"] == sha256(original).hexdigest(),
                        f"{key} original hash changed.")
                dated = [case["period_interpretation"]["dated_observations"] for case in (before, candidate)]
                require(len(dated[0]) == len(dated[1]) == 3 and all(
                    all(old[field] == new[field] for field in FIXED)
                    for old, new in zip(*dated, strict=True)
                ), f"{key} fixed original observations changed.")
                reference = references[source["accession"]]
                baseline_intervals = interval_links(original, before, reference)
                candidate_intervals = interval_links(original, candidate, reference)
                require(len(baseline_intervals) == len(candidate_intervals) == 3, f"{key} lacks exact cells.")
                call, = model.calls
                timing, = timings
                scores[key] = {
                    "kind": "target" if key in TARGETS else "regression",
                    "baseline": baseline_intervals, "candidate": candidate_intervals,
                    "baseline_call": historical, "candidate_call": call | {"timing": timing},
                }
    require(scores.keys() == TARGETS | REGRESSION, "The focused comparison is missing a filing.")
    totals = {}
    for kind, keys in (("targets", TARGETS), ("regression", REGRESSION)):
        totals[kind] = {
            arm: sum(row["exact_interval"] for key in keys for row in scores[key][arm])
            for arm in ("baseline", "candidate")
        }
    save(output / "score.json.gz", {
        "cases": scores, "exact_intervals": totals,
        "baseline_metrics": metrics([case["baseline_call"] for case in scores.values()]),
        "candidate_metrics": metrics([case["candidate_call"] for case in scores.values()]),
    })
    if retained:
        for name in ("score.json.gz", *(f"{key}.json.gz" for key in scores)):
            require((output / name).read_bytes() == (retained / name).read_bytes(), f"{name} replay differs.")
    require(totals["targets"]["candidate"] > totals["targets"]["baseline"], "No exact target intervals recovered.")
    require(totals["regression"] == {"baseline": 6, "candidate": 6}, "A regression interval was lost.")
    align = scores["ALGN-2024"]["candidate_call"]
    usage = align["reply"].get("response", {}).get("usage", {})
    require(usage.get("prompt_tokens", 8192) + align["request"]["max_tokens"] <= 8192,
            "The pinned runtime did not confirm Align's context fit.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--replay", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    if args.live:
        check_hash(SETTINGS_PATH, SETTINGS_SHA)
        settings = read_record(SETTINGS_PATH)["settings"]
        weights = settings["weights"]
        check_hash(ROOT / ".frag-model/challengers" / weights["filename"], weights["sha256"])
        runtime = ROOT / "build/llama-b6500-vulkan/llama-server.exe"
        require(runtime_hashes(runtime) == settings["runtime_file_sha256"], "Runtime differs from #134.")
        server = local_server(args.output, settings, ALIAS)
    else:
        sys.addaudithook(block_sockets)
        server = nullcontext()
    with server as selector:
        compare(args.output, selector, args.replay)


if __name__ == "__main__":
    main()
