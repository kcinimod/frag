"""Capture or replay a system-instruction variant against the five opened #169 cases."""

import argparse
from pathlib import Path
import sys

from compare_disclosure_challenger import (
    ALIAS, CHALLENGER, EXPECTED, SETTINGS_PATH, SETTINGS_SHA, TEMPLATE_ARGS,
    ModelCalls, block_sockets, check_hash, contract, fixed_requests, local_server,
    read_json, read_record, require, runtime_hashes, save,
)


def requests(prompt: Path) -> dict:
    system = prompt.read_text(encoding="utf-8").strip()
    require(bool(system), "The system instruction is empty.")
    inputs = fixed_requests()
    for row in inputs["cases"].values():
        row["request"]["messages"][0]["content"] = system
    return inputs


def capture(prompt: Path, output: Path, runtime_root: Path) -> None:
    inputs = requests(prompt)
    check_hash(SETTINGS_PATH, SETTINGS_SHA)
    settings = read_record(SETTINGS_PATH)["settings"] | {"weights": CHALLENGER}
    runtime_root = runtime_root.resolve()
    runtime = runtime_root / "build/llama-b6500-vulkan/llama-server.exe"
    require(runtime_hashes(runtime) == settings["runtime_file_sha256"], "The frozen runtime differs.")
    check_hash(runtime_root / ".frag-model/challengers" / CHALLENGER["filename"], CHALLENGER["sha256"])
    output.mkdir(parents=True)
    save(output / "settings.json", settings | {
        "template_args": list(TEMPLATE_ARGS), "request_serialization": "sorted keys from frozen request file",
    })
    save(output / "requests.json", inputs)
    # Send the same schema property order as the original #169 capture.
    inputs = read_json(output / "requests.json")
    with local_server(output, settings, ALIAS, runtime_root=runtime_root, template_args=TEMPLATE_ARGS) as server:
        calls = ModelCalls(ALIAS, server, [])
        for case_id in inputs["order"]:
            print(case_id, flush=True)
            calls(inputs["cases"][case_id]["request"])
            save(output / f"{case_id}.json", calls.calls[-1])
            save(output / f"{case_id}-timing.json", calls.timings[-1])
        calls.finish()


def score(prompt: Path, capture_path: Path, judgments: Path, output: Path) -> None:
    sys.addaudithook(block_sockets)
    inputs = requests(prompt)
    require(read_json(capture_path / "requests.json") == inputs, "The retained requests differ.")
    reviewed = read_json(judgments)
    require(reviewed.keys() == inputs["cases"].keys(), "Every case needs an evidence judgment.")
    rows = {}
    for case_id in inputs["order"]:
        case = inputs["cases"][case_id]
        recorded = read_json(capture_path / f"{case_id}.json")
        calls = ModelCalls(ALIAS, None, [recorded])
        reply = calls(case["request"])
        calls.finish()
        claim, error = contract(case, reply)
        expected, groups = EXPECTED[case_id]
        status_matches = claim.get("status") == expected
        citations = set(claim.get("sources", []))
        required_citations = all(citations & group for group in groups)
        judgment = reviewed[case_id]
        require(isinstance(judgment["grounded"], bool) and bool(judgment["reason"].strip()),
                f"Invalid evidence judgment for {case_id}.")
        rows[case_id] = {
            "ledger": recorded, "decision": claim, "contract_error": error, "expected": expected,
            "required_citations": required_citations, "evidence_review": judgment,
            "pass": status_matches and required_citations and judgment["grounded"],
        }
    save(output, {"cases": rows, "passed": sum(row["pass"] for row in rows.values()), "total": len(rows)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("capture")
    run.add_argument("prompt", type=Path)
    run.add_argument("output", type=Path)
    run.add_argument("runtime_root", type=Path)
    replay = commands.add_parser("score")
    replay.add_argument("prompt", type=Path)
    replay.add_argument("capture", type=Path)
    replay.add_argument("judgments", type=Path)
    replay.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "capture":
        capture(args.prompt, args.output, args.runtime_root)
    else:
        score(args.prompt, args.capture, args.judgments, args.output)
