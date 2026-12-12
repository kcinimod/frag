"""Verify the pinned #180 runtime and check startup without sending prompts."""

import argparse
from collections.abc import Iterator
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from typing import Any
from uuid import uuid4

from compare_disclosure_challenger import CHALLENGER, TEMPLATE_ARGS
from extraction_pilot_model import local_sockets
from fresh_live_lookup_evaluation import check_hash, read_record
from live_revenue_lookup import SETTINGS_PATH, SETTINGS_SHA
from revenue_selection_acceptance import runtime_hashes
from revenue_selection_model import LocalSelector


UPSTREAM_PORT = 18241
VERIFIER_PORT = 18242


@contextmanager
def ready_server(
    runtime: Path, weights: Path, output: Path, alias: str, port: int,
    context_tokens: int, device: str, gpu_layers: int, template: tuple[str, ...] = (),
) -> Iterator[dict[str, float | list[str]]]:
    command = [
        str(runtime), "--offline", "--host", "127.0.0.1", "--port", str(port),
        "--alias", alias, "--model", str(weights), "--ctx-size", str(context_tokens),
        "--threads", "4", "--threads-batch", "4", "--parallel", "1",
        "--n-gpu-layers", str(gpu_layers), "--device", device, *template,
    ]
    log_path = output / f"{alias}.log"
    started = perf_counter()
    with log_path.open("wb") as log:
        process = subprocess.Popen(
            command, cwd=runtime.parent, stdout=log, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            LocalSelector(port, alias).wait_ready(process)
            yield {"command": command, "startup_seconds": perf_counter() - started}
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


@contextmanager
def runtime_pair(root: Path, output: Path, arm: str, aliases: dict[str, str]) -> Iterator[dict[str, Any]]:
    check_hash(SETTINGS_PATH, SETTINGS_SHA)
    settings = read_record(SETTINGS_PATH)["settings"]
    runtime = root / "build/llama-b6500-vulkan/llama-server.exe"
    if runtime_hashes(runtime) != settings["runtime_file_sha256"]:
        raise ValueError("The local llama.cpp runtime differs from the pinned binaries.")

    model_dir = root / ".frag-model/challengers"
    baseline = model_dir / settings["weights"]["filename"]
    challenger = model_dir / CHALLENGER["filename"]
    check_hash(baseline, settings["weights"]["sha256"])
    check_hash(challenger, CHALLENGER["sha256"])
    context_tokens = settings["context_tokens"]
    verifier, template = (baseline, ()) if arm == "baseline" else (challenger, TEMPLATE_ARGS)
    with ready_server(
        runtime, baseline, output, aliases["upstream"], UPSTREAM_PORT, context_tokens, "none", 0,
    ) as upstream:
        with ready_server(
            runtime, verifier, output, aliases["verifier"], VERIFIER_PORT, context_tokens,
            settings["device"], settings["gpu_layers"], template,
        ) as review:
            yield {"upstream": upstream, "verifier": review}


def preflight(root: Path, output: Path) -> None:
    output.mkdir(parents=True)
    sys.addaudithook(local_sockets)
    result = {}
    for arm in ("baseline", "candidate"):
        nonce = uuid4().hex
        aliases = {role: f"{arm}-{role}-{nonce}" for role in ("upstream", "verifier")}
        with runtime_pair(root, output, arm, aliases) as startup:
            result[arm] = startup
            print(f"{arm}: upstream and verifier are ready", flush=True)
    (output / "startup.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-root", required=True, type=Path)
    parser.add_argument("output", type=Path)
    arguments = parser.parse_args()
    preflight(arguments.runtime_root.resolve(), arguments.output.resolve())
