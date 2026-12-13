"""Capture and replay the #134 annual revenue gap recovery comparison."""

import argparse
from collections import Counter, defaultdict
from contextlib import nullcontext
from io import BytesIO
import json
import os
from pathlib import Path
from statistics import median, quantiles
import subprocess
import sys
from zipfile import ZipFile

from compare_fiscal_period_cohort import FREEZE_REVISION, PHASE, ROOT, score


DRIVER = Path(__file__).resolve()
REVISIONS = {
    "baseline": "91678817ae48290f1b5c7e3904388eb0ad956c0f",
    "candidate": "e9f50f13194306cd3f27f052cd44ab24af30882f",
}
BASELINE_SHA = "760d78007e6db0aa7955207f75ac88bdd343e605822dde6344dd532efdb870c3"
PLANNER_ALIAS = "frag-qwen25-15b-q4km"


def candidate_lookup(
    source, original, question, ask, discovery, planner_alias, *, semantic_statement_review=False, **period_options,
):
    from expanded_extraction_holdout import json_bytes
    from lookup_model_periods import run

    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr("manifest.json", json_bytes({"sources": [source], "questions": [question]}))
        archive.writestr(source["path"], original)
    return run(
        buffer.getvalue(), ask, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        note_discovery_cache=discovery, planner_alias=planner_alias, validate_primary_statement=True,
        match_fiscal_calendar_evidence=True, ground_period_absence=True,
        semantic_statement_review=semantic_statement_review, **period_options,
    )[question["case_id"]]


def candidate_worker(inputs, output, retained, *, lookup=candidate_lookup):
    sys.path.remove(str(DRIVER.parent))
    import compare_targeted_notes
    import lookup_model_periods
    from annual_lookup_measurement import ALIAS, require
    from frag import annual_note_claims
    from revenue_extraction_fresh_replay import block_sockets
    from revenue_selection_model import LocalSelector
    from whole_filing_measurement import file_inputs

    for module in (compare_targeted_notes, lookup_model_periods, annual_note_claims):
        require(Path(module.__file__).resolve().is_relative_to(Path.cwd()),
                f"{module.__name__} was imported outside the pinned revision.")
    if retained is not None:
        sys.addaudithook(block_sockets)
    # Use the pinned capture protocol with the combined lookup options.
    compare_targeted_notes.lookup = lookup
    selector = LocalSelector(18210, ALIAS) if retained is None else None
    with ZipFile(inputs) as runner:
        for source, original, questions in file_inputs(runner):
            discovery = annual_note_claims.NoteDiscoveryCache()
            reused = {}
            for question in questions:
                compare_targeted_notes.capture(
                    source, original, question, output, retained, selector, discovery, reused, PLANNER_ALIAS,
                )


def run_worker(arm, output, retained, *, revisions=REVISIONS, driver=DRIVER, source_only=False):
    from whole_filing_measurement import git

    snapshot = output / "snapshots" / arm
    paths = ("src", "scripts", "artifacts/phase06")
    with ZipFile(BytesIO(git("archive", "--format=zip", revisions[arm], *paths))) as archive:
        members = None
        if source_only:
            members = [name for name in archive.namelist()
                       if not name.startswith("artifacts/") or name.endswith(".py")]
        archive.extractall(snapshot, members)
    env = os.environ | {
        "PYTHONPATH": os.pathsep.join(str(snapshot / part) for part in paths),
        "PYTHONNOUSERSITE": "1",
    }
    inputs = output / "custody/runner/inputs.zip"
    if arm == "baseline":
        command = [str(DRIVER.with_name("compare_fiscal_period_cohort.py")), str(output / arm),
                   "--worker", "candidate"]
    else:
        command = [str(driver), str(output / arm), "--worker"]
    command.extend(["--inputs", str(inputs)])
    if retained is not None:
        command.extend(["--replay", str(retained)])
    subprocess.run([sys.executable, *command], cwd=snapshot, env=env, check=True)


def compare(output, retained):
    sys.path.insert(0, str(PHASE))
    from annual_lookup_measurement import ALIAS, PUBLIC, frozen_config, require
    from live_revenue_lookup import SETTINGS_PATH, SETTINGS_SHA
    from revenue_extraction_fresh_replay import block_sockets
    from revenue_selection_acceptance import runtime_hashes
    from whole_filing_measurement import check_hash, local_server, read_record

    _, hashes = frozen_config(FREEZE_REVISION)
    history = PUBLIC / "fiscal-period-regression/captures.zip"
    check_hash(history, BASELINE_SHA)
    check_hash(SETTINGS_PATH, SETTINGS_SHA)
    settings = read_record(SETTINGS_PATH)["settings"]
    if retained is None:
        weights = settings["weights"]
        check_hash(ROOT / ".frag-model/challengers" / weights["filename"], weights["sha256"])
        runtime = ROOT / "build/llama-b6500-vulkan/llama-server.exe"
        require(runtime_hashes(runtime) == settings["runtime_file_sha256"], "Local runtime differs from #128.")
    else:
        sys.addaudithook(block_sockets)
    output.mkdir(parents=True, exist_ok=False)
    with ZipFile(PUBLIC / "custody.zip") as custody:
        for name, digest in hashes.items():
            target = output / "custody" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(custody.read(name))
            check_hash(target, digest)

    historical_files = output / "historical"
    with ZipFile(history) as archive:
        archive.extractall(historical_files, [name for name in archive.namelist() if name.startswith("candidate/")])
    baseline = output / "baseline"
    baseline.mkdir()
    if retained is None:
        for path in (historical_files / "candidate").iterdir():
            (baseline / path.name).write_bytes(path.read_bytes())
    else:
        run_worker("baseline", output, historical_files / "candidate")
    candidate = output / "candidate"
    candidate.mkdir()
    server = local_server(candidate, settings, ALIAS) if retained is None else nullcontext()
    with server:
        run_worker("candidate", output, retained / "candidate" if retained else None)
    score(output, retained, revisions=REVISIONS)
    report(output, retained or output)


def stage_group(stage):
    if stage.startswith("notes-"):
        return "disclosure_review" if stage.startswith("notes-review-") else "disclosure_discovery"
    return {"statement": "statement_selection", "period": "annual_period", "money": "monetary_verification"}[
        stage.split("-", 1)[0]
    ]


def request_stages(record, alias):
    if "stages" in record:
        return [stage_group(stage) for stage in record["stages"]]
    groups = {}
    for key in ("search", "period_interpretation", "notes_interpretation"):
        for stage, entry in (record["case"][key] or {}).get("calls", {}).items():
            request = json.dumps(entry["request"] | {"model": alias}, sort_keys=True)
            group = stage_group(stage)
            if groups.setdefault(request, group) != group:
                raise ValueError(f"Historical request belongs to multiple stages at {stage}.")
    return [groups[json.dumps(call["request"], sort_keys=True)] for call in record["calls"]]


def timing_metrics(records, elapsed, order, alias):
    seconds, by_stage = {}, defaultdict(Counter)
    case_metrics = {}
    cold, later = [], []
    for question, first in order:
        key = question["case_id"]
        record, timing = records(key), elapsed(key)
        seconds[key] = timing["wall_seconds"]
        (cold if first else later).append(seconds[key])
        stages = defaultdict(Counter)
        for stage, call, event in zip(request_stages(record, alias), record["calls"], timing["requests"], strict=True):
            group = stages[stage]
            reused = bool(call.get("reused"))
            finish = call["reply"].get("finish_reason")
            group["model_wall_seconds"] += event["wall_seconds"]
            group["live_calls"] += not reused
            group["reused_replies"] += reused
            group["truncated_calls"] += not reused and finish == "length"
            group["failed_calls"] += not reused and finish not in {"stop", "length"}
        for group, counts in stages.items():
            by_stage[group].update(counts)
        notes = record["case"]["notes_interpretation"] or {}
        case_metrics[key] = {
            "first_per_filing": first, "lookup_seconds": seconds[key], "model_stages": dict(stages),
            "discovery_seconds": timing.get("discovery_seconds"), "review_seconds": timing.get("review_seconds"),
            "discovery_reused": bool(notes.get("discovery", {}).get("reused")),
        }
    return {
        "lookup_total_seconds": sum(seconds.values()),
        "lookup_median_seconds": median(seconds.values()),
        "lookup_p95_seconds": quantiles(seconds.values(), n=20, method="inclusive")[-1],
        "first_per_filing_total_seconds": sum(cold), "later_total_seconds": sum(later),
        "model_stages": dict(by_stage), "cases": case_metrics,
    }


def report(output, timing_source):
    from annual_lookup_measurement import ALIAS, require
    from whole_filing_measurement import file_inputs, read_json, read_record, save

    summary = read_record(output / "score.json.gz")
    with ZipFile(output / "custody/runner/inputs.zip") as runner:
        order = [(q, index == 0) for _, _, questions in file_inputs(runner) for index, q in enumerate(questions)]
    metrics = {}
    for arm in REVISIONS:
        timings = timing_source / arm
        if arm == "baseline":
            timings = output / "historical/candidate"
        metrics[arm] = timing_metrics(
            lambda key: read_record(output / arm / f"{key}.json.gz"),
            lambda key: read_json(timings / f"{key}-timings.json"), order, ALIAS,
        )
        metrics[arm]["startup"] = read_json(timings / "startup.json")
    before, after = (summary["cases"][arm] for arm in REVISIONS)
    evidence = ("exact_cell", "exact_interval", "exact_fiscal_year")
    losses = {field: [key for key in before if before[key][field] and not after[key][field]]
              for field in evidence}
    gains = [key for key in before if before[key]["outcome"] != "supported_answer"
             and after[key]["outcome"] == "supported_answer"]
    unsupported = [key for key in before if before[key]["outcome"] != "unsupported_abstention"
                   and after[key]["outcome"] == "unsupported_abstention"]
    gates = {
        "zero_error_gates_met": summary["zero_error_gates_met"],
        "new_supported_numeric_answer": bool(gains),
        "no_exact_evidence_losses": not any(losses.values()),
        "avnet_absence_preserved": after["AVT-2022"]["outcome"] == "grounded_abstention",
        "no_new_unsupported_abstentions": not unsupported,
        "lower_p95": metrics["candidate"]["lookup_p95_seconds"] < metrics["baseline"]["lookup_p95_seconds"],
    }
    path = output / "comparison.json"
    save(path, {
        "timings": metrics, "exact_evidence_losses": losses, "supported_answer_gains": gains,
        "new_unsupported_abstentions": unsupported, "gates": gates, "propose_fresh_evaluation": all(gates.values()),
    })
    if timing_source != output:
        require(path.read_bytes() == (timing_source / path.name).read_bytes(), "The replayed comparison differs.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--inputs", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        candidate_worker(args.inputs, args.output, args.replay)
    else:
        compare(args.output.resolve(), args.replay.resolve() if args.replay else None)


if __name__ == "__main__":
    main()
