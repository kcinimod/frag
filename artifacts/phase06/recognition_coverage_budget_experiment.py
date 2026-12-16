"""Replay #207 with only the recognition coverage character rejection disabled."""

import argparse
from contextlib import nullcontext
import gzip
from hashlib import sha256
import inspect
from io import BytesIO
import json
from pathlib import Path
import sys
from unittest.mock import patch
from zipfile import ZipFile

import semantic_disclosure_recovery_experiment as step3


frozen = step3.frozen
measurement = frozen.measurement
CAP = 11_000
ARCHIVE_SHA = "f5cf78b9ff51b05d88c248ed2817ab4fd8217da5ee64518134377bfba4d39ca1"
OPTIONS = {"scoped_interval_headers": True, "match_tagged_fiscal_year_names": True}


def without_gate(original):
    source = inspect.getsource(original)
    check = "    if len(json.dumps(evidence, ensure_ascii=False)) > 11_000:\n        return None\n"
    frozen.require(source.count(check) == 1, "The frozen character gate changed.")
    namespace = {}
    exec(compile(source.replace(check, ""), inspect.getfile(original), "exec"), original.__globals__, namespace)
    return namespace["_request"]


class CoverageRequests:
    def __init__(self, selector, context_tokens, recorded=None):
        self.selector = selector
        self.context_tokens = context_tokens
        self.saved = iter(recorded or [])
        self.transport = measurement.ModelCalls(frozen.ALIAS, selector, [])
        self.records = []

    def call(self, stage, request):
        expected = request | {"model": frozen.ALIAS}
        if self.selector is None:
            receipt = next(self.saved)
            frozen.require(receipt["stage"] == stage and receipt["request"] == expected,
                           f"Coverage replay request changed at {stage}.")
        else:
            formatted = self.selector.request("/apply-template", {"messages": request["messages"]})["prompt"]
            tokenized = self.selector.request("/tokenize", {
                "content": formatted, "add_special": True, "parse_special": True,
            })["tokens"]
            prompt_tokens, reserve = len(tokenized), request["max_tokens"]
            receipt = {
                "stage": stage, "request": expected, "formatted_prompt": formatted,
                "prompt_tokens_before_inference": prompt_tokens, "output_reservation": reserve,
                "context_tokens": self.context_tokens,
            }
            if prompt_tokens + reserve <= self.context_tokens:
                reply = self.transport(request)
                response = reply.get("response", {})
                usage = response.get("usage", {})
                receipt.update(reply=reply, usage=usage, inferred=True)
            else:
                receipt.update(inferred=False, usage={}, reply={"error": "Formatted prompt exceeds context budget."})
        self.records.append(receipt)
        return receipt["reply"]

    def finish(self):
        frozen.require(next(self.saved, None) is None, "Unused recorded coverage request.")
        for receipt in self.records:
            if receipt["usage"]:
                frozen.require(receipt["usage"]["prompt_tokens"] == receipt["prompt_tokens_before_inference"],
                               f"Formatted prompt token count differs at {receipt['stage']}.")


def run_target(source, original, question, saved, notes, statement_module, cache, gate, coverage):
    fixed = iter(zip(saved["stages"], saved["calls"], strict=True))
    attempts, stages, calls = [], [], []
    module = sys.modules["frag.recognition_coverage"]

    def request(model, stage, system, evidence, properties, maximum):
        attempts.append({"stage": stage, "characters": len(json.dumps(evidence, ensure_ascii=False))})
        return gate(model, stage, system, evidence, properties, maximum)

    def ask(_, stage, payload):
        if stage.startswith("notes-coverage-"):
            frozen.require(coverage is not None, "A frozen target unexpectedly reached the model.")
            reply = coverage.call(stage, payload)
            call = {"request": payload | {"model": frozen.ALIAS}, "reply": reply}
        else:
            known_stage, call = next(fixed)
            frozen.require((stage, payload | {"model": frozen.ALIAS}) == (known_stage, call["request"]),
                           f"{question['case_id']}: frozen noncoverage request changed at {stage}.")
        stages.append(stage)
        calls.append(call)
        return frozen.content(call["reply"])

    def interpret(inventory, evidence, model, fiscal_year, **kwargs):
        return notes.interpret_notes(inventory, evidence, model, fiscal_year,
                                     **(kwargs | {"require_recognition_coverage": True,
                                                  "bounded_disclosure_review": True}))

    with patch.object(statement_module, "interpret_notes", interpret), patch.object(module, "_request", request):
        case = frozen.candidate_lookup(source, original, question, ask, cache, frozen.PLANNER_ALIAS, **OPTIONS)
    frozen.require(next(fixed, None) is None, "Unused frozen request.")
    for key in ("original_sha256", "selection", "period_interpretation", "statement_periods"):
        frozen.require(case[key] == saved["case"][key], f"Upstream evidence changed at {key}.")
    frozen.require(case["lookup"]["original_cell"] == saved["case"]["lookup"]["original_cell"],
                   "The original cell changed.")
    record = {"case": case, "calls": calls, "stages": stages, "reused_note_calls": []}
    if coverage is None:
        frozen.require(record == saved, "The character-gated baseline did not reproduce.")
    else:
        coverage.finish()
    return record, attempts


def run_cava_controls(output, controls, runner_data, notes, gate, trial_gate):
    from frag.filing_claims import ClaimCalls, replay_claim_call
    from frag.revenue_selection import filing_inventory
    from live_revenue_lookup import reopen_citation

    module = sys.modules["frag.recognition_coverage"]
    expected = measurement.read_json(controls / "summary.json")
    with ZipFile(BytesIO(runner_data)) as runner:
        originals = {source["file_sha256"]["original.htm"]: original
                     for source, original, _ in measurement.file_inputs(runner)
                     if source["ticker"] == "CAVA"}
    results = {}
    for case_id in expected:
        control = measurement.read_json(controls / f"{case_id}.json")
        saved = control["coverage_calls"]
        first = json.loads(next(iter(saved.values()))["request"]["messages"][1]["content"])
        digest = control["original_sha256"]
        original = originals[digest]
        frozen.require(sha256(original).hexdigest() == digest, "The CAVA original differs from the freeze.")
        inventory = filing_inventory(original)
        statement = next(c["locator"]["table"] for c in control["answer"]["citations"] if c["id"] == "revenue")
        sources = notes._sources(inventory, statement)
        policies = {ref: sources[ref] for ref in first["policies"]}
        for request in (gate, trial_gate):
            model = ClaimCalls(lambda stage, payload: replay_claim_call(saved, stage, payload))
            with patch.object(module, "_request", request):
                verdict = module.check_coverage(model, first["observation"], first["streams"], policies).record()
            frozen.require(model.records == saved, f"{case_id}: the recorded control requests or replies changed.")
            frozen.require(verdict == control["coverage"], f"{case_id}: coverage verdict changed.")
        reopened = {citation["id"]: reopen_citation(original, digest, citation)
                    for citation in control["answer"]["citations"]}
        frozen.require(all(isinstance(excerpt, str) for excerpt in reopened.values()),
                       f"{case_id}: an original citation could not be reopened.")
        frozen.require(reopened.keys() == control["citation_excerpts"].keys()
                       and all(sorted(excerpt.splitlines()) == sorted(control["citation_excerpts"][key].splitlines())
                               for key, excerpt in reopened.items()),
                       f"{case_id}: original citation text changed.")
        answer = control["answer"]["status"]
        frozen.require((answer == "answered") == (not verdict["missing"]), f"{case_id}: answer and coverage conflict.")
        row = {"answer": answer, "calls": len(saved), "citations_reopened": len(reopened),
               "missing": verdict["missing"]}
        frozen.require(row == expected[case_id], f"{case_id}: the control score changed.")
        results[case_id] = control
    measurement.save(output / "cava-controls.json", results)


def run(output, verifier, retained, replay):
    output.mkdir(parents=True)
    measurement.ROOT = frozen.WORKSPACE
    contract = measurement.read_json(retained / "contract.json")
    for name, digest in contract.items():
        measurement.check_hash(verifier / f"src/frag/{name}.py", digest)
    notes, statement_module = step3.load_note_contract(verifier)
    gate = sys.modules["frag.recognition_coverage"]._request
    trial_gate = without_gate(gate)
    measurement.check_hash(frozen.SETTINGS_PATH, frozen.SETTINGS_SHA)
    settings = measurement.read_record(frozen.SETTINGS_PATH)["settings"]
    context = settings["context_tokens"]
    if replay:
        sys.addaudithook(frozen.block_sockets)
    else:
        weights = frozen.WORKSPACE / ".frag-model/challengers" / settings["weights"]["filename"]
        measurement.check_hash(weights, settings["weights"]["sha256"])
        frozen.require(frozen.runtime_hashes(frozen.RUNTIME) == settings["runtime_file_sha256"],
                       "The local review runtime differs from the freeze.")
    archive = frozen.EVIDENCE / "remaining-evidence/captures.zip"
    measurement.check_hash(archive, ARCHIVE_SHA)
    server = nullcontext() if replay else measurement.local_server(output, settings, frozen.ALIAS)
    pairs, evidence = {}, {}
    with ZipFile(archive) as captures, ZipFile(frozen.EVIDENCE / "custody.zip") as custody:
        runner_data = custody.read("runner/inputs.zip")
        scorer_data = custody.read("scorer/expected.zip")
        with server as selector, ZipFile(BytesIO(runner_data)) as runner:
            for source, original, questions in measurement.file_inputs(runner):
                if source["ticker"] not in {"HEI", "J"}:
                    continue
                frozen.require(sha256(original).hexdigest() == source["file_sha256"]["original.htm"],
                               "The original filing differs from the freeze.")
                baseline_cache, trial_cache = notes.NoteDiscoveryCache(), notes.NoteDiscoveryCache()
                for question in questions:
                    case_id = question["case_id"]
                    saved_path = retained / "control" / f"{case_id}.json.gz"
                    if not saved_path.exists():
                        continue
                    saved = measurement.read_record(saved_path)
                    historical = json.loads(gzip.decompress(captures.read(f"candidate/{case_id}.json.gz")))
                    baseline, rejected = run_target(source, original, question, saved, notes, statement_module,
                                                    baseline_cache, gate, None)
                    previous = measurement.read_json(replay / f"{case_id}-coverage.json") if replay else None
                    coverage = CoverageRequests(selector, context, previous["requests"] if previous else None)
                    trial, attempts = run_target(source, original, question, saved, notes, statement_module,
                                                 trial_cache, trial_gate, coverage)
                    frozen.require(baseline == saved and rejected and rejected[0]["characters"] > CAP
                                   and attempts[0] == rejected[0], "The trial changed the initial coverage evidence.")
                    pairs[case_id] = (historical, trial)
                    lookup = trial["case"]["lookup"]
                    fact = lookup["fact"]
                    evidence[case_id] = {"baseline_attempts": rejected, "trial_attempts": attempts,
                                         "requests": coverage.records, "coverage": fact["recognition_coverage"],
                                         "answer": lookup["answer"], "original_sha256": sha256(original).hexdigest(),
                                         "citation_excerpts": trial["case"]["citation_excerpts"]}
                    measurement.save(output / f"{case_id}-coverage.json", evidence[case_id])
                    measurement.save(output / f"{case_id}.json.gz", trial)
                    print(case_id, lookup["answer"]["status"], fact["recognition_coverage"]["status"],
                          [(row["stage"], row["prompt_tokens_before_inference"]) for row in coverage.records], flush=True)
        frozen.require(len(pairs) == 6, "The target cohort must contain six cases.")
        frozen.score(output, runner_data, scorer_data, pairs)
        run_cava_controls(output, retained.parents[1] / "cava-controls", runner_data, notes, gate, trial_gate)
    measurement.save(output / "contract.json", {
        "context_tokens": context, "review_fingerprint": settings["runtime_file_sha256"], "weights": settings["weights"],
        "verifier": contract, "historical_capture_sha256": ARCHIVE_SHA, "settings_sha256": frozen.SETTINGS_SHA,
    })
    if replay:
        for path in output.iterdir():
            expected = replay / path.name
            frozen.require(path.read_bytes() == expected.read_bytes(),
                           f"Offline replay differs for {path.name}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--verifier", type=Path, required=True)
    parser.add_argument("--retained", type=Path, required=True)
    parser.add_argument("--replay", type=Path)
    args = parser.parse_args()
    run(args.output, args.verifier, args.retained, args.replay)
