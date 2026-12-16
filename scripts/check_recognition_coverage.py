"""Capture or replay the recognition-coverage check on pinned original filings."""

import argparse
from contextlib import nullcontext
import gzip
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from annual_lookup_measurement import ALIAS
from compare_targeted_notes import content
from live_revenue_lookup import SETTINGS_PATH, SETTINGS_SHA
from revenue_extraction_fresh_replay import block_sockets
from revenue_selection_acceptance import runtime_hashes
from whole_filing_measurement import ModelCalls, check_hash, file_inputs, local_server, read_json, read_record, save

from frag.annual_note_claims import _check_recognition_coverage, _sources, _targeted_discovery
from frag.filing_claims import ClaimCalls, replay_claim_call
from frag.revenue_selection import filing_inventory


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "artifacts/phase06/annual-lookup-evaluation"
CONTROLS = {"SFM-2022", "SFM-2023", "SFM-2024", "DECK-2025"}


def compare(output, runtime_root, replay, control):
    output.mkdir(parents=True)
    name = "applicable-notes-recovery" if control else "remaining-evidence"
    archive = EVIDENCE / name / "captures.zip"
    check_hash(archive, ("85630693a5e02f28b9f469fda2c7efdb89a89da779080f784fa2e860510fa74a" if control else
                         "f5cf78b9ff51b05d88c248ed2817ab4fd8217da5ee64518134377bfba4d39ca1"))
    if replay:
        sys.addaudithook(block_sockets)
        server = nullcontext()
    else:
        check_hash(SETTINGS_PATH, SETTINGS_SHA)
        settings = read_record(SETTINGS_PATH)["settings"]
        check_hash(runtime_root / ".frag-model/challengers" / settings["weights"]["filename"], settings["weights"]["sha256"])
        if runtime_hashes(runtime_root / "build/llama-b6500-vulkan/llama-server.exe") != settings["runtime_file_sha256"]:
            raise ValueError("The local review runtime differs from the pinned run.")
        server = local_server(output, settings, ALIAS, runtime_root=runtime_root)
    with (ZipFile(EVIDENCE / "custody.zip") as custody, ZipFile(BytesIO(custody.read("runner/inputs.zip"))) as runner,
          ZipFile(archive) as capture, server as selector):
        for source, original, questions in file_inputs(runner):
            targets = [question["case_id"] for question in questions if (
                question["case_id"] in CONTROLS if control else source["ticker"] == "CAVA"
            )]
            if not targets:
                continue
            inventory = filing_inventory(original)
            for key in targets:
                member = f"{'' if control else 'candidate/'}{key}.json.gz"
                case = json.loads(gzip.decompress(capture.read(member)))["case"]
                if case["original_sha256"] != inventory.original_sha256:
                    raise ValueError(f"{key} original filing differs from the baseline.")
                fact = case["lookup"]["fact"]
                statement = fact["locators"]["value"]["table"]
                discovery = _targeted_discovery(inventory, statement)
                if control:
                    decisions = case["notes_interpretation"]["outcomes"][fact["fact_id"]]["decisions"]
                    arms = (("control", decisions),)
                else:
                    available = _sources(inventory, statement)
                    refs = ["8:1195649", "8:1198621"]
                    partial = [{"status": "supported", "topic": "revenue_recognition", "sources": refs,
                                "locators": [available[ref].locator for ref in refs]}]
                    arms = (("partial", partial), ("complete", None))
                for arm, decisions in arms:
                    path = output / f"{key}-{arm}.json"
                    retained = read_json(replay / path.name) if replay else None
                    if retained:
                        calls = ClaimCalls(lambda stage, request: replay_claim_call(retained["calls"], stage, request))
                    else:
                        transport = ModelCalls(ALIAS, selector, [])
                        calls = ClaimCalls(lambda stage, request: content(transport(request)))
                    coverage, _ = _check_recognition_coverage(inventory, calls, fact, discovery, decisions, recover=False)
                    save(path, {"coverage": coverage.record(), "calls": calls.records})
                    if replay and path.read_bytes() != (replay / path.name).read_bytes():
                        raise ValueError(f"{key} replay differs from the retained coverage and calls.")
                    print(key, arm, coverage.record()["status"], coverage.missing, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--runtime-root", type=Path, default=ROOT)
    parser.add_argument("--controls", action="store_true")
    parser.add_argument("--replay", type=Path)
    args = parser.parse_args()
    compare(args.output.resolve(), args.runtime_root.resolve(), args.replay.resolve() if args.replay else None, args.controls)
