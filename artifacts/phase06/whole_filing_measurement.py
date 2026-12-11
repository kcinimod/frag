"""Run #110 from the committed evaluation freeze, or replay without sockets."""

import argparse
from collections import defaultdict
from collections.abc import Callable
from contextlib import contextmanager
import gzip
from io import BytesIO
import json
from pathlib import Path
import platform
import subprocess
import sys
from time import perf_counter
from zipfile import ZipFile
import zlib

from fresh_live_lookup_evaluation import (
    PHASE, ROOT, RUNNER, SCORER, check_hash, digest, git, read_json, read_record,
    require, source_environment, worker,
)

PUBLIC = PHASE / "whole-filing-measurement"
FREEZE = PUBLIC / "freeze.json"
ARMS = ("baseline", "scan")
BASELINE_ALIAS = "frag-layout-guidance"


def save(path: Path, value: dict) -> None:
    from expanded_extraction_holdout import json_bytes, write_new

    payload = json_bytes(value)
    write_new(path, gzip.compress(payload, mtime=0) if path.suffix == ".gz" else payload)


def file_inputs(archive: ZipFile):
    manifest = json.loads(archive.read("manifest.json"))
    by_accession = defaultdict(list)
    for question in manifest["questions"]:
        by_accession[question["accession"]].append(question)
    for source in manifest["sources"]:
        yield source, archive.read(source["path"]), by_accession[source["accession"]]


def baseline_case(source, original, question, ask):
    from expanded_extraction_holdout import json_bytes
    from live_revenue_lookup import run

    # The baseline's public entry point takes a runner archive. A single case
    # gives the same requests and measures the baseline's per-question cost.
    payload = BytesIO()
    with ZipFile(payload, "w") as archive:
        archive.writestr("manifest.json", json_bytes({"sources": [source], "questions": [question]}))
        archive.writestr(source["path"], original)
    try:
        return run(payload.getvalue(), ask)[question["case_id"]]
    except BaselineRequestFailed as error:
        from autodesk_notes_replay import standalone_lookups
        from frag.revenue_selection import selection_stop
        from live_revenue_lookup import deterministic_lookup_record, reopen_citation
        from reviewed_extraction_pilot import metadata

        details = metadata(source)
        selection = selection_stop("model_request_failed", str(error))
        lookups = standalone_lookups(original, details, selection, [question], render_citation=reopen_citation)
        return {
            "ticker": source["ticker"], "original_sha256": details["source_hash"],
            "fiscal_year": question["fiscal_year"], "search": None, "selection": None,
            "selection_stop": selection["stop"], "diagnostics": selection["diagnostics"],
            "statement_periods": None, "discovered": [], "assessment": {"decisions": [], "gaps": []},
            "lookup": deterministic_lookup_record(lookups[question["case_id"]]), "citation_excerpts": {},
        }


class BaselineRequestFailed(ValueError):
    """The frozen baseline stops when a required model call fails."""


@contextmanager
def local_server(
    directory: Path, settings: dict, alias: str, *, runtime_root: Path = ROOT,
    template_args: tuple[str, ...] | None = None,
):
    from extraction_pilot_model import local_sockets
    from revenue_selection_model import LocalSelector

    runtime = runtime_root / "build/llama-b6500-vulkan/llama-server.exe"
    weights = runtime_root / ".frag-model/challengers" / settings["weights"]["filename"]
    port = 18210
    command = [
        str(runtime), "--offline", "--host", "127.0.0.1", "--port", str(port), "--alias", alias,
        "--model", str(weights), "--ctx-size", str(settings["context_tokens"]), "--threads", "4",
        "--threads-batch", "4", "--parallel", "1", "--n-gpu-layers", str(settings["gpu_layers"]),
        "--device", settings["device"], *(template_args or ()),
    ]
    if template_args is not None:
        save(directory / "server-command.json", {"command": command})
    sys.addaudithook(local_sockets)
    started = perf_counter()
    with (directory / "llama-server.log").open("wb") as log:
        process = subprocess.Popen(command, cwd=runtime.parent, stdout=log, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            selector = LocalSelector(port, alias)
            selector.wait_ready(process)
            save(directory / "startup.json", {"wall_seconds": perf_counter() - started})
            yield selector
        finally:
            process.terminate()
            process.wait(timeout=15)


class ModelCalls:
    def __init__(self, alias: str, selector, retained: list[dict]) -> None:
        self.alias = alias
        self.selector = selector
        self.retained = iter(retained)
        self.calls: list[dict] = []
        self.timings: list[dict] = []

    def __call__(self, request: dict) -> dict:
        from frag.revenue_model_selection import InvalidModelResponse, ModelUnavailable
        from revenue_selection_model import RUNTIME_FINGERPRINT

        request = request | {"model": self.alias}
        if self.selector is None:
            call = next(self.retained)
            require(call["request"] == request, "Replay request differs.")
            self.calls.append(call)
            return call["reply"]
        started = perf_counter()
        try:
            response = self.selector.request("/v1/chat/completions", request)
            timing = response.get("timings", {})
            response = {key: value for key, value in response.items() if key != "timings"}
            reply = {"response": response}
            if response["model"] != self.alias or response["system_fingerprint"] != RUNTIME_FINGERPRINT:
                reply["error"] = "Local server identity mismatch."
            elif response["usage"]["prompt_tokens"] + request["max_tokens"] > 8192:
                reply["error"] = "The chat prompt exceeded the reserved context budget."
            else:
                choice = response["choices"][0]
                reply.update(content=choice["message"]["content"], finish_reason=choice["finish_reason"])
        except (ModelUnavailable, InvalidModelResponse, KeyError, TypeError, IndexError) as error:
            timing = {}
            reply = {"error": str(error)}
        self.timings.append({"wall_seconds": perf_counter() - started, "server": timing})
        self.calls.append({"request": request, "reply": reply})
        return reply

    def finish(self) -> None:
        require(next(self.retained, None) is None, "Replay has unused requests.")


def scan_filing(source, original, questions, ask: Callable, discovery: str):
    from frag.revenue_selection import filing_inventory
    from reviewed_extraction_pilot import metadata
    from whole_filing_scan import scan_inventory
    from whole_filing_verification import lookup_filing

    inventory = filing_inventory(original)
    scan = scan_inventory(inventory, ask, discovery=discovery)
    return {"scan": scan, "cases": lookup_filing(inventory, original, metadata(source), questions, scan)}


def run_filing(arm, source, original, questions, retained, selector, freeze):
    started = perf_counter()
    alias = freeze["arms"][arm]["alias"]
    if arm == "scan":
        prior = ([attempt for chunk in retained["scan"]["chunks"] for attempt in chunk["attempts"]]
                 if retained else [])
        calls = ModelCalls(alias, selector, prior)
        result = scan_filing(source, original, questions, calls, freeze["arms"][arm]["disclosure_discovery"])
        calls.finish()
        timings = {"requests": calls.timings, "allocation": "one scan shared across all filing questions"}
    else:
        result = {"cases": {}, "calls": {}}
        question_timings = {}
        for question in questions:
            case_id = question["case_id"]
            calls = ModelCalls(alias, selector, retained["calls"][case_id] if retained else [])
            query_start = perf_counter()

            def ask(_case, _stage, request):
                reply = calls(request)
                if reply.get("finish_reason") != "stop":
                    raise BaselineRequestFailed(reply.get("error", "The baseline did not finish."))
                return reply["content"]

            result["cases"][case_id] = baseline_case(source, original, question, ask)
            calls.finish()
            result["calls"][case_id] = calls.calls
            question_timings[case_id] = {"wall_seconds": perf_counter() - query_start, "requests": calls.timings}
        timings = {"questions": question_timings}
    timings["wall_seconds"] = perf_counter() - started
    return result, timings


def capture(arm, runner, output, retained, freeze, selector=None):
    for source, original, questions in file_inputs(runner):
        name = f"{source['accession']}.json.gz"
        previous = read_record(retained / name) if retained else None
        result, timings = run_filing(arm, source, original, questions, previous, selector, freeze)
        save(output / name, result)
        if retained:
            check_hash(output / name, digest(retained / name))
        else:
            save(output / f"{source['accession']}-timings.json", timings)
        print(arm, source["ticker"], f"{timings['wall_seconds']:.1f}s", flush=True)


def preflight(custody, output, revision, replay):
    freeze = read_json(FREEZE)
    require(FREEZE.read_bytes() == git("show", f"{revision}:{FREEZE.relative_to(ROOT).as_posix()}"),
            "The evaluation freeze differs from its committed version.")
    require(not git("diff", "--name-only", revision, "--", ":(glob)artifacts/**.py", ":(glob)artifacts/**/*.py"),
            "The runner or scorer differs from the committed freeze.")
    for name, expected in freeze["files"].items():
        check_hash(ROOT / name, expected)
    require([platform.python_version(), zlib.ZLIB_RUNTIME_VERSION] == freeze["replay_environment"],
            "Python or zlib differs from the replay freeze.")
    output.mkdir(parents=True, exist_ok=False)
    env = source_environment(freeze["package_revision"], output / "pinned")
    worker([__file__, str(custody), str(output), "--worker", "audit", *([] if replay else ["--live"])], env)
    return env


def run_worker(custody, output, task, replay, live):
    from revenue_extraction_fresh_replay import block_sockets

    freeze = read_json(FREEZE)
    if task == "audit":
        from prepare_fresh_live_lookup import WHOLE_FILING, WHOLE_FILING_PROTOCOL, verify_archives
        from revenue_selection_acceptance import runtime_hashes

        sys.addaudithook(block_sockets)
        if live:
            settings = freeze["settings"]
            weights = settings["weights"]
            check_hash(ROOT / ".frag-model/challengers" / weights["filename"], weights["sha256"])
            require(runtime_hashes(ROOT / "build/llama-b6500-vulkan/llama-server.exe")
                    == settings["runtime_file_sha256"], "Local runtime differs from freeze.")
        receipt = verify_archives(custody, WHOLE_FILING / "receipt.json", WHOLE_FILING_PROTOCOL)
        require(receipt["archives"] == freeze["archives"], "Cohort archives differ from the evaluation freeze.")
        print("Custody audit verified.", flush=True)
        return
    if task == "score":
        from score_whole_filing_measurement import score

        sys.addaudithook(block_sockets)
        check_hash(custody / RUNNER, freeze["archives"][RUNNER])
        check_hash(custody / SCORER, freeze["archives"][SCORER])
        with ZipFile(custody / RUNNER) as runner, ZipFile(custody / SCORER) as scorer:
            save(output / "score.json.gz", score(runner, scorer, output))
        if replay:
            check_hash(output / "score.json.gz", digest(replay / "score.json.gz"))
        return

    # Each discovery worker only receives the runner archive path.
    check_hash(custody, freeze["archives"][RUNNER])
    output.mkdir()
    with ZipFile(custody) as runner:
        if replay:
            sys.addaudithook(block_sockets)
            capture(task, runner, output, replay, freeze)
        else:
            with local_server(output, freeze["settings"], freeze["arms"][task]["alias"]) as selector:
                capture(task, runner, output, None, freeze, selector)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("custody", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--freeze-revision")
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--worker", choices=(*ARMS, "audit", "score"), help=argparse.SUPPRESS)
    parser.add_argument("--live", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    custody, output = args.custody.resolve(), args.output.resolve()
    replay = args.replay.resolve() if args.replay else None
    if args.worker:
        run_worker(custody, output, args.worker, replay, args.live)
        return
    if not args.freeze_revision:
        parser.error("--freeze-revision is required")
    env = preflight(custody, output, args.freeze_revision, replay)
    if args.preflight:
        return
    for arm in ARMS:
        worker([__file__, str(custody / RUNNER), str(output / arm), "--worker", arm,
                *(["--replay", str(replay / arm)] if replay else [])], env)
    worker([__file__, str(custody), str(output), "--worker", "score",
            *(["--replay", str(replay)] if replay else [])], env)


if __name__ == "__main__":
    main()
