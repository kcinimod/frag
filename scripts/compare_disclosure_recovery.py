"""Test original recognition headings and one retry against the retained full cohort."""

import argparse
from bisect import bisect_right
from contextlib import nullcontext
from dataclasses import replace
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import sys
from time import perf_counter
from zipfile import ZipFile

from compare_bounded_disclosure_review import (
    ALIAS, FREEZE_REVISION, GRAPH_STAGE, OPTIONS, PLANNER_ALIAS, PUBLIC, ROOT,
    ModelCalls, block_sockets, candidate_lookup, content, file_inputs, frozen_config,
    local_server, read_record, require, save,
)
from compare_disclosure_challenger import CHALLENGER, SETTINGS_PATH, SETTINGS_SHA, TEMPLATE_ARGS, check_hash, runtime_hashes
from compare_refined_disclosure_graph import (
    BATCH_HASHES, BATCH_INSTRUCTIONS, BATCH_STAGE, GRAPH_SCOPE, LOOKUP_REVISION, PROMPT_SHA, RECORD, refined_batch,
    refined_request,
)
from frag.annual_note_claims import (
    NOTE_HEADING, NoteDiscovery, NoteDiscoveryCache, _policy_candidates, _position, _sources,
)
from frag.bounded_disclosure_review import _original_markup
from frag.filing_claims import unique_json_keys
from frag.local_model import InvalidModelResponse
from frag.revenue_selection import filing_inventory
from refine_disclosure_batches import decisions
from score_annual_lookup_measurement import score_case

PRIOR = RECORD.parent / "full-batch-transfer" / "full-capture.zip"
PRIOR_SHA = "34378f1537e02b94c238d4969c2b024f884679671488ec99298b8045b1ec0777"
FOCUS = {"ALGN-2022", "ALGN-2023", "ALGN-2024", "WING-2022", "WING-2024"}
MARKED_HEADING = re.compile(r"<h[1-6](?:\s|>)|<(?:b|strong)(?:\s|>)|font-weight\s*:\s*(?:bold|[7-9]00)", re.I)
RECOGNITION_SECTION = re.compile(r"(?:timing of )?revenues? recognition", re.I)
CURRENT_RECOGNITION = re.compile(
    r"\b(?:we|the company)\s+recognizes?\s+revenue\b"
    r"|\brevenues?\s+(?:is|are)\s+(?:(?:then|generally)\s+)?recognized\s+(?:at|upon|when|as|over|ratably|on)\b",
    re.I,
)


class HeadingDiscoveries(dict):
    """Keep original filing discovery, with detached governing headings available as context."""

    def __init__(self, original: bytes) -> None:
        super().__init__()
        self.original = original

    def __setitem__(self, key: tuple[str, int], discovery: NoteDiscovery) -> None:
        inventory = filing_inventory(self.original)
        original = _sources(inventory, key[1])
        headings = {
            locator: source for locator, source in original.items()
            if (source.cell is None and "start" in source.locator and 0 < len(source.text) <= 100
                and (NOTE_HEADING.match(source.text)
                     or MARKED_HEADING.search(_original_markup(inventory, source))))
        }
        refs = sorted(headings, key=_position)
        positions = [_position(locator) for locator in refs]
        containers = dict(discovery.policy_containers)
        for candidate in _policy_candidates(discovery.passages, discovery.policy_containers, discovery.note_boundaries):
            if candidate.topic != "revenue_recognition" or not any(
                CURRENT_RECOGNITION.search(item.text) for item in candidate.sources.values()
            ):
                continue
            body = [_position(locator) for locator in candidate.sources]
            first, last = min(body), max(body)
            index = bisect_right(positions, first) - 1
            if index < 0 or bisect_right(positions, last) - 1 != index:
                continue
            heading = refs[index]
            note = bisect_right(discovery.note_boundaries, positions[index])
            if (heading in candidate.sources or not RECOGNITION_SECTION.fullmatch(headings[heading].text)
                    or note == 0 or note != bisect_right(discovery.note_boundaries, first)):
                continue
            first_passage = next((locator for locator in candidate.sources if locator in discovery.passages), None)
            if first_passage is not None:
                containers[first_passage] = containers.get(first_passage, {}) | {heading: headings[heading]}
        super().__setitem__(key, replace(discovery, policy_containers=containers))


def repair_request(request: dict) -> dict:
    messages = request["messages"]
    candidates = json.loads(messages[-1]["content"])["candidates"]
    extra = (
        "\n\nThe previous reply failed batch validation. Return a new claims array with exactly one claim "
        f"per candidate, in this order: {', '.join(candidates)}. An ID may appear only once. "
        "Review each candidate's evidence independently and give the decision and a short factual reason."
    )
    schema = request["response_format"]["schema"]
    claims = schema["properties"]["claims"] | {"minItems": len(candidates), "maxItems": len(candidates)}
    fmt = request["response_format"] | {"schema": schema | {"properties": schema["properties"] | {"claims": claims}}}
    body = request | {"messages": [messages[0] | {"content": messages[0]["content"] + extra}, *messages[1:]],
                      "response_format": fmt}
    return json.loads(json.dumps(body, sort_keys=True, ensure_ascii=False))


def valid_batch(request: dict, reply: dict) -> bool:
    _, error = decisions(request, reply)
    if error:
        return False
    try:
        json.loads(reply["content"], object_pairs_hook=unique_json_keys)
    except ValueError:
        return False
    return True


def run_case(source, original, question, discovery, retained, saved, server, graph_system, *, qualify=None):
    key = question["case_id"]
    prior = dict(zip(retained["stages"], retained["calls"], strict=True))
    require(len(prior) == len(retained["stages"]), f"{key} has ambiguous retained stages.")
    model = ModelCalls(ALIAS, server, saved["calls"] if saved else [])
    stages = []

    def receive(stage, request, fixed=None):
        stages.append(stage)
        matched = fixed and fixed["request"] == request | {"model": ALIAS}
        if saved:
            reply = model(request)
            if matched:
                require(model.calls[-1] == fixed | {"reused": True}, f"{key}/{stage} changed a retained reply.")
            return reply
        if matched:
            model.calls.append(fixed | {"reused": True})
            model.timings.append({"wall_seconds": 0, "server": {}, "reused": True})
            return fixed["reply"]
        return model(request)

    def ask(_, stage, request):
        fixed = prior.get(stage)
        batch = bool(BATCH_STAGE.fullmatch(stage)) and bool(
            json.loads(request["messages"][-1]["content"]).get("candidates")
        )
        if stage.startswith(GRAPH_STAGE):
            request = refined_request(graph_system, request)
        elif batch:
            request = refined_batch(stage, request) or request
            if qualify:
                request = qualify(request)
        else:
            require(fixed and fixed["request"] == request | {"model": ALIAS}, f"{key}/{stage} changed upstream.")
        reply = receive(stage, request, fixed)
        if batch and not valid_batch(request, reply):
            repair = repair_request(request)
            reply = receive(f"{stage}-retry", repair, prior.get(f"{stage}-retry"))
            if not valid_batch(repair, reply):
                raise InvalidModelResponse("The single disclosure batch retry did not pass validation.")
        return content(reply)

    started = perf_counter()
    case = candidate_lookup(source, original, question, ask, discovery, PLANNER_ALIAS, **OPTIONS)
    elapsed = perf_counter() - started
    model.finish()
    return {"case": case, "calls": model.calls, "stages": stages}, {"wall_seconds": elapsed, "requests": model.timings}


def run(output: Path, revision: str, *, focus: bool, replay: Path | None, runtime_root: Path | None,
        prior_path=PRIOR, prior_hash=PRIOR_SHA, focus_cases=FOCUS, lookup_revision=LOOKUP_REVISION,
        qualify=None, discovery_type=HeadingDiscoveries) -> None:
    subprocess.run(["git", "diff", "--exit-code", lookup_revision, "--", "src", "pyproject.toml", "uv.lock",
                    "artifacts/phase06/score_annual_lookup_measurement.py"], cwd=ROOT, check=True)
    subprocess.run(["git", "diff", "--exit-code", revision, "--", "scripts"], cwd=ROOT, check=True)
    check_hash(prior_path, prior_hash)
    check_hash(SETTINGS_PATH, SETTINGS_SHA)
    settings = read_record(SETTINGS_PATH)["settings"] | {"weights": CHALLENGER}
    for name, expected in BATCH_HASHES.items():
        text = (BATCH_INSTRUCTIONS / name).read_text(encoding="utf-8").strip()
        require(sha256(text.encode()).hexdigest() == expected, f"The pinned instruction differs for {name}.")
    prompt = (RECORD / "disclosure-reasons.txt").read_text(encoding="utf-8").strip()
    require(sha256(prompt.encode()).hexdigest() == PROMPT_SHA, "Graph instructions differ.")
    graph_system = GRAPH_SCOPE + prompt.replace("Return exactly one decide claim.", "When concluding, return exactly one decide claim.")
    _, hashes = frozen_config(FREEZE_REVISION)
    output.mkdir(parents=True)
    candidate_dir = output / "candidate"
    candidate_dir.mkdir()
    save(candidate_dir / "settings.json", settings | {"template_args": list(TEMPLATE_ARGS)})
    if replay:
        sys.addaudithook(block_sockets)
        server_context = nullcontext()
    else:
        require(runtime_root is not None, "A runtime root is required.")
        runtime = runtime_root / "build/llama-b6500-vulkan/llama-server.exe"
        require(runtime_hashes(runtime) == settings["runtime_file_sha256"], "The pinned runtime differs.")
        check_hash(runtime_root / ".frag-model/challengers" / CHALLENGER["filename"], CHALLENGER["sha256"])
        server_context = local_server(candidate_dir, settings, ALIAS, runtime_root=runtime_root, template_args=TEMPLATE_ARGS)
    with ZipFile(PUBLIC / "custody.zip") as custody:
        runner = custody.read("runner/inputs.zip")
        expected = custody.read("scorer/expected.zip")
    for name, blob in (("runner/inputs.zip", runner), ("scorer/expected.zip", expected)):
        require(sha256(blob).hexdigest() == hashes[name], f"Custody digest differs for {name}.")
    with ZipFile(BytesIO(expected)) as scorer:
        review = json.loads(scorer.read("review.json"))
    refs = {row["accession"]: row for row in review["reviews"]}
    cases = {row["case_id"]: row for row in review["expected"]}
    rows = {}
    with ZipFile(prior_path) as previous, ZipFile(BytesIO(runner)) as originals, server_context as server:
        if "score.json.gz" in previous.namelist():
            old = json.loads(gzip.decompress(previous.read("score.json.gz")))["cases"]
        else:
            earlier = json.loads(previous.read("score.json"))["cases"]
            old = {"baseline": {key: {"outcome": row["original_outcome"]} for key, row in earlier.items()},
                   "candidate": {key: row["candidate"] for key, row in earlier.items()}}
        for source, original, questions in file_inputs(originals):
            digest = source["file_sha256"]["original.htm"]
            require(sha256(original).hexdigest() == digest, "The pinned original filing differs.")
            discovery = NoteDiscoveryCache(discoveries=discovery_type(original))
            for question in questions:
                key = question["case_id"]
                if focus and key not in focus_cases:
                    continue
                print(key, flush=True)
                name = f"{key}.json.gz"
                prior = json.loads(gzip.decompress(previous.read(f"candidate/{name}")))
                saved = read_record(replay / "candidate" / name) if replay else None
                record, timing = run_case(source, original, question, discovery, prior, saved, server, graph_system, qualify=qualify)
                path = candidate_dir / name
                save(path, record)
                if replay:
                    require(path.read_bytes() == (replay / "candidate" / name).read_bytes(), f"{key} replay differs.")
                else:
                    save(candidate_dir / f"{key}-timings.json", timing)
                score = score_case(original, digest, record["case"], cases[key], refs[source["accession"]], record["calls"])
                rows[key] = {"original_outcome": old["baseline"][key]["outcome"],
                             "previous_outcome": old["candidate"][key]["outcome"], "candidate": score,
                             "retry_stages": [stage for stage in record["stages"] if stage.endswith("-retry")]}
    require(rows.keys() == (focus_cases if focus else cases.keys()), "The processed case set differs.")
    target = output / "score.json"
    save(target, {"revision": revision, "focus": focus, "cases": rows})
    if replay:
        require(target.read_bytes() == (replay / "score.json").read_bytes(), "The score replay differs.")
        print(f"All {len(rows)} case records and the score match with sockets blocked.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--focus", action="store_true")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--replay", type=Path)
    mode.add_argument("--runtime-root", type=Path)
    args = parser.parse_args()
    run(args.output, args.revision, focus=args.focus, replay=args.replay,
        runtime_root=args.runtime_root.resolve() if args.runtime_root else None)
