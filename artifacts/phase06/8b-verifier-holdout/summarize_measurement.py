"""Summarize the complete paired holdout capture and attest to byte-identical replay."""

import argparse
from collections import Counter
import gzip
from hashlib import file_digest
import json
from pathlib import Path
from statistics import median, quantiles
from typing import Any
from zipfile import ZipFile


ARMS = ("baseline", "candidate")
Record = dict[str, Any]


def read_json(path: Path) -> Record:
    value: Record = json.loads(path.read_bytes())
    return value


def digest(path: Path) -> str:
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def summarize_arm(live: Path, replay: Path, rows: Record, case_order: list[str]) -> Record:
    expected = {f"{case}.json.gz" for case in case_order}
    for arm_directory in (live, replay):
        if {path.name for path in arm_directory.glob("*.json.gz")} != expected:
            raise ValueError(f"Case record set differs from the runner manifest in {arm_directory}.")
    cases: Record = {}
    totals: Counter[str] = Counter(dict.fromkeys((
        "live_upstream", "live_verifier", "reused_upstream", "failed", "timeouts", "invalid", "invalid_batch", "retries",
    ), 0))
    selection_stops: Counter[str] = Counter()
    answer_reasons: Counter[str] = Counter()
    durations = []
    digests = {}
    for case in case_order:
        record = live / f"{case}.json.gz"
        replayed = replay / record.name
        payload = record.read_bytes()
        if payload != replayed.read_bytes():
            raise ValueError(f"Replay differs for {live.name}/{case}.")
        digests[record.name] = digest(record)
        captured = json.loads(gzip.decompress(payload))
        timing_path = live / f"{case}-timings.json"
        timing = read_json(timing_path)
        calls = captured["calls"]
        if len(calls) != len(timing["requests"]):
            raise ValueError(f"Timing ledger differs for {live.name}/{case}.")
        counters: Counter[str] = Counter()
        failures = []
        for call in calls:
            if call["reused"]:
                if call["role"] != "upstream" or call["status"] != "complete":
                    raise ValueError(f"Ineligible reuse in {live.name}/{case}.")
                counters["reused_upstream"] += 1
                continue
            counters[f'live_{call["role"]}'] += 1
            counters["retries"] += int(call["stage"].endswith("-retry"))
            status = call["status"]
            if status != "complete":
                if status not in {"failed", "invalid", "invalid_batch"}:
                    raise ValueError(f"Unknown request status: {status}.")
                counters[status] += 1
                reply = call["reply"]
                error = str(reply.get("error", "")).casefold()
                timeout = "timed out" in error or "timeout" in error
                counters["timeouts"] += int(timeout)
                failures.append({
                    "stage": call["stage"],
                    "role": call["role"],
                    "status": status,
                    "timeout": timeout,
                    "finish_reason": reply.get("finish_reason"),
                    "request_sha256": call["request_sha256"],
                })
        totals.update(counters)
        row = rows[case]
        if (row["model_calls"] != counters["live_upstream"] + counters["live_verifier"]
                or row["reused_model_replies"] != counters["reused_upstream"]
                or row["model_call_failures"] != counters["failed"]):
            raise ValueError(f"Scorer and capture request counts disagree for {live.name}/{case}.")
        durations.append(timing["wall_seconds"])
        lookup = captured["case"]
        selection_stop = lookup.get("selection_stop")
        answer_reason = lookup["lookup"]["answer"].get("reason")
        selection_stops[selection_stop or "none"] += 1
        answer_reasons[answer_reason or "none"] += 1
        cases[case] = {
            "wall_seconds": timing["wall_seconds"],
            "calls": dict(counters),
            "failed_attempts": failures,
            "selection_stop": selection_stop,
            "answer_reason": answer_reason,
            "last_request_stage": calls[-1]["stage"] if calls else None,
            "last_request_status": calls[-1]["status"] if calls else None,
        }
    run = live / "run.json"
    if run.read_bytes() != (replay / run.name).read_bytes():
        raise ValueError(f"Replay run provenance differs for {live.name}.")
    digests[run.name] = digest(run)
    live_only = sorted(path for path in live.iterdir() if path.is_file() and path.name not in digests)
    startup = read_json(live / "startup.json")
    return {
        "requests": dict(totals),
        "lookup_stops": {"selection": dict(selection_stops), "answer": dict(answer_reasons)},
        "latency_seconds": {
            "case_count": len(durations),
            "p50": median(durations),
            "p95_inclusive": quantiles(durations, n=100, method="inclusive")[94],
            "lookup_total": sum(durations),
            "startup_total": sum(row["startup_seconds"] for row in startup.values()),
            "upstream_startup": startup["upstream"]["startup_seconds"],
            "verifier_startup": startup["verifier"]["startup_seconds"],
        },
        "citations": {
            field: sum(rows[case][field] for case in case_order) for field in ("citations", "reopened_citations")
        },
        "deterministic_sha256": digests,
        "live_only_sha256": {path.name: digest(path) for path in live_only},
        "cases": cases,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runner", type=Path)
    parser.add_argument("measurement", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    measurement = args.measurement
    score_path = measurement / "score.json"
    if score_path.read_bytes() != (measurement / "replay/score.json").read_bytes():
        raise ValueError("The paired scores differ between live capture and offline replay.")
    score = read_json(score_path)
    if digest(args.runner) != score["archive_sha256"]["runner/inputs.zip"]:
        raise ValueError("The summary received a different runner archive than the scorer.")
    with ZipFile(args.runner) as archive:
        case_order = [row["case_id"] for row in json.loads(archive.read("manifest.json"))["questions"]]
    if len(case_order) != 40 or len(set(case_order)) != 40:
        raise ValueError("The runner manifest must contain forty distinct cases.")
    summary = {
        "freeze_revision": score["freeze_revision"],
        "score_sha256": digest(score_path),
        "case_order": case_order,
        "arms": {
            arm: summarize_arm(measurement / arm, measurement / "replay" / arm, score["cases"][arm], case_order)
            for arm in ARMS
        },
    }
    with args.output.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(summary, output, indent=2, sort_keys=True)
        output.write("\n")


if __name__ == "__main__":
    main()
