"""Measure and replay #136 through the normal annual lookup with #134 upstream replies."""

import argparse
from contextlib import nullcontext
import gzip
from io import BytesIO
import json
from pathlib import Path
import sys
from time import perf_counter
from zipfile import ZipFile

from compare_annual_gap_recovery import PLANNER_ALIAS, candidate_lookup, timing_metrics
from compare_fiscal_period_cohort import FREEZE_REVISION, ROOT
from compare_targeted_notes import content

from annual_lookup_measurement import ALIAS, PUBLIC, frozen_config, require
from live_revenue_lookup import SETTINGS_PATH, SETTINGS_SHA
from revenue_extraction_fresh_replay import block_sockets
from revenue_selection_acceptance import runtime_hashes
from revenue_selection_model import LocalSelector
from score_annual_lookup_measurement import score_case
from whole_filing_measurement import ModelCalls, check_hash, file_inputs, local_server, read_json, read_record, save

from frag.annual_note_claims import NoteDiscoveryCache


EVIDENCE = PUBLIC / "combined-gap-recovery/captures.zip"
BASELINE_SHA = "5c8461d1c104b5881cb6e425b69daccc5ddcef76d9dc69a437a6fbb345bec144"
TARGETS = {
    "AVT": (2023, 2024, 2025), "BDX": (2023, 2024, 2025), "CAVA": (2022, 2023, 2024),
    "DECK": (2023, 2024, 2025), "SFM": (2022, 2023, 2024), "WING": (2022, 2023, 2024),
}
CONTROL = "SFM-2024"


def historical_case(baseline, key):
    return json.loads(gzip.decompress(baseline.read(f"candidate/{key}.json.gz")))


def compare(output, retained):
    _, hashes = frozen_config(FREEZE_REVISION)
    check_hash(EVIDENCE, BASELINE_SHA)
    if retained is not None:
        sys.addaudithook(block_sockets)
    check_hash(SETTINGS_PATH, SETTINGS_SHA)
    settings = read_record(SETTINGS_PATH)["settings"]
    if retained is None:
        weights = settings["weights"]
        check_hash(ROOT / ".frag-model/challengers" / weights["filename"], weights["sha256"])
        runtime = ROOT / "build/llama-b6500-vulkan/llama-server.exe"
        require(runtime_hashes(runtime) == settings["runtime_file_sha256"], "Local runtime differs from #134.")
    output.mkdir(parents=True, exist_ok=False)
    with ZipFile(PUBLIC / "custody.zip") as custody:
        for name, sha in hashes.items():
            target = output / name
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(custody.read(name))
            check_hash(target, sha)
    server = local_server(output, settings, ALIAS) if retained is None else nullcontext()
    with server, ZipFile(EVIDENCE) as baseline, ZipFile(output / "runner/inputs.zip") as runner:
        order = []
        for source, original, questions in file_inputs(runner):
            discovery, reused = NoteDiscoveryCache(), {}
            filing_questions = [question for question in questions
                                if question["fiscal_year"] in TARGETS.get(source["ticker"], ())]
            for index, question in enumerate(filing_questions):
                order.append((question, index == 0))
                capture(output, retained, baseline, source, original, question, discovery, reused)
        score(output, retained, baseline, order)


def capture(output, retained, baseline, source, original, question, discovery, reused):
    key = question["case_id"]
    name = f"{key}.json.gz"
    before = historical_case(baseline, key)
    previous = read_record(retained / name) if retained else None
    upstream = iter((stage, call) for stage, call in zip(before["stages"], before["calls"], strict=True)
                    if not stage.startswith("notes-"))
    selector = LocalSelector(18210, ALIAS) if retained is None else None
    calls = ModelCalls(ALIAS, selector, previous["calls"] if previous else [])
    stages = []

    def ask(_, stage, request):
        stages.append(stage)
        if stage.startswith("notes-"):
            if retained is not None:
                return content(calls(request))
            request_key = json.dumps(request, sort_keys=True, ensure_ascii=False)
            if request_key in reused:
                call = reused[request_key] | {"reused": True}
                calls.calls.append(call)
                calls.timings.append({"wall_seconds": 0, "server": {}, "reused": True})
                return content(call["reply"])
            reply = calls(request)
            reused[request_key] = calls.calls[-1]
            return content(reply)
        fixed_stage, fixed_call = next(upstream)
        require((stage, request | {"model": ALIAS}) == (fixed_stage, fixed_call["request"]),
                f"{key}: upstream request drift at {stage}.")
        fixed_call = fixed_call | {"reused": True}
        if retained is None:
            calls.calls.append(fixed_call)
            calls.timings.append({"wall_seconds": 0, "server": {}, "reused": True})
            return content(fixed_call["reply"])
        reply = calls(request)
        require(calls.calls[-1] == fixed_call, f"{key}: upstream reply drift at {stage}.")
        return content(reply)

    started = perf_counter()
    case = candidate_lookup(source, original, question, ask, discovery, PLANNER_ALIAS)
    elapsed = perf_counter() - started
    calls.finish()
    require(next(upstream, None) is None, f"{key}: unused upstream requests.")
    for field in ("original_sha256", "selection", "period_interpretation", "statement_periods"):
        require(case[field] == before["case"][field], f"{key}: upstream evidence drift at {field}.")
    require(case["lookup"]["original_cell"] == before["case"]["lookup"]["original_cell"],
            f"{key}: original revenue evidence changed.")
    save(output / name, {"case": case, "calls": calls.calls, "stages": stages})
    if retained is None:
        save(output / f"{key}-timings.json", {
            "wall_seconds": elapsed, "requests": calls.timings, "discovery_seconds": discovery.discovery_seconds,
            "review_seconds": discovery.review_seconds,
        })
    else:
        require((output / name).read_bytes() == (retained / name).read_bytes(), f"{key}: replay differs.")


def score(output, retained, baseline, order):
    cases = {}

    def historical(key):
        return historical_case(baseline, key)

    def candidate(key):
        return read_record(output / f"{key}.json.gz")

    with ZipFile(output / "runner/inputs.zip") as runner, ZipFile(output / "scorer/expected.zip") as scorer:
        independent = json.loads(scorer.read("review.json"))
        reviews = {review["accession"]: review for review in independent["reviews"]}
        expected = {question["case_id"]: question for question in independent["expected"]}
        for source, original, questions in file_inputs(runner):
            for question in questions:
                key = question["case_id"]
                if not (output / f"{key}.json.gz").exists():
                    continue
                cases[key] = {}
                digest = source["file_sha256"]["original.htm"]
                for name, run in (("baseline", historical(key)), ("candidate", candidate(key))):
                    case = run["case"]
                    result = score_case(original, digest, case, expected[key], reviews[source["accession"]], run["calls"])
                    fact = case["lookup"]["fact"]
                    outcome = case["notes_interpretation"]["outcomes"][fact["fact_id"]]
                    cases[key][name] = result | {
                        "source_sha256": digest, "remaining_requirements": fact["unresolved_requirements"],
                        "note_gaps": outcome["gaps"], "answer_status": case["lookup"]["answer"]["status"],
                    }
    require(len(cases) == 18, "The comparison requires 17 targets and the supported answer control.")
    coverage = {arm: sum(sum(case[arm]["required_disclosure_citations"].values())
                         for key, case in cases.items() if key != CONTROL)
                for arm in ("baseline", "candidate")}
    timings = retained or output
    metrics = {
        "baseline": timing_metrics(historical, lambda key: json.loads(baseline.read(f"candidate/{key}-timings.json")),
                                   order, ALIAS),
        "candidate": timing_metrics(candidate, lambda key: read_json(timings / f"{key}-timings.json"), order, ALIAS),
    }
    fields = ("exact_cell", "exact_fiscal_year", "links")
    gates = {
        "fixed_evidence": all(all(case["baseline"][key] == case["candidate"][key] for key in fields)
                              for case in cases.values()),
        "greater_coverage": coverage["candidate"] > coverage["baseline"],
        "avnet_gross_vs_net": cases["AVT-2025"]["candidate"]["required_disclosure_citations"]["gross_vs_net-3"],
        "control_supported": cases[CONTROL]["candidate"]["outcome"] == "supported_answer",
        "all_citations_reopened": all(item["candidate"]["citations"] == item["candidate"]["reopened_citations"]
                                     for item in cases.values()),
        "zero_unsupported_answers": all(item["candidate"]["outcome"] in {"supported_answer", "evidence_gap"}
                                        for item in cases.values()),
    }
    path = output / "score.json.gz"
    save(path, {"coverage": coverage, "gates": gates, "cases": cases, "timings": metrics})
    if retained is not None:
        require(path.read_bytes() == (retained / path.name).read_bytes(), "Replayed score differs.")
    print(json.dumps({"coverage": coverage, "gates": gates}, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--replay", type=Path)
    args = parser.parse_args()
    compare(args.output.resolve(), args.replay.resolve() if args.replay else None)


if __name__ == "__main__":
    main()
