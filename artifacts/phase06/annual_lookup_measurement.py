"""Capture or replay issue #124 through the two pinned annual lookup entry points."""

import argparse
from contextlib import nullcontext
from io import BytesIO
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from time import perf_counter
from zipfile import ZipFile
import zlib


PHASE = Path(__file__).resolve().parent
ROOT = PHASE.parents[1]
PUBLIC = PHASE / "annual-lookup-evaluation"
ARMS = ("baseline", "candidate")
ALIAS = "frag-layout-guidance"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def single_lookup(source, original, question, ask):
    from expanded_extraction_holdout import json_bytes
    from lookup_model_periods import run

    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr("manifest.json", json_bytes({"sources": [source], "questions": [question]}))
        archive.writestr(source["path"], original)
    results = run(buffer.getvalue(), ask, model_statements=True, model_money=True, model_notes=True,
                  include_selection_evidence=True)
    return results[question["case_id"]]


def capture(arm, runner, output, retained, live):
    from frag.local_model import InvalidModelResponse
    from revenue_extraction_fresh_replay import block_sockets
    from revenue_selection_model import LocalSelector
    from whole_filing_measurement import BaselineRequestFailed, ModelCalls, baseline_case, file_inputs, read_record, save

    require(bool(retained) != live, "Capture requires either the local server or retained requests.")
    if not live:
        sys.addaudithook(block_sockets)
    selector = LocalSelector(18210, ALIAS) if live else None
    evaluate = baseline_case if arm == "baseline" else single_lookup
    with ZipFile(runner) as archive:
        for source, original, questions in file_inputs(archive):
            used_requests = {}
            for question in questions:
                case_id = question["case_id"]
                path = output / f"{case_id}.json.gz"
                previous = retained / path.name if retained else None
                calls = ModelCalls(ALIAS, selector, read_record(previous)["calls"] if previous else [])
                started = perf_counter()

                def ask(_case_id, _stage, request):
                    key = json.dumps(request, sort_keys=True, ensure_ascii=False)
                    if live and key in used_requests:
                        reused = used_requests[key] | {"reused": True}
                        calls.calls.append(reused)
                        calls.timings.append({"wall_seconds": 0, "server": {}, "reused": True})
                        reply = reused["reply"]
                    else:
                        reply = calls(request)
                    used_requests[key] = calls.calls[-1]
                    if reply.get("finish_reason") != "stop":
                        error = reply.get("error", "The local model did not finish the request.")
                        raise (BaselineRequestFailed if arm == "baseline" else InvalidModelResponse)(error)
                    return reply["content"]

                case = evaluate(source, original, question, ask)
                elapsed = perf_counter() - started
                calls.finish()
                save(path, {"case": case, "calls": calls.calls})
                if previous:
                    require(path.read_bytes() == previous.read_bytes(), f"{arm}/{case_id} replay differs.")
                else:
                    save(output / f"{case_id}-timings.json", {"wall_seconds": elapsed, "requests": calls.timings})
                print(arm, case_id, flush=True)


def frozen_config(revision):
    from whole_filing_measurement import check_hash, git, read_json

    freeze_path = PUBLIC / "freeze.json"
    freeze = read_json(freeze_path)
    require(freeze_path.read_bytes() == git("cat-file", "blob", f"{revision}:{freeze_path.relative_to(ROOT).as_posix()}"),
            "The evaluation freeze differs from its committed revision.")
    require(freeze["environment"] == [platform.python_version(), zlib.ZLIB_RUNTIME_VERSION],
            "Python or zlib differs from the run freeze.")
    for file in freeze["files"]:
        path = ROOT / file
        require(path.read_bytes() == git("cat-file", "blob", f"{freeze['candidate']}:{file}"),
                f"{file} differs from the candidate revision.")
    check_hash(PUBLIC / "receipt.json", freeze["receipt_sha256"])
    return freeze, read_json(PUBLIC / "receipt.json")["archives"]


def run_arm(arm, runner, output, retained, revision):
    from live_revenue_lookup import SETTINGS_PATH, SETTINGS_SHA
    from revenue_selection_acceptance import runtime_hashes
    from whole_filing_measurement import check_hash, git, local_server, read_record

    freeze, archives = frozen_config(revision)
    check_hash(runner, archives["runner/inputs.zip"])
    check_hash(SETTINGS_PATH, SETTINGS_SHA)
    settings = read_record(SETTINGS_PATH)["settings"]
    if retained is None:
        check_hash(ROOT / ".frag-model/challengers" / settings["weights"]["filename"], settings["weights"]["sha256"])
        runtime = ROOT / "build/llama-b6500-vulkan/llama-server.exe"
        require(runtime_hashes(runtime) == settings["runtime_file_sha256"], "Local runtime differs from the freeze.")
    output.mkdir(parents=True, exist_ok=False)
    snapshot = output / "snapshot"
    with ZipFile(BytesIO(git("archive", "--format=zip", freeze[arm]))) as archive:
        archive.extractall(snapshot)
    env = os.environ | {
        "PYTHONPATH": os.pathsep.join(str(snapshot / subdir) for subdir in ("src", "artifacts/phase06", "scripts")),
        "PYTHONNOUSERSITE": "1",
    }
    command = [sys.executable, __file__, arm, str(runner), str(output), "--worker"]
    if retained:
        command.extend(["--replay", str(retained)])
    with local_server(output, settings, ALIAS) if retained is None else nullcontext():
        subprocess.run(command, cwd=snapshot, env=env, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm", choices=ARMS)
    parser.add_argument("runner", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--freeze-revision")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    runner, output = args.runner.resolve(), args.output.resolve()
    retained = args.replay.resolve() if args.replay else None
    if args.worker:
        # Import the implementation and artifact modules from the worker's snapshot.
        sys.path.remove(str(PHASE))
        capture(args.arm, runner, output, retained, retained is None)
    else:
        if not args.freeze_revision:
            parser.error("--freeze-revision is required")
        run_arm(args.arm, runner, output, retained, args.freeze_revision)


if __name__ == "__main__":
    main()
