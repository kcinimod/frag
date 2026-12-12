"""Run or replay one frozen annual-revenue verifier arm with runner custody only."""

import argparse
from contextlib import nullcontext
from hashlib import sha256
from importlib import import_module
from io import BytesIO
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from time import perf_counter
from typing import Any, cast
from uuid import uuid4
from zipfile import ZipFile
import zlib


ROOT = Path(__file__).resolve().parents[1]
PHASE = ROOT / "artifacts/phase06"
FREEZE = PHASE / "8b-verifier-holdout/freeze.json"
ARM_SOURCE = {
    "baseline": "0624ba66f947e3074ec90114285e52167be9bb77",
    "candidate": "358604ab63e42f6d7bcf3b486c9d0a626b7b2721",
}
PORTS = {"upstream": 18241, "verifier": 18242}
Record = dict[str, Any]
REQUIRED_PINS = {
    "artifacts/phase06/8b-verifier-holdout/BRIEF.md",
    "artifacts/phase06/8b-verifier-holdout/selection-receipt.json",
    "artifacts/phase06/annual_verifier_holdout.py",
    "artifacts/phase06/qwen3-4b-comparison/q4-k-m-run.json.gz",
    "artifacts/phase06/score_annual_lookup_measurement.py",
    "artifacts/phase06/score_annual_verifier_holdout.py",
    "scripts/preflight_8b_verifier_runtime.py",
    "scripts/run_annual_verifier_holdout.py",
    "uv.lock",
}


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=ROOT)


def accepted_freeze(revision: str) -> Record:
    relative = FREEZE.relative_to(ROOT).as_posix()
    freeze: Record = json.loads(git("cat-file", "blob", f"{revision}:{relative}"))
    require(freeze["issue"] == 180 and freeze["status"] == "accepted" and freeze["arms"] == ARM_SOURCE,
            "The freeze does not authorize these two verifier revisions.")
    require(freeze["environment"] == [platform.python_version(), zlib.ZLIB_RUNTIME_VERSION], "The runtime environment differs.")
    require(set(freeze["archives"]) == {"runner/inputs.zip", "scorer/expected.zip"}, "The frozen archive set differs.")
    require(REQUIRED_PINS <= freeze["files"].keys(), "The freeze is missing a required source or protocol digest.")
    for filename, digest in freeze["files"].items():
        blob = git("cat-file", "blob", f"{revision}:{filename}")
        require(sha256(blob).hexdigest() == digest, f"The frozen file differs: {filename}")
    # Let Git normalize checkout line endings before comparing the executable files.
    subprocess.run(["git", "diff", "--quiet", revision, "--", relative, *freeze["files"]], cwd=ROOT, check=True)
    return freeze


def source_snapshot(arm: str, output: Path) -> Path:
    revision = ARM_SOURCE[arm]
    files = git("ls-tree", "-r", "--name-only", revision, "artifacts/phase06").decode().splitlines()
    extra = [path for path in files if path.endswith(".py") or (
        arm == "candidate" and path.endswith(".txt") and (
            "/batch-refinement/grounded-reasons/" in path or path.endswith("/prompt-refinement/disclosure-reasons.txt")
        )
    )]
    snapshot = output / "snapshot"
    snapshot.mkdir(parents=True)
    with ZipFile(BytesIO(git("archive", "--format=zip", revision, "src", "scripts", *extra))) as archive:
        archive.extractall(snapshot)
    return snapshot


def capture_arm(
    arm: str, runner: Path, digest: str, output: Path, retained: Path | None, run_token: str,
) -> None:
    bounded = import_module("compare_bounded_disclosure_review")
    modules = import_module("whole_filing_measurement")
    notes = import_module("frag.annual_note_claims")
    claims = import_module("frag.filing_claims")
    fresh = import_module("fresh_live_lookup_evaluation")
    if retained:
        sys.addaudithook(bounded.block_sockets)
    else:
        sys.addaudithook(import_module("extraction_pilot_model").local_sockets)
    selectors = {} if retained else {
        role: import_module("revenue_selection_model").LocalSelector(port, f"{arm}-{role}-{run_token}")
        for role, port in PORTS.items()
    }
    recovery = import_module("compare_disclosure_recovery") if arm == "candidate" else None
    final = import_module("compare_remaining_disclosure_gaps") if recovery else None
    graph_system = ""
    if recovery:
        prompt = (recovery.RECORD / "disclosure-reasons.txt").read_text(encoding="utf-8").strip()
        graph_system = recovery.GRAPH_SCOPE + prompt.replace(
            "Return exactly one decide claim.", "When concluding, return exactly one decide claim.",
        )

    payload = runner.read_bytes()
    require(sha256(payload).hexdigest() == digest, "The worker received different runner bytes.")
    with ZipFile(BytesIO(payload)) as archive:
        for source, original, questions in modules.file_inputs(archive):
            discovery = notes.NoteDiscoveryCache(discoveries=final.PolicyDiscoveries(original)) if final else notes.NoteDiscoveryCache()
            cache: dict[tuple[str, str], Record] = {}
            for question in questions:
                key = question["case_id"]
                path = output / f"{key}.json.gz"
                previous = fresh.read_record(retained / path.name) if retained else None
                recorded = iter(previous["calls"] if previous else [])
                calls: list[Record] = []
                timings: list[Record] = []

                def receive(stage: str, role: str, request: Record, *, validate_batch: bool = False) -> Record:
                    alias = f"{arm}-{role}-{run_token}"
                    wire = request | {"model": alias}
                    request_sha = sha256(json.dumps(wire).encode()).hexdigest()
                    cache_key = (role, request_sha)
                    cached = cache.get(cache_key)
                    reply: Record
                    if previous:
                        saved = next(recorded)
                        require(saved["request"] == wire and saved["request_sha256"] == request_sha
                                and saved["stage"] == stage and saved["role"] == role
                                and saved["reused"] == (cached is not None), f"Replay request differs: {key}/{stage}")
                        reply = saved["reply"]
                        if cached is not None:
                            require(reply == cached, f"Replay reused a different response: {key}/{stage}")
                    elif cached is not None:
                        reply = cached
                        timings.append({"wall_seconds": 0, "server": {}})
                    else:
                        transport = modules.ModelCalls(alias, selectors[role], [])
                        reply = transport(request)
                        timings.extend(transport.timings)
                    status = "complete" if reply.get("finish_reason") == "stop" else "failed"
                    text = reply.get("content")
                    if status == "complete" and (not isinstance(text, str) or not text.strip()):
                        status = "invalid"
                    if status == "complete" and validate_batch:
                        assert recovery is not None
                        if not recovery.valid_batch(wire, reply):
                            status = "invalid_batch"
                    if status == "complete" and isinstance(text, str):
                        try:
                            parsed = json.loads(text, object_pairs_hook=claims.unique_json_keys)
                        except (ValueError, RecursionError):
                            status = "invalid"
                        else:
                            if (len(text) > 16_384 or not isinstance(parsed, dict) or set(parsed) != {"claims"}
                                    or not isinstance(parsed["claims"], list)
                                    or stage.startswith(bounded.GRAPH_STAGE) and len(parsed["claims"]) != 1):
                                status = "invalid"
                            elif role == "upstream":
                                cache.setdefault(cache_key, reply)
                    calls.append({"stage": stage, "role": role, "request_sha256": request_sha, "status": status,
                                  "request": wire, "reply": reply, "reused": cached is not None})
                    return reply

                def ask(_case_id: str, stage: str, request: Record) -> str:
                    role = "verifier" if stage.startswith("notes-review-") else "upstream"
                    batch = bool(recovery and recovery.BATCH_STAGE.fullmatch(stage)
                                 and json.loads(request["messages"][-1]["content"]).get("candidates"))
                    if recovery and stage.startswith(recovery.GRAPH_STAGE):
                        request = recovery.refined_request(graph_system, request)
                    elif batch:
                        assert recovery is not None and final is not None
                        request = recovery.refined_batch(stage, request) or request
                        request = final.qualification_instruction(request)
                    reply = receive(stage, role, request, validate_batch=batch)
                    if batch:
                        assert recovery is not None
                        if not recovery.valid_batch(request, reply):
                            retry = recovery.repair_request(request)
                            reply = receive(f"{stage}-retry", role, retry, validate_batch=True)
                            if not recovery.valid_batch(retry, reply):
                                raise recovery.InvalidModelResponse("The single disclosure batch retry did not pass validation.")
                    return cast(str, bounded.content(reply))

                started = perf_counter()
                case = bounded.candidate_lookup(source, original, question, ask, discovery, bounded.PLANNER_ALIAS, **bounded.OPTIONS)
                elapsed = perf_counter() - started
                require(next(recorded, None) is None, f"Replay left unused calls: {key}")
                modules.save(path, {"case": case, "calls": calls})
                if retained:
                    require(path.read_bytes() == (retained / path.name).read_bytes(), f"Replay case differs: {key}")
                else:
                    modules.save(path.with_name(f"{key}-timings.json"), {"wall_seconds": elapsed, "requests": timings})
                print(f"{arm} {key}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm", choices=ARM_SOURCE)
    parser.add_argument("runner", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--freeze-revision")
    parser.add_argument("--runtime-root", type=Path)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--worker-digest", help=argparse.SUPPRESS)
    parser.add_argument("--run-token", help=argparse.SUPPRESS)
    args = parser.parse_args()
    runner, output = args.runner.resolve(), args.output.resolve()
    retained = args.replay.resolve() if args.replay else None
    if args.worker_digest:
        require(bool(args.run_token), "The worker requires its parent run token.")
        sys.path.remove(str(Path(__file__).resolve().parent))
        capture_arm(args.arm, runner, args.worker_digest, output, retained, args.run_token)
        return
    if not args.freeze_revision or bool(retained) == bool(args.runtime_root):
        parser.error("Supply the accepted --freeze-revision and exactly one of --runtime-root or --replay.")
    revision = git("rev-parse", f"{args.freeze_revision}^{{commit}}").decode().strip()
    freeze = accepted_freeze(revision)
    sys.path.insert(0, str(PHASE))
    preflight = import_module("annual_verifier_holdout")
    digest = freeze["archives"]["runner/inputs.zip"]
    preflight.verify_runner_archive(runner.read_bytes(), digest)
    provenance = {"arm": args.arm, "source_revision": ARM_SOURCE[args.arm],
                  "runner_sha256": digest, "freeze_revision": revision}
    run_token = uuid4().hex
    if retained:
        previous = json.loads((retained / "run.json").read_bytes())
        require(all(previous.get(key) == value for key, value in provenance.items()), "Replay run provenance differs.")
        run_token = previous["run_token"]
    output.mkdir(parents=True, exist_ok=False)
    command = [sys.executable, "-B", __file__, args.arm, str(runner), str(output),
               "--worker-digest", digest, "--run-token", run_token]
    if retained:
        command.extend(["--replay", str(retained)])
        server_context = nullcontext()
    else:
        runtime = import_module("preflight_8b_verifier_runtime")
        aliases = {role: f"{args.arm}-{role}-{run_token}" for role in PORTS}
        server_context = runtime.runtime_pair(args.runtime_root.resolve(), output, args.arm, aliases)
    # Keep source snapshots near the checkout root for Windows prompt paths.
    snapshot = source_snapshot(args.arm, ROOT / "build" / f"s-{uuid4().hex[:8]}")
    env = os.environ | {
        "PYTHONPATH": os.pathsep.join(str(snapshot / part) for part in ("src", "scripts", "artifacts/phase06")),
        "PYTHONNOUSERSITE": "1",
    }
    with server_context as startup:
        if startup is not None:
            (output / "startup.json").write_text(json.dumps(startup, indent=2) + "\n", encoding="utf-8")
        subprocess.run(command, cwd=snapshot, env=env, check=True)
    (output / "run.json").write_text(json.dumps(provenance | {"run_token": run_token}, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
