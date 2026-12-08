"""Measure issue #130 on the nine #128 lookups and the Avnet absence control."""

import argparse
from collections import Counter
from contextlib import nullcontext
import gzip
from io import BytesIO
import json
from pathlib import Path
from statistics import quantiles
import sys
from time import perf_counter
from zipfile import ZipFile

from compare_fiscal_period_cohort import FREEZE_REVISION, PHASE, ROOT, interval_links
from lookup_model_periods import run

from annual_lookup_measurement import ALIAS, PUBLIC, frozen_config, require
from expanded_extraction_holdout import json_bytes
from live_revenue_lookup import SETTINGS_PATH, SETTINGS_SHA
from revenue_extraction_fresh_replay import block_sockets
from revenue_selection_acceptance import runtime_hashes
from score_annual_lookup_measurement import citation_ranges, covered, score_case
from whole_filing_measurement import ModelCalls, check_hash, file_inputs, local_server, read_json, read_record, save

from frag.annual_note_claims import NoteDiscoveryCache, _sources, _statement_references
from frag.local_model import InvalidModelResponse
from frag.lookup import GENERATION_SETTINGS
from frag.revenue_selection import filing_inventory


BASELINE_SHA = "760d78007e6db0aa7955207f75ac88bdd343e605822dde6344dd532efdb870c3"
TARGETS = {
    "SFM-2024", "SFM-2023", "SFM-2022", "AVT-2025", "AVT-2024", "AVT-2023",
    "DECK-2025", "DECK-2024", "DECK-2023",
}
ABSENCE = "AVT-2022"


def lookup(source, original, question, ask, discovery, planner_alias):
    payload = BytesIO()
    with ZipFile(payload, "w") as archive:
        archive.writestr("manifest.json", json_bytes({"sources": [source], "questions": [question]}))
        archive.writestr(source["path"], original)
    return run(
        payload.getvalue(), ask, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        note_discovery_cache=discovery, planner_alias=planner_alias,
    )[question["case_id"]]


def content(reply):
    if reply.get("finish_reason") != "stop":
        raise InvalidModelResponse(reply.get("error", "The local model did not finish the request."))
    return reply["content"]


def capture(source, original, question, output, previous, selector, discovery, reused, planner_alias):
    case_id = question["case_id"]
    path = output / f"{case_id}.json.gz"
    retained = read_record(previous / path.name) if previous else None
    calls = ModelCalls(ALIAS, selector, retained["calls"] if retained else [])
    stages = []

    def ask(_, stage, request):
        stages.append(stage)
        key = json.dumps(request, sort_keys=True, ensure_ascii=False)
        if selector is not None and key in reused:
            calls.calls.append(reused[key] | {"reused": True})
            calls.timings.append({"wall_seconds": 0, "server": {}, "reused": True})
            reply = reused[key]["reply"]
        else:
            reply = calls(request)
        reused[key] = calls.calls[-1]
        return content(reply)

    started = perf_counter()
    case = lookup(source, original, question, ask, discovery, planner_alias)
    elapsed = perf_counter() - started
    calls.finish()
    record = {"case": case, "calls": calls.calls, "stages": stages}
    save(path, record)
    if retained is not None:
        require(path.read_bytes() == (previous / path.name).read_bytes(), f"{case_id} replay differs.")
    else:
        has_notes = bool(case.get("notes_interpretation"))
        save(output / f"{case_id}-timings.json", {
            "wall_seconds": elapsed, "requests": calls.timings,
            "discovery_seconds": discovery.discovery_seconds if has_notes else 0,
            "review_seconds": discovery.review_seconds if has_notes else 0,
        })
    return record


def fixed_lookup(source, original, question, wide, candidate, discovery, planner_alias):
    """Replay baseline upstream evidence and candidate note review in one lookup."""
    wide_calls = iter(call for call, stage in zip(wide["calls"], wide["stages"], strict=True)
                      if not stage.startswith("notes-"))
    candidate_calls = iter(call for call, stage in zip(candidate["calls"], candidate["stages"], strict=True)
                           if stage.startswith("notes-"))

    def ask(_, stage, request):
        call = next(candidate_calls if stage.startswith("notes-") else wide_calls)
        require(call["request"] == request | {"model": ALIAS}, f"Fixed evidence differs at {stage}.")
        return content(call["reply"])

    result = lookup(source, original, question, ask, discovery, planner_alias)
    require(next(wide_calls, None) is None and next(candidate_calls, None) is None,
            "The fixed-evidence lookup has unused requests.")
    require(result == candidate["case"], "Fixed upstream evidence changes the measured candidate result.")
    return result


def baseline_case(archive, case_id):
    prefix = f"candidate/{case_id}"
    record = json.loads(gzip.decompress(archive.read(f"{prefix}.json.gz")))
    timing = json.loads(archive.read(f"{prefix}-timings.json"))
    ledger = (record["case"]["notes_interpretation"] or {}).get("calls", {})
    stages = {}
    for name, entry in ledger.items():
        indices = [index for index, call in enumerate(record["calls"])
                   if call["request"] == entry["request"] | {"model": ALIAS}]
        require(len(indices) == 1, f"Cannot identify historical request {case_id}/{name}.")
        stages[indices[0]] = name
    record["stages"] = [stages.get(index, "upstream") for index in range(len(record["calls"]))]
    return record, timing


def passage_coverage(record, original, reference, wide_sources=None):
    case = record["case"]
    ledger = case["notes_interpretation"]
    if ledger is None:
        return {}
    if wide_sources is None:
        locators = ledger["discovery"]["locators"].values()
    else:
        ids = {
            key for stage, call in ledger["calls"].items()
            if stage.startswith("notes-discover-") and call["status"] == "received"
            for key in json.loads(call["reply"])["claims"]
            if isinstance(key, str) and key in wide_sources
            and key in json.loads(call["request"]["messages"][1]["content"])
        }
        locators = [wide_sources[key].locator for key in ids]
    ranges = citation_ranges(original, [{"locator": locator, "original_element": True} for locator in locators])
    return {
        item["id"]: all(covered(original, span, ranges) for span in [item["heading_span"], *item["spans"]])
        for item in reference["disclosures"]
        if item["judgment"] == "required" and case["fiscal_year"] in item["years"]
    }


def score(record, source, original, question, reference, wide_sources=None):
    case = record["case"]
    return score_case(original, source["file_sha256"]["original.htm"], case, question, reference, record["calls"]) | {
        "intervals": interval_links(original, case, reference),
        "discovery_coverage": passage_coverage(record, original, reference, wide_sources),
        "discovery_reused": bool((case["notes_interpretation"] or {}).get("discovery", {}).get("reused")),
    }


def metrics(record, timing):
    stages = {"discovery": Counter(), "review": Counter()}
    for stage, call, event in zip(record["stages"], record["calls"], timing["requests"], strict=True):
        if not stage.startswith("notes-"):
            continue
        group = stages["review" if stage.startswith("notes-review-") else "discovery"]
        reused = bool(call.get("reused"))
        finish = call["reply"].get("finish_reason")
        group["model_seconds"] += event["wall_seconds"]
        group["calls"] += not reused
        group["reused"] += reused
        group["truncated"] += not reused and finish == "length"
        group["failed"] += not reused and finish not in {"stop", "length"}
    return {"lookup_seconds": timing["wall_seconds"]} | {
        stage: dict(group) | {
            "model_seconds": group["model_seconds"],
            "stage_elapsed_seconds": timing.get(f"{stage}_seconds"),
        }
        for stage, group in stages.items()
    }


def summary(rows):
    targets = [rows[key] for key in sorted(TARGETS)]
    return {
        "lookup_p95_seconds": quantiles([row["lookup_seconds"] for row in targets], n=20, method="inclusive")[-1],
        "discovery_model_seconds": sum(row["discovery"]["model_seconds"] for row in targets),
        "review_model_seconds": sum(row["review"]["model_seconds"] for row in targets),
        **{f"{stage}_elapsed_seconds": (
            sum(row[stage]["stage_elapsed_seconds"] for row in targets)
            if all(row[stage]["stage_elapsed_seconds"] is not None for row in targets) else None
        ) for stage in ("discovery", "review")},
    }


def fixed_evidence(wider, targeted):
    def observation(case):
        fact = case["lookup"]["fact"]
        if fact is None:
            return None
        return {
            key: value for key, value in fact.items()
            if key not in {"status", "applicable_notes", "applicable_notes_gap", "corroborating_fiscal_year_sources"}
        } | {"unresolved_requirements": [item for item in fact["unresolved_requirements"] if item != "applicable_notes"]}

    return (
        all(wider[key] == targeted[key] for key in ("selection", "period_interpretation", "statement_periods"))
        and wider["lookup"]["original_cell"] == targeted["lookup"]["original_cell"]
        and observation(wider) == observation(targeted)
    )


def compare(output, previous):
    _, hashes = frozen_config(FREEZE_REVISION)
    baseline = PUBLIC / "fiscal-period-regression/captures.zip"
    check_hash(baseline, BASELINE_SHA)
    check_hash(SETTINGS_PATH, SETTINGS_SHA)
    settings = read_record(SETTINGS_PATH)["settings"]
    if previous is None:
        check_hash(ROOT / ".frag-model/challengers" / settings["weights"]["filename"], settings["weights"]["sha256"])
        require(runtime_hashes(ROOT / "build/llama-b6500-vulkan/llama-server.exe") == settings["runtime_file_sha256"],
                "Local runtime differs from #128.")
    else:
        sys.addaudithook(block_sockets)
    output.mkdir(parents=True, exist_ok=False)
    # The lookup uses a deterministic planner. Preserve its request metadata
    # independently of the active local profile on the replay machine.
    config = (read_json(previous / "capture-configuration.json") if previous
              else {"planner_alias": GENERATION_SETTINGS["model"]})
    planner_alias = config["planner_alias"]
    save(output / "capture-configuration.json", config)
    results, before_times, after_times = {}, {}, {}
    with ZipFile(PUBLIC / "custody.zip") as custody, ZipFile(baseline) as historical:
        for path, digest in hashes.items():
            target = output / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(custody.read(path))
            check_hash(target, digest)
        with ZipFile(output / "runner/inputs.zip") as runner, ZipFile(output / "scorer/expected.zip") as expected:
            independent = {item["accession"]: item for item in json.loads(expected.read("review.json"))["reviews"]}
            server = local_server(output, settings, ALIAS) if previous is None else nullcontext()
            with server as selector:
                for source, original, questions in file_inputs(runner):
                    questions = [q for q in questions if q["case_id"] in TARGETS | {ABSENCE}]
                    if not questions:
                        continue
                    discovery, fixed_discovery, reused = NoteDiscoveryCache(), NoteDiscoveryCache(), {}
                    inventory = filing_inventory(original)
                    reference = independent[source["accession"]]
                    wide_sources = None
                    for question in questions:
                        key = question["case_id"]
                        wide, timing = baseline_case(historical, key)
                        candidate = capture(source, original, question, output, previous, selector, discovery, reused,
                                            planner_alias)
                        fixed_lookup(source, original, question, wide, candidate, fixed_discovery, planner_alias)
                        fact = wide["case"]["lookup"]["fact"]
                        if fact and wide_sources is None:
                            table = fact["locators"]["value"]["table"]
                            wide_sources = _statement_references(inventory, table) | _sources(inventory, table)
                        results[key] = {
                            "wider_scan": score(wide, source, original, question, reference, wide_sources),
                            "targeted": score(candidate, source, original, question, reference),
                            "fixed_original_evidence": fixed_evidence(wide["case"], candidate["case"]),
                        }
                        before_times[key] = metrics(wide, timing)
                        if previous is None:
                            after_times[key] = metrics(candidate, read_json(output / f"{key}-timings.json"))
    require(results.keys() == TARGETS | {ABSENCE}, "The comparison has missing target or control cases.")
    targets = [results[key]["targeted"] for key in sorted(TARGETS)]
    gates = {
        "fixed_original_evidence": all(result["fixed_original_evidence"] for result in results.values()),
        "supports_new_numeric_answer": any(result["outcome"] == "supported_answer" for result in targets),
        "preserves_exact_fiscal_years": all(result["exact_fiscal_year"] for result in targets),
        "preserves_avnet_absence": results[ABSENCE]["targeted"]["outcome"] == "grounded_abstention",
        "zero_incorrect_fiscal_years": all(link["correct_fiscal_year"] is not False
                                          for row in results.values() for link in row["targeted"]["links"]),
        "zero_incorrect_or_unsupported_numeric_answers": all(
            row["targeted"]["outcome"] not in {"incorrect_numeric", "unsupported_numeric"} for row in results.values()
        ),
    }
    save(output / "score.json.gz", {"cases": results, "baseline_sha256": BASELINE_SHA, "inputs": hashes,
                                    "settings_sha256": SETTINGS_SHA, "gates": gates})
    print(json.dumps(gates, indent=2), flush=True)
    if previous is not None:
        require((output / "score.json.gz").read_bytes() == (previous / "score.json.gz").read_bytes(),
                "Socket-blocked score differs from the live score.")
        print("All 10 lookup records and the score match byte for byte with sockets blocked.", flush=True)
    else:
        timings = {
            name: {"cases": rows, "summary": summary(rows)}
            for name, rows in (("wider_scan", before_times), ("targeted", after_times))
        }
        wider, targeted = (timings[name]["summary"] for name in ("wider_scan", "targeted"))
        timings["gates"] = {
            "lower_lookup_p95": targeted["lookup_p95_seconds"] < wider["lookup_p95_seconds"],
            "lower_disclosure_model_seconds": (
                targeted["review_model_seconds"] + targeted["discovery_model_seconds"]
                < wider["review_model_seconds"] + wider["discovery_model_seconds"]
            ),
            "lower_disclosure_wall_seconds": (
                targeted["review_elapsed_seconds"] + targeted["discovery_elapsed_seconds"]
                < wider["review_model_seconds"] + wider["discovery_model_seconds"]
            ),
        }
        save(output / "timings.json", timings)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--replay", type=Path)
    args = parser.parse_args()
    compare(args.output.resolve(), args.replay.resolve() if args.replay else None)


if __name__ == "__main__":
    main()
