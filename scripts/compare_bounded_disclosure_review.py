"""Capture or replay the #168 bounded disclosure pilot on the frozen opened cohort."""

import argparse
from collections import Counter
from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
from statistics import median, quantiles
import subprocess
import sys
from time import perf_counter
from zipfile import ZipFile

from compare_annual_gap_recovery import PLANNER_ALIAS, candidate_lookup
from compare_fiscal_period_cohort import FREEZE_REVISION, PHASE, ROOT, score

sys.path.insert(0, str(PHASE))

from annual_lookup_measurement import ALIAS, PUBLIC, frozen_config, require
from compare_targeted_notes import content
from frag import annual_note_claims, bounded_disclosure_review
from frag.annual_note_claims import NoteDiscoveryCache
from live_revenue_lookup import SETTINGS_PATH, SETTINGS_SHA, reopen_citation
from revenue_extraction_fresh_replay import block_sockets
from revenue_selection_acceptance import runtime_hashes
from whole_filing_measurement import ModelCalls, check_hash, file_inputs, local_server, read_json, read_record, save

EVIDENCE = PUBLIC / "bounded-disclosure-review"
BASELINE = "cb5279e8192489cc0a811a3446e9115ab241527e"
BASELINE_ARCHIVE_SHA = "522528ae309d731f4df11cb7e1f7160b05ed77684f4a33cf8f99f46ee107eca5"
BASELINE_SCORE_SHA = "b829697d7750d5e3934501acba88a97c2f6c2957f82b80c6068e0a17b5f35cd6"
GRAPH_STAGE = "notes-review-graph-"
OPTIONS = {
    "scoped_interval_headers": True,
    "match_tagged_fiscal_year_names": True,
    "infer_fiscal_year_names": True,
    "allow_rounded_breakdown": True,
    "bounded_disclosure_review": True,
}


def capture(
    source, original, question, output, replay, selector, discovery, graph_cache,
    graph_request=None, batch_request=None,
):
    key = question["case_id"]
    name = f"{key}.json.gz"
    baseline = read_record(output / "baseline" / name)
    legacy = (
        (stage, call) for stage, call in zip(baseline["stages"], baseline["calls"], strict=True)
        if batch_request is None or batch_request(stage, call["request"]) is None
    )
    retained = read_record(replay / "candidate" / name) if replay else None
    calls = ModelCalls(ALIAS, selector, retained["calls"] if retained else [])
    stages = []

    def ask(_, stage, request):
        stages.append(stage)
        graph_stage = stage.startswith(GRAPH_STAGE)
        batch = batch_request(stage, request) if batch_request is not None and not graph_stage else None
        if graph_request is not None and graph_stage:
            request = graph_request(request)
        if batch is not None:
            request = batch
        full_request = request | {"model": ALIAS}
        if not graph_stage and batch is None:
            saved_stage, prior = next(legacy)
            require(saved_stage == stage and prior["request"] == full_request,
                    f"{key} changed a fixed request at {stage}.")
            call = {"request": full_request, "reply": prior["reply"], "reused": True, "retained_case": key}
        else:
            cache_key = json.dumps(full_request, sort_keys=True, ensure_ascii=False)
            call = graph_cache.get(cache_key)
            if call is not None:
                call = call | {"reused": True}
        if retained:
            reply = calls(request)
            if call is not None:
                require(calls.calls[-1] == call, f"{key} changed a reused reply at {stage}.")
        elif call is not None:
            calls.calls.append(call)
            calls.timings.append({"wall_seconds": 0, "server": {}, "reused": True})
            reply = call["reply"]
        else:
            reply = calls(request)
        if (graph_stage or batch is not None) and reply.get("finish_reason") == "stop":
            graph_cache.setdefault(cache_key, calls.calls[-1])
        return content(reply)

    started = perf_counter()
    case = candidate_lookup(source, original, question, ask, discovery, PLANNER_ALIAS, **OPTIONS)
    elapsed = perf_counter() - started
    calls.finish()
    require(next(legacy, None) is None, f"{key} omitted fixed requests.")
    path = output / "candidate" / name
    save(path, {"case": case, "calls": calls.calls, "stages": stages})
    if retained:
        require(path.read_bytes() == (replay / "candidate" / name).read_bytes(), f"{key} replay differs.")
    else:
        save(path.with_name(f"{key}-timings.json"), {"wall_seconds": elapsed, "requests": calls.timings})


def report(output, timing_source, *, live_batches=False):
    measured = read_record(output / "score.json.gz")
    baseline, candidate = (measured["cases"][arm] for arm in ("baseline", "candidate"))
    require(baseline == read_record(output / "baseline-score.json.gz")["cases"]["candidate"],
            "The frozen scorer changed the #163/#164 baseline.")
    rows = {}
    with ZipFile(output / "custody/runner/inputs.zip") as runner:
        for source, original, questions in file_inputs(runner):
            for question in questions:
                key = question["case_id"]
                record = read_record(output / "candidate" / f"{key}.json.gz")
                reviews = (record["case"].get("notes_interpretation") or {}).get("bounded_reviews", [])
                opened = [locator for review in reviews for step in review["steps"]
                          for locator in step.get("returned", {}).values()]
                digest = source["file_sha256"]["original.htm"]
                for locator in opened:
                    require(isinstance(reopen_citation(original, digest, {
                        "title": "Disclosure review context", "locator": locator,
                        "original_element": "start" not in locator,
                    }), str), f"{key} graph context could not be reopened.")
                graph_calls = [call for call, stage in zip(record["calls"], record["stages"], strict=True)
                               if stage.startswith(GRAPH_STAGE)]
                rows[key] = {
                    "baseline": baseline[key]["outcome"], "candidate": candidate[key]["outcome"],
                    "baseline_stage": baseline[key]["stage"], "candidate_stage": candidate[key]["stage"],
                    "citations": candidate[key]["citations"], "reopened_citations": candidate[key]["reopened_citations"],
                    "reviews": len(reviews), "opens": sum(bool(step.get("returned")) for review in reviews
                                                          for step in review["steps"]),
                    "reopened_context_locators": len(opened),
                    "live_graph_calls": sum(not call.get("reused") for call in graph_calls),
                    "reused_graph_calls": sum(bool(call.get("reused")) for call in graph_calls),
                    "fixed_calls": len(record["calls"]) - len(graph_calls),
                }
                if live_batches:
                    batch_calls = [call for call, stage in zip(record["calls"], record["stages"], strict=True)
                                   if not stage.startswith(GRAPH_STAGE) and "retained_case" not in call]
                    rows[key].update(
                        fixed_calls=rows[key]["fixed_calls"] - len(batch_calls),
                        live_batch_calls=sum(not call.get("reused") for call in batch_calls),
                        reused_batch_calls=sum(bool(call.get("reused")) for call in batch_calls),
                    )
    timings = {}
    for arm in ("baseline", "candidate"):
        directory = output / arm if arm == "baseline" else timing_source / arm
        seconds = [read_json(directory / f"{key}-timings.json")["wall_seconds"] for key in rows]
        timings[arm] = {"total": sum(seconds), "median": median(seconds),
                        "p95": quantiles(seconds, n=20, method="inclusive")[-1],
                        "startup": read_json(directory / "startup.json")}
    outcomes = Counter(row["candidate"] for row in rows.values())
    count_fields = ("reviews", "opens", "reopened_context_locators", "live_graph_calls", "reused_graph_calls",
                    "fixed_calls") + (("live_batch_calls", "reused_batch_calls") if live_batches else ())
    save(output / "comparison.json", {
        "cases": rows, "timings_seconds": timings, "candidate_outcomes": dict(outcomes),
        "preserved_answers_and_abstentions": all(
            row["baseline"] == row["candidate"] for row in rows.values() if row["baseline"] != "evidence_gap"
        ),
        "all_answer_citations_reopened": all(row["citations"] == row["reopened_citations"] for row in rows.values()),
        "zero_error_gates_met": measured["zero_error_gates_met"] and not outcomes["unsupported_abstention"],
        "scorer_supported_resolutions": [key for key, row in rows.items() if row["baseline"] == "evidence_gap"
                                         and row["candidate"] in {"supported_answer", "grounded_abstention"}],
        "counts": {field: sum(row[field] for row in rows.values()) for field in count_fields}
        | {"cases_opening_context": sum(bool(row["opens"]) for row in rows.values())},
    })


def evaluate(
    output, replay, runtime_root, revision, *, graph_request=None, batch_request=None,
    weights=None, template_args=None,
):
    revision = subprocess.check_output(
        ["git", "rev-parse", "--verify", f"{revision}^{{commit}}"], cwd=ROOT, text=True,
    ).strip()
    subprocess.run(["git", "merge-base", "--is-ancestor", BASELINE, revision], cwd=ROOT, check=True)
    subprocess.run(
        ["git", "diff", "--exit-code", revision, "--", "src", "scripts", "pyproject.toml", "uv.lock"],
        cwd=ROOT, check=True,
    )
    for module in (annual_note_claims, bounded_disclosure_review, sys.modules["lookup_model_periods"]):
        require(Path(module.__file__).resolve().is_relative_to(ROOT),
                f"{module.__name__} was imported outside the pinned worktree.")
    _, hashes = frozen_config(FREEZE_REVISION)
    check_hash(SETTINGS_PATH, SETTINGS_SHA)
    settings = read_record(SETTINGS_PATH)["settings"]
    if weights is not None:
        settings = settings | {"weights": weights}
    history = EVIDENCE / "baseline.zip"
    check_hash(history, BASELINE_ARCHIVE_SHA)
    if replay:
        sys.addaudithook(block_sockets)
    else:
        model_weights = settings["weights"]
        check_hash(runtime_root / ".frag-model/challengers" / model_weights["filename"], model_weights["sha256"])
        runtime = runtime_root / "build/llama-b6500-vulkan/llama-server.exe"
        require(runtime_hashes(runtime) == settings["runtime_file_sha256"], "The frozen llama.cpp runtime differs.")
    output.mkdir(parents=True)
    with ZipFile(PUBLIC / "custody.zip") as custody:
        for name, digest in hashes.items():
            path = output / "custody" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(custody.read(name))
            check_hash(path, digest)
    with ZipFile(history) as archive:
        score_path = output / "baseline-score.json.gz"
        score_path.write_bytes(archive.read("score.json.gz"))
        check_hash(score_path, BASELINE_SCORE_SHA)
        baseline = output / "baseline"
        baseline.mkdir()
        for name in archive.namelist():
            if name.startswith("candidate/"):
                (baseline / Path(name).name).write_bytes(archive.read(name))
    candidate = output / "candidate"
    candidate.mkdir()
    if weights is not None:
        save(candidate / "model-settings.json", settings | {"template_args": list(template_args or ())})
    server = nullcontext() if replay else local_server(
        candidate, settings, ALIAS, runtime_root=runtime_root, template_args=template_args,
    )
    with ZipFile(output / "custody/runner/inputs.zip") as runner, server as selector:
        for source, original, questions in file_inputs(runner):
            require(sha256(original).hexdigest() == source["file_sha256"]["original.htm"], "Original filing differs.")
            discovery = NoteDiscoveryCache()
            graph_cache = {}
            for question in questions:
                capture(
                    source, original, question, output, replay, selector, discovery, graph_cache,
                    graph_request=graph_request, batch_request=batch_request,
                )
    score(output, replay, revisions={"baseline": BASELINE, "candidate": revision})
    report(output, replay or output, live_batches=batch_request is not None)
    if replay:
        require((output / "comparison.json").read_bytes() == (replay / "comparison.json").read_bytes(),
                "The replayed comparison differs.")
        print("All 40 case records, the score and the comparison match with sockets blocked.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--revision", required=True, help="Git revision of the candidate implementation.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--replay", type=Path)
    mode.add_argument("--runtime-root", type=Path)
    args = parser.parse_args()
    evaluate(args.output, args.replay, args.runtime_root, args.revision)
