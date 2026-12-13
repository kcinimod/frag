"""Capture or replay the opened annual revenue cohort at a pinned revision."""

import argparse
from contextlib import ExitStack, nullcontext
from importlib import import_module
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch
from uuid import uuid4

import run_annual_verifier_holdout as frozen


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
        frozen.capture_arm(ARM, runner, runner_digest, output, retained, token)


def capture(
    revision: str, runner: Path, output: Path, retained: Path | None, runtime_root: Path | None,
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
    if retained is not None:
        previous = json.loads((retained / "run.json").read_bytes())
        frozen.require(
            all(previous.get(key) == value for key, value in provenance.items()),
            "The retained capture has different provenance.",
        )
        token = previous["run_token"]
    with patch.dict(frozen.ARM_SOURCE, {ARM: provenance["source_revision"]}):
        snapshot = frozen.source_snapshot(ARM, frozen.ROOT / "build" / f"s-{uuid4().hex[:8]}")
    output.mkdir(parents=True)
    (output / "run.json").write_text(
        json.dumps(provenance | {"run_token": token}, indent=2) + "\n", encoding="utf-8",
    )
    command = [
        sys.executable, "-B", str(Path(__file__).resolve()), revision, str(runner), str(output),
        "--worker-digest", runner_digest, "--run-token", token,
    ]
    if retained is not None:
        command.extend(["--replay", str(retained)])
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
    expected = {f"{question['case_id']}.json.gz" for question in manifest["questions"]}
    frozen.require({path.name for path in output.glob("*.json.gz")} == expected, "Capture case coverage differs.")
    print(f"Completed {len(expected)} cases.", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("runner", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--runtime-root", type=Path)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--worker-digest", help=argparse.SUPPRESS)
    parser.add_argument("--run-token", help=argparse.SUPPRESS)
    args = parser.parse_args()
    runner, output = args.runner.resolve(), args.output.resolve()
    retained = args.replay.resolve() if args.replay else None
    if args.worker_digest:
        frozen.require(bool(args.run_token), "The worker requires its parent run token.")
        worker(args.revision, runner, output, retained, args.worker_digest, args.run_token)
        return
    if bool(retained) == bool(args.runtime_root):
        parser.error("Supply exactly one of --runtime-root or --replay.")
    capture(args.revision, runner, output, retained, args.runtime_root.resolve() if args.runtime_root else None)


if __name__ == "__main__":
    main()
