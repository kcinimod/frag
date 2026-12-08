"""Capture or replay the focused #126 annual interval comparison."""

import argparse
from contextlib import nullcontext
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

PHASE = Path(__file__).resolve().parents[2]
ROOT = PHASE.parents[1]
sys.path[:0] = [str(PHASE), str(ROOT / "scripts")]

from annual_lookup_measurement import ALIAS, PUBLIC, require
from expanded_extraction_holdout import json_bytes
from frag.filing_claims import position_reference
from frag.local_model import InvalidModelResponse
from live_revenue_lookup import SETTINGS_PATH, SETTINGS_SHA
from lookup_model_periods import replay_case, run
from revenue_extraction_fresh_replay import block_sockets
from revenue_selection_acceptance import runtime_hashes
from score_annual_lookup_measurement import match_cell, score_case
from whole_filing_measurement import ModelCalls, check_hash, file_inputs, local_server, read_record, save


# Original header coordinates checked against each selected statement.
HEADERS = {
    "SFM-2024": ("8:791813", ("8:792072", "8:792380", "8:792688")),
    "WING-2024": ("8:710590", ("8:711039", "8:711365", "8:711691")),
    "BDX-2025": ("8:1154646", ("8:1155822", "8:1156068", "8:1156314")),
}
CUSTODY_SHA = "dd61aa528076f9aa6d8d2abb2bd7c2a23a87cad8957be7eada9d19388ec9f796"
BASELINE_SHA = "45df1037d170365f19473e0ad301da185b6cfab517d159cf50da086270c0b82b"


def interval_scores(original, case, reference, case_id):
    heading, date_cells = HEADERS[case_id]
    dated = case["period_interpretation"]["dated_observations"]
    rows = []
    for expected, date_cell in zip(reference["observations"], date_cells, strict=True):
        observation, = (item for item in dated if match_cell(original, item["value"], reference, expected))
        sources = [position_reference(locator) for locator in observation["annual_sources"]]
        correct_dates = (observation["start"], observation["end"]) == (expected["start"], expected["end"])
        assigned = observation.get("fiscal_year")
        rows.append({
            "value": observation["value"], "start": observation["start"], "end": observation["end"],
            "interval_sources": sources, "exact_interval": correct_dates and sources == [heading, date_cell],
            "expected_fiscal_year": expected["fiscal_year"], "assigned_fiscal_year": assigned,
            "exact_fiscal_year": correct_dates and assigned == expected["fiscal_year"],
            "gap": observation.get("gap"),
        })
    return rows


def authored_reply(case_id, stage, request):
    if stage == "money-captions":
        return '{"claims":[]}'
    require(stage == "period-interval-chains", f"Unexpected authored stage {stage}.")
    heading, date_cells = HEADERS[case_id]
    chains = json.loads(request["messages"][1]["content"])["header_chains"]
    return json.dumps({"claims": [
        {"target": target, "kind": "annual_period", "sources": [heading, date_cell]}
        for target, date_cell in zip(chains, date_cells, strict=True)
    ]})


def capture(output, replay, mode, selector):
    custody_path = PUBLIC / "custody.zip"
    baseline_path = PUBLIC / "claims-regression/candidate-captures.zip"
    check_hash(custody_path, CUSTODY_SHA)
    check_hash(baseline_path, BASELINE_SHA)
    with (
        ZipFile(custody_path) as custody,
        ZipFile(BytesIO(custody.read("runner/inputs.zip"))) as inputs,
        ZipFile(BytesIO(custody.read("scorer/expected.zip"))) as scorer,
        ZipFile(baseline_path) as baseline,
    ):
        review = json.loads(scorer.read("review.json"))
        references = {item["accession"]: item for item in review["reviews"]}
        expected = {item["case_id"]: item for item in review["expected"]}
        scores = {}
        for source, original, questions in file_inputs(inputs):
            for question in questions:
                case_id = question["case_id"]
                if case_id not in HEADERS:
                    continue
                digest = source["file_sha256"]["original.htm"]
                require(sha256(original).hexdigest() == digest, f"{case_id} original differs.")
                name = f"{case_id}.json.gz"
                before = json.loads(gzip.decompress(baseline.read(f"candidate/{name}")))
                retained = read_record(replay / name) if replay else None
                model = ModelCalls(ALIAS, selector, [])
                archive = BytesIO()
                with ZipFile(archive, "w") as selected:
                    selected.writestr("manifest.json", json_bytes({"sources": [source], "questions": [question]}))
                    selected.writestr(source["path"], original)

                def ask(_case_id, stage, request):
                    if retained:
                        return replay_case(retained["case"], stage, request)
                    if stage == "period-interval-chains" or stage.startswith(("money-", "notes-")):
                        if mode == "authored":
                            return authored_reply(case_id, stage, request)
                        reply = model(request)
                        if reply.get("finish_reason") != "stop":
                            raise InvalidModelResponse(reply.get("error", "The local model did not finish the request."))
                        return reply["content"]
                    return replay_case(before["case"], stage, request)

                after = run(archive.getvalue(), ask, model_statements=True, model_money=True, model_notes=True,
                            include_selection_evidence=True, interval_header_chains=True)[case_id]
                require(after["selection"] == before["case"]["selection"], f"{case_id} selected row changed.")
                calls = retained["live_calls"] if retained else model.calls
                save(output / name, {"mode": mode, "case": after, "live_calls": calls})
                reference = references[source["accession"]]
                scores[case_id] = {
                    "before": interval_scores(original, before["case"], reference, case_id),
                    "after": interval_scores(original, after, reference, case_id),
                    "answer": score_case(original, digest, after, expected[case_id], reference, calls)["outcome"],
                    "reopened_citations": sorted(key for key, excerpt in after["citation_excerpts"].items()
                                                 if isinstance(excerpt, str)),
                }
    require(scores.keys() == HEADERS.keys(), "The focused comparison is missing a case.")
    totals = {
        arm: {
            "exact_intervals": sum(row["exact_interval"] for score in scores.values() for row in score[arm]),
            "exact_fiscal_years": sum(row["exact_fiscal_year"] for score in scores.values() for row in score[arm]),
            "incorrect_fiscal_years": sum(row["assigned_fiscal_year"] is not None and not row["exact_fiscal_year"]
                                          for score in scores.values() for row in score[arm]),
        }
        for arm in ("before", "after")
    }
    save(output / "score.json", {
        "mode": mode, "cases": scores, "totals": totals,
        "incorrect_or_unsupported_numeric_answers": sum(
            score["answer"] in {"incorrect_numeric", "unsupported_numeric"} for score in scores.values()
        ),
    })
    if replay:
        for name in ("score.json", *(f"{key}.json.gz" for key in HEADERS)):
            require((output / name).read_bytes() == (replay / name).read_bytes(), f"{name} replay differs.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--authored", action="store_true")
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--replay", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    if args.live:
        check_hash(SETTINGS_PATH, SETTINGS_SHA)
        settings = read_record(SETTINGS_PATH)["settings"]
        check_hash(ROOT / ".frag-model/challengers" / settings["weights"]["filename"], settings["weights"]["sha256"])
        require(runtime_hashes(ROOT / "build/llama-b6500-vulkan/llama-server.exe") == settings["runtime_file_sha256"],
                "Runtime differs from the pinned #124 model runtime.")
        server = local_server(args.output, settings, ALIAS)
        capture_mode = "live"
    else:
        sys.addaudithook(block_sockets)
        server = nullcontext()
        capture_mode = read_record(args.replay / "SFM-2024.json.gz")["mode"] if args.replay else "authored"
    with server as selector:
        capture(args.output, args.replay, capture_mode, selector)


if __name__ == "__main__":
    main()
