"""Capture and replay whole-filing discovery on the opened #108 originals."""

import argparse
from collections.abc import Iterator
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from zipfile import ZipFile

from expanded_extraction_holdout import json_bytes, write_new
from extraction_pilot_model import local_sockets
from revenue_selection_acceptance import runtime_hashes
from fresh_live_lookup_evaluation import PUBLIC, RECEIPT, RUNNER as CAPTION_RUNNER
from live_revenue_lookup import SETTINGS_PATH, SETTINGS_SHA
from monetary_caption_replay import TARGETS
from revenue_extraction_fresh_replay import block_sockets, hashed_bytes
from revenue_selection_model import LocalSelector, RUNTIME_FINGERPRINT, digest
from reviewed_extraction_pilot import ROOT, RUNNER, RUNNER_SHA, Record, metadata
from whole_filing_scan import DISCOVERY_POLICIES, MAX_REPLY, MODEL_ALIAS, Model, scan_filing
from frag.revenue_model_selection import InvalidModelResponse, ModelUnavailable

ABSENCE = ("NKE", 2022)
VERIFIED = ("ADSK", 2025)


def inputs(custody: Path) -> Iterator[tuple[Record, bytes, list[Record]]]:
    caption_sha = json.loads(RECEIPT.read_bytes())["archives"][CAPTION_RUNNER]
    for path, expected_sha, periods in (
        (custody / CAPTION_RUNNER, caption_sha, TARGETS | {ABSENCE[0]: {ABSENCE[1]}}),
        (RUNNER, RUNNER_SHA, {VERIFIED[0]: {VERIFIED[1]}}),
    ):
        with ZipFile(BytesIO(hashed_bytes(path, expected_sha))) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            seen: set[tuple[str, int]] = set()
            for filing in manifest["sources"]:
                years = periods.get(filing["ticker"], set())
                questions = [q for q in manifest["questions"] if q["accession"] == filing["accession"]
                             and q["fiscal_year"] in years]
                if questions:
                    seen.update((filing["ticker"], q["fiscal_year"]) for q in questions)
                    original = archive.read(filing["path"])
                    source = metadata(filing) | {"ticker": filing["ticker"]}
                    if sha256(original).hexdigest() != source["source_hash"]:
                        raise ValueError(f"The original differs from the opened manifest for {source['ticker']}.")
                    yield source, original, questions
            if seen != {(ticker, year) for ticker, years in periods.items() for year in years}:
                raise ValueError("The input archive is missing requested opened cases.")


def capture(
    directory: Path, custody: Path, model: Model, prior: Path | None,
    discovery: str | None = None, ticker_filter: str | None = None,
) -> None:
    elapsed = {}
    reused = {}
    for source, original, questions in inputs(custody):
        ticker = source["ticker"]
        if ticker_filter and ticker != ticker_filter:
            continue
        started = perf_counter()
        prior_path = prior / f"{ticker}.json.gz" if prior else None
        replies: dict[bytes, Record] = {}
        reuse_count = 0
        if prior_path and prior_path.is_file():
            prior_scan = json.loads(gzip.decompress(prior_path.read_bytes()))
            if prior_scan["original_sha256"] != source["source_hash"]:
                raise ValueError(f"The earlier scan differs from the opened original for {ticker}.")
            replies = {json_bytes(attempt["request"]): attempt["reply"]
                       for chunk in prior_scan["chunks"] if chunk["status"] == "completed"
                       for attempt in chunk["attempts"]}

        def ask(request: Record) -> Record:
            nonlocal reuse_count
            reply = replies.get(json_bytes(request))
            if reply is None:
                return model(request)
            reuse_count += 1
            return reply

        scan = scan_filing(original, ask, discovery=discovery)
        write_new(directory / f"{ticker}.json.gz", gzip.compress(json_bytes(scan), mtime=0))
        elapsed[ticker] = round(perf_counter() - started, 1)
        if prior_path and prior_path.is_file():
            reused[ticker] = {"prior_scan_sha256": digest(prior_path), "reused_requests": reuse_count}
        print(ticker, len(questions), len(scan["chunks"]), scan["coverage"], f"{elapsed[ticker]}s",
              f"reused={reuse_count}", flush=True)
    write_new(directory / "wall-seconds.json", json_bytes(elapsed))
    if reused:
        write_new(directory / "reused-requests.json", json_bytes(reused))


def live(
    directory: Path, custody: Path, settings: Record, prior: Path | None,
    discovery: str | None = None, ticker_filter: str | None = None,
) -> None:
    if prior and json.loads((prior / "settings.json").read_bytes()) != settings:
        raise ValueError("The prior scan must use the same local model and context.")
    runtime = ROOT / "build/llama-b6500-vulkan/llama-server.exe"
    weights = ROOT / ".frag-model/challengers" / settings["weights"]["filename"]
    if digest(weights) != settings["weights"]["sha256"] or runtime_hashes(runtime) != settings["runtime_file_sha256"]:
        raise ValueError("The local runtime or weights differ from the baseline.")
    port = 18208
    command = [str(runtime), "--offline", "--host", "127.0.0.1", "--port", str(port), "--alias", MODEL_ALIAS,
               "--model", str(weights), "--ctx-size", str(settings["context_tokens"]), "--threads", "4",
               "--threads-batch", "4", "--parallel", "1", "--n-gpu-layers", str(settings["gpu_layers"]),
               "--device", settings["device"]]
    sys.addaudithook(local_sockets)
    with (directory / "llama-server.log").open("wb") as log:
        process = subprocess.Popen(command, cwd=runtime.parent, stdout=log, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            selector = LocalSelector(port, MODEL_ALIAS)
            selector.wait_ready(process)
            write_new(directory / "settings.json", json_bytes(settings))

            def model(request: Record) -> Record:
                try:
                    response = selector.request("/v1/chat/completions", request)
                    if response["system_fingerprint"] != RUNTIME_FINGERPRINT or response["model"] != MODEL_ALIAS:
                        return {"error": "Local server identity mismatch.", "response": response}
                    if response["usage"]["prompt_tokens"] + MAX_REPLY > settings["context_tokens"]:
                        return {"error": "The chat prompt exceeded the reserved context budget.", "response": response}
                    choice = response["choices"][0]
                    return {"content": choice["message"]["content"], "finish_reason": choice["finish_reason"],
                            "response": response}
                except (ModelUnavailable, InvalidModelResponse, KeyError, TypeError, IndexError) as error:
                    return {"error": str(error)}

            capture(directory, custody, model, prior, discovery, ticker_filter)
        finally:
            process.terminate()
            process.wait(timeout=15)


def replay(directory: Path, custody: Path, settings: Record, retained: Path, ticker_filter: str | None = None) -> None:
    if json.loads((retained / "settings.json").read_bytes()) != settings:
        raise ValueError("The retained model settings differ from the baseline.")
    write_new(directory / "settings.json", json_bytes(settings))
    for source, original, _ in inputs(custody):
        if ticker_filter and source["ticker"] != ticker_filter:
            continue
        name = f"{source['ticker']}.json.gz"
        expected = (retained / name).read_bytes()
        history = json.loads(gzip.decompress(expected))
        attempts = iter(attempt for chunk in history["chunks"] for attempt in chunk["attempts"])

        def recorded(request: Record) -> Record:
            attempt = next(attempts)
            if request != attempt["request"]:
                raise ValueError(f"A replay request differs for {name}.")
            reply: Record = attempt["reply"]
            return reply

        scan = scan_filing(original, recorded, discovery=history.get("disclosure_discovery"))
        actual = gzip.compress(json_bytes(scan), mtime=0)
        if actual != expected or next(attempts, None) is not None:
            raise ValueError(f"Replay differs for {name}.")
        write_new(directory / name, actual)
        print(f"{name} reproduced exactly.", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--custody", type=Path, default=PUBLIC / "custody")
    parser.add_argument("--ticker", choices=sorted(TARGETS.keys() | {ABSENCE[0], VERIFIED[0]}))
    parser.add_argument("--disclosure-discovery", choices=DISCOVERY_POLICIES, help="Discovery policy for live capture.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--replay", type=Path)
    modes.add_argument("--reuse", type=Path, help="Reuse exact completed requests from an opened live run.")
    args = parser.parse_args()
    if args.replay and args.disclosure_discovery:
        parser.error("Replay uses the discovery policy pinned in the retained ledger.")
    settings = json.loads(gzip.decompress(hashed_bytes(SETTINGS_PATH, SETTINGS_SHA)))["settings"]
    args.output.mkdir(parents=True, exist_ok=False)
    if args.replay:
        sys.addaudithook(block_sockets)
        replay(args.output, args.custody, settings, args.replay, args.ticker)
    else:
        live(args.output, args.custody, settings, args.reuse, args.disclosure_discovery, args.ticker)


if __name__ == "__main__":
    main()
