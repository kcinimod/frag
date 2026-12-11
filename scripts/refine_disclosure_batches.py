"""Capture and replay instruction variants on opened legacy disclosure batches."""

import argparse
import gzip
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from compare_disclosure_challenger import (
    ALIAS, CHALLENGER, PUBLIC, SETTINGS_PATH, SETTINGS_SHA, TEMPLATE_ARGS,
    ModelCalls, block_sockets, check_hash, local_server, read_json, read_record,
    require, runtime_hashes, save,
)

EVIDENCE = PUBLIC / "stronger-disclosure-review" / "graph-transfer" / "graph-capture.zip"
EVIDENCE_SHA = "9c75901fba53ab3425fa5535c15b5576910630fa8d13e4b1e85e4935f31d63aa"
BATCHES = {
    "avnet-basis": ("AVT-2025", "2025-2", {"3": "inapplicable", "4": "supported",
                                        "5": "supported", "6": "inapplicable"}),
    "abbvie-acquisition": ("ABBV-2024", "2024-2", {"3": "inapplicable", "4": "inapplicable",
                                                "5": "supported", "6": "inapplicable"}),
    "align-obligations": ("ALGN-2024", "2024-1", {"1": "supported", "2": "supported", "3": "supported"}),
    "align-other-measures": ("ALGN-2024", "2024-4", {"12": "supported", "13": "inapplicable",
                                                   "14": "inapplicable", "15": "inapplicable"}),
    "cdw-basis": ("CDW-2024", "2024-4", {"9": "supported", "10": "inapplicable", "11": "inapplicable",
                                      "12": "inapplicable", "13": "supported"}),
    "jacobs-coverage": ("J-2025", "2025-2", {"3": "supported", "4": "inapplicable"}),
    "xylem-other-measures": ("XYL-2024", "2024-4", {"11": "supported", "12": "inapplicable",
                                                 "14": "inapplicable", "15": "inapplicable", "16": "inapplicable"}),
    "bd-rounded": ("BDX-2025", "2025-rounded-8:1939331", {"8:1939331": "supported"}),
}


def review_instruction(request: dict, kind: str, instructions: Path) -> dict:
    system, evidence = request["messages"]
    text_path = instructions / f"{kind}.txt"
    replacement = instructions / "narrative-replacement.txt"
    candidates = json.loads(evidence["content"])["candidates"]
    topics = {candidate["topic"] for candidate in candidates.values()}
    policy = instructions / "policy.txt"
    if topics <= {"consolidation", "revenue_recognition"} and policy.is_file():
        text_path = policy
    if kind == "narrative" and replacement.is_file():
        updated = replacement.read_text(encoding="utf-8").strip()
    else:
        text = text_path.read_text(encoding="utf-8").strip()
        updated = text if kind == "rounding" else system["content"] + "\n\n" + text
    return request | {"messages": [system | {"content": updated}, evidence]}


def requests(instructions: Path) -> dict:
    check_hash(EVIDENCE, EVIDENCE_SHA)
    rows = {}
    with ZipFile(EVIDENCE) as archive:
        for key, (case, suffix, _) in BATCHES.items():
            record = json.loads(gzip.decompress(archive.read(f"candidate/{case}.json.gz")))
            stage = f"notes-review-{suffix}"
            old = record["calls"][record["stages"].index(stage)]["request"]
            kind = "rounding" if key == "bd-rounded" else "narrative"
            rows[key] = {
                "case": case, "stage": stage, "baseline": old,
                "refined": review_instruction(old, kind, instructions),
            }
    return rows


def capture(instructions: Path, output: Path, runtime_root: Path) -> None:
    inputs = requests(instructions)
    check_hash(SETTINGS_PATH, SETTINGS_SHA)
    settings = read_record(SETTINGS_PATH)["settings"] | {"weights": CHALLENGER}
    runtime_root = runtime_root.resolve()
    runtime = runtime_root / "build/llama-b6500-vulkan/llama-server.exe"
    require(runtime_hashes(runtime) == settings["runtime_file_sha256"], "The frozen runtime differs.")
    check_hash(runtime_root / ".frag-model/challengers" / CHALLENGER["filename"], CHALLENGER["sha256"])
    output.mkdir(parents=True)
    save(output / "requests.json", inputs)
    save(output / "settings.json", settings | {"template_args": list(TEMPLATE_ARGS)})
    inputs = read_json(output / "requests.json")
    with local_server(output, settings, ALIAS, runtime_root=runtime_root, template_args=TEMPLATE_ARGS) as server:
        counts = {}
        for arm in ("baseline", "refined"):
            for key, row in inputs.items():
                request = row[arm]
                prompt = server.request("/apply-template", {"messages": request["messages"]})["prompt"]
                tokens = server.request("/tokenize", {"content": prompt, "add_special": True, "parse_special": True})
                counts[f"{arm}-{key}"] = len(tokens["tokens"])
                require(len(tokens["tokens"]) + request["max_tokens"] <= settings["context_tokens"],
                        f"{arm} {key} exceeds the context budget.")
        save(output / "preflight-tokens.json", counts)
        for arm in ("baseline", "refined"):
            calls = ModelCalls(ALIAS, server, [])
            for key, row in inputs.items():
                print(arm, key, flush=True)
                calls(row[arm])
                save(output / f"{arm}-{key}.json", calls.calls[-1])
                save(output / f"{arm}-{key}-timing.json", calls.timings[-1])
            calls.finish()


def decisions(request: dict, reply: dict) -> tuple[dict, str]:
    if reply.get("finish_reason") != "stop":
        return {}, reply.get("error", "Reply did not finish normally.")
    try:
        payload = json.loads(reply["content"])
    except (KeyError, TypeError, ValueError):
        return {}, "Reply is not valid JSON."
    if not isinstance(payload, dict) or set(payload) != {"claims"} or not isinstance(payload["claims"], list):
        return {}, "Expected a claims array."
    allowed = json.loads(request["messages"][-1]["content"])["candidates"]
    results = {}
    for claim in payload["claims"]:
        if not isinstance(claim, dict) or set(claim) != {"candidate", "status", "reason"}:
            return results, "Invalid claim fields."
        key, status, reason = claim["candidate"], claim["status"], claim["reason"]
        if (not isinstance(key, str) or key not in allowed or key in results
                or status not in ("supported", "inapplicable", "unresolved", "conflicting")
                or not isinstance(reason, str) or not 0 < len(reason.strip()) <= 140):
            return results, "Invalid candidate, repeated ID, status, or reason."
        results[key] = claim
    return results, "" if results.keys() == allowed.keys() else "At least one candidate was omitted."


def score(instructions: Path, retained: Path, output: Path) -> None:
    sys.addaudithook(block_sockets)
    inputs = requests(instructions)
    require(read_json(retained / "requests.json") == inputs, "The retained requests differ.")
    rows = {}
    for key, row in inputs.items():
        expected = BATCHES[key][2]
        rows[key] = {"case": row["case"], "stage": row["stage"], "expected": expected}
        for arm in ("baseline", "refined"):
            ledger = read_json(retained / f"{arm}-{key}.json")
            calls = ModelCalls(ALIAS, None, [ledger])
            reply = calls(row[arm])
            calls.finish()
            claims, error = decisions(row[arm], reply)
            matches = [candidate for candidate, status in expected.items()
                       if claims.get(candidate, {}).get("status") == status]
            rows[key][arm] = {"decisions": claims, "coverage_error": error, "matching_statuses": matches}
    save(output, {"batches": rows, "reviewed_statuses": sum(len(config[2]) for config in BATCHES.values())})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    live = commands.add_parser("capture")
    live.add_argument("instructions", type=Path)
    live.add_argument("output", type=Path)
    live.add_argument("runtime_root", type=Path)
    replay = commands.add_parser("score")
    replay.add_argument("instructions", type=Path)
    replay.add_argument("retained", type=Path)
    replay.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "capture":
        capture(args.instructions, args.output, args.runtime_root)
    else:
        score(args.instructions, args.retained, args.output)
