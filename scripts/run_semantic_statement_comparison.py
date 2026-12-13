"""Capture or replay the opened annual revenue cohort at a pinned revision."""

import argparse
from contextlib import ExitStack, nullcontext
from hashlib import sha256
from importlib import import_module
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from unittest.mock import patch
from uuid import uuid4

import run_annual_verifier_holdout as frozen
from semantic_statement_transport import RetainedTransport


FREEZE_REVISION = "e9da31eca373f055f7ac323a2c67dab4b7decce0"
BASELINE_REVISION = "358604ab63e42f6d7bcf3b486c9d0a626b7b2721"
IMPLEMENTATION_BASE = "a7868268db000710f61d75fd17f25973db0f3444"
ARM = "candidate"
UPSTREAM_DEVICE = "Vulkan0"
VERIFIER_DEVICE = "Vulkan1"


def require_semantic_revision(revision: str) -> None:
    frozen.require(revision != IMPLEMENTATION_BASE, "The semantic candidate must contain changes after the baseline.")
    try:
        frozen.git("merge-base", "--is-ancestor", IMPLEMENTATION_BASE, revision)
    except subprocess.CalledProcessError as error:
        raise ValueError("The semantic candidate must descend from the implementation baseline.") from error


def worker(
    revision: str, runner: Path, output: Path, retained: Path | None, runner_digest: str, token: str,
    reuse_live: Path | None = None, reuse_recorded_outcomes: bool = False,
) -> None:
    # Import the pinned candidate's modules via its snapshot PYTHONPATH.
    sys.path.pop(0)
    if retained is not None:
        sys.addaudithook(import_module("revenue_extraction_fresh_replay").block_sockets)
    with ExitStack() as overrides:
        if revision != BASELINE_REVISION:
            bounded = import_module("compare_bounded_disclosure_review")
            overrides.enter_context(patch.dict(bounded.OPTIONS, {"semantic_statement_review": True}))
        if retained is None:
            selection = import_module("revenue_selection_model")
            request = selection.LocalSelector.request

            def without_deadline(self, path, payload=None, **kwargs):
                if path == "/v1/chat/completions":
                    kwargs["timeout"] = None
                return request(self, path, payload, **kwargs)

            overrides.enter_context(patch.object(selection.LocalSelector, "request", without_deadline))
        if reuse_live is not None:
            fingerprint = selection.RUNTIME_FINGERPRINT if reuse_recorded_outcomes else None
            overrides.enter_context(reuse_transport(reuse_live, output, token, fingerprint))
        frozen.capture_arm(ARM, runner, runner_digest, output, retained, token)


def reuse_transport(prior: Path, output: Path, token: str, fingerprint: str | None = None) -> ExitStack:
    bounded = import_module("compare_bounded_disclosure_review")
    recovery = import_module("compare_disclosure_recovery")
    measurement = import_module("whole_filing_measurement")
    original_lookup = bounded.candidate_lookup
    original_repair = recovery.repair_request
    original_call = measurement.ModelCalls.__call__
    result = ExitStack()
    with result:
        journal = result.enter_context((output / "transport-provenance.jsonl").open("x", encoding="utf-8"))

        def record(event: frozen.Record) -> None:
            journal.write(json.dumps(event) + "\n")
            journal.flush()

        transport = RetainedTransport(prior, measurement.read_record, record,
                                      {role: f"{ARM}-{role}-{token}" for role in frozen.PORTS},
                                      fingerprint=fingerprint)

        def lookup(*args, **kwargs):
            return transport.lookup(original_lookup, *args, **kwargs)

        def repair(request):
            return transport.repair(original_repair, request)

        def model_call(self, request):
            return transport.call(original_call, self, request)

        result.enter_context(patch.object(bounded, "candidate_lookup", lookup))
        result.enter_context(patch.object(recovery, "repair_request", repair))
        result.enter_context(patch.object(measurement.ModelCalls, "__call__", model_call))
        return result.pop_all()


def reuse_provenance(
    prior: Path, expected_files: set[str], provenance: frozen.Record, revision: str,
    *, reuse_recorded_outcomes: bool = False,
) -> tuple[str, frozen.Record]:
    frozen.require({path.name for path in prior.glob("*.json.gz") if path.is_file()} == expected_files,
                   "The first capture must contain every frozen case record.")
    payload = (prior / "run.json").read_bytes()
    previous = json.loads(payload)
    shared_fields = set(provenance) - {"source_revision"}
    frozen.require(shared_fields <= previous.keys() and all(previous[key] == provenance[key] for key in shared_fields)
                   and ("reuse_live" in previous) == reuse_recorded_outcomes,
                   "The source capture has different run provenance for this reuse mode.")
    previous_revision = previous.get("source_revision")
    frozen.require(isinstance(previous_revision, str) and re.fullmatch(r"[0-9a-f]{40}", previous_revision) is not None
                   and previous_revision != revision, "The first capture must identify an earlier source revision.")
    require_semantic_revision(previous_revision)
    try:
        frozen.git("merge-base", "--is-ancestor", previous_revision, revision)
    except subprocess.CalledProcessError as error:
        raise ValueError("The corrected revision does not descend from the first capture.") from error
    token = previous.get("run_token")
    frozen.require(isinstance(token, str) and re.fullmatch(r"[0-9a-f]{32}", token) is not None,
                   "The first capture has no valid run token.")
    record_hashes = {name: sha256((prior / name).read_bytes()).hexdigest() for name in sorted(expected_files)}
    receipt = {
        "capture": str(prior), "source_revision": previous_revision, "run_sha256": sha256(payload).hexdigest(),
        "cases_sha256": sha256(json.dumps(record_hashes).encode()).hexdigest(),
    }
    if reuse_recorded_outcomes:
        nested = previous["reuse_live"]
        journal = prior / "transport-provenance.jsonl"
        frozen.require(isinstance(nested, dict) and "reuse_recorded_outcomes" not in nested
                       and all(isinstance(nested.get(key), str)
                               for key in ("capture", "source_revision", "run_sha256", "cases_sha256"))
                       and journal.is_file(), "Recorded outcomes require a complete exact-reuse source capture.")
        receipt.update(reuse_recorded_outcomes=True, journal_sha256=sha256(journal.read_bytes()).hexdigest())
    return token, receipt


def capture(
    revision: str, runner: Path, output: Path, retained: Path | None, runtime_root: Path | None,
    reuse_live: Path | None = None, reuse_recorded_outcomes: bool = False,
) -> None:
    freeze = frozen.accepted_freeze(FREEZE_REVISION)
    sys.path[:0] = [str(frozen.PHASE)]
    runner_digest = freeze["archives"]["runner/inputs.zip"]
    manifest = import_module("annual_verifier_holdout").verify_runner_archive(runner.read_bytes(), runner_digest)
    revision = frozen.git("rev-parse", f"{revision}^{{commit}}").decode().strip()
    frozen.require(retained is not None or revision != BASELINE_REVISION,
                   "Use the retained baseline capture for historical replay.")
    provenance = {
        "arm": ARM,
        "source_revision": revision,
        "runner_sha256": runner_digest,
        "freeze_revision": FREEZE_REVISION,
        "request_timeout_seconds": None,
        "upstream_device": UPSTREAM_DEVICE,
        "verifier_device": VERIFIER_DEVICE,
    }
    if revision != BASELINE_REVISION:
        require_semantic_revision(revision)
        provenance["semantic_statement_review"] = True
    token = uuid4().hex
    expected = {f"{question['case_id']}.json.gz" for question in manifest["questions"]}
    replay_journal = None
    if retained is not None:
        previous = json.loads((retained / "run.json").read_bytes())
        frozen.require(
            all(previous.get(key) == value for key, value in provenance.items()),
            "The retained capture has different provenance.",
        )
        token = previous["run_token"]
        journal = retained / "transport-provenance.jsonl"
        frozen.require(("reuse_live" in previous) == journal.is_file(),
                       "The retained capture has inconsistent mixed transport provenance.")
        if "reuse_live" in previous:
            provenance["reuse_live"] = previous["reuse_live"]
            replay_journal = journal.read_bytes()
    if reuse_live is not None:
        token, prior_receipt = reuse_provenance(
            reuse_live, expected, provenance, revision, reuse_recorded_outcomes=reuse_recorded_outcomes,
        )
        provenance["reuse_live"] = prior_receipt
    with patch.dict(frozen.ARM_SOURCE, {ARM: provenance["source_revision"]}):
        snapshot = frozen.source_snapshot(ARM, frozen.ROOT / "build" / f"s-{uuid4().hex[:8]}")
    output.mkdir(parents=True)
    (output / "run.json").write_text(
        json.dumps(provenance | {"run_token": token}, indent=2) + "\n", encoding="utf-8",
    )
    if replay_journal is not None:
        (output / "transport-provenance.jsonl").write_bytes(replay_journal)
    command = [
        sys.executable, "-B", str(Path(__file__).resolve()), revision, str(runner), str(output),
        "--worker-digest", runner_digest, "--run-token", token,
    ]
    if retained is not None:
        command.extend(["--replay", str(retained)])
    if reuse_live is not None:
        command.extend(["--reuse-live", str(reuse_live)])
    if reuse_recorded_outcomes:
        command.append("--reuse-recorded-outcomes")
    env = os.environ | {
        "PYTHONPATH": os.pathsep.join(str(snapshot / path) for path in ("src", "scripts", "artifacts/phase06")),
        "PYTHONNOUSERSITE": "1",
    }
    servers = nullcontext()
    runtime_patch = nullcontext()
    if runtime_root is not None:
        runtime = import_module("preflight_8b_verifier_runtime")
        sys.addaudithook(import_module("extraction_pilot_model").local_sockets)
        ready_server = runtime.ready_server

        def place_upstream(executable, weights, directory, alias, port, context, device, layers, template=()):
            if port == runtime.UPSTREAM_PORT:
                frozen.require((device, layers) == ("none", 0), "The frozen upstream settings differ.")
                device, layers = UPSTREAM_DEVICE, 99
            else:
                frozen.require((device, layers) == (VERIFIER_DEVICE, 99), "The verifier placement differs.")
            return ready_server(executable, weights, directory, alias, port, context, device, layers, template)

        runtime_patch = patch.object(runtime, "ready_server", place_upstream)
        aliases = {role: f"{ARM}-{role}-{token}" for role in frozen.PORTS}
        servers = runtime.runtime_pair(runtime_root, output, ARM, aliases)
    with runtime_patch, servers as startup:
        if startup is not None:
            (output / "startup.json").write_text(json.dumps(startup, indent=2) + "\n", encoding="utf-8")
        subprocess.run(command, cwd=snapshot, env=env, check=True)
    frozen.require({path.name for path in output.glob("*.json.gz")} == expected, "Capture case coverage differs.")
    print(f"Completed {len(expected)} cases.", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("runner", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--runtime-root", type=Path)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--reuse-live", type=Path, help="Reuse exact completed responses from the first live capture.")
    parser.add_argument("--reuse-recorded-outcomes", action="store_true",
                        help="Reuse exact genuine model outcomes from the verified mixed capture.")
    parser.add_argument("--worker-digest", help=argparse.SUPPRESS)
    parser.add_argument("--run-token", help=argparse.SUPPRESS)
    args = parser.parse_args()
    runner, output = args.runner.resolve(), args.output.resolve()
    retained = args.replay.resolve() if args.replay else None
    reuse_live = args.reuse_live.resolve() if args.reuse_live else None
    if reuse_live is not None and (retained is not None or not (args.worker_digest or args.runtime_root)):
        parser.error("--reuse-live requires live capture with --runtime-root.")
    if args.reuse_recorded_outcomes and reuse_live is None:
        parser.error("--reuse-recorded-outcomes requires --reuse-live.")
    if args.worker_digest:
        frozen.require(bool(args.run_token), "The worker requires its parent run token.")
        worker(args.revision, runner, output, retained, args.worker_digest, args.run_token,
               reuse_live, args.reuse_recorded_outcomes)
        return
    if bool(retained) == bool(args.runtime_root):
        parser.error("Supply exactly one of --runtime-root or --replay.")
    capture(args.revision, runner, output, retained, args.runtime_root.resolve() if args.runtime_root else None,
            reuse_live, args.reuse_recorded_outcomes)


if __name__ == "__main__":
    main()
