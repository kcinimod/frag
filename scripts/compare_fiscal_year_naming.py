"""Capture or replay the focused #127 fiscal-year naming comparison."""

import argparse
from contextlib import ExitStack, nullcontext
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from compare_interval_headings import BASELINE_SHA, CUSTODY_SHA, ROOT

from annual_lookup_measurement import ALIAS, PUBLIC, require
from expanded_extraction_holdout import json_bytes
from frag.local_model import InvalidModelResponse, ModelUnavailable
from live_revenue_lookup import SETTINGS_PATH, SETTINGS_SHA, reopen_citation
from lookup_model_periods import replay_case, run
from revenue_extraction_fresh_replay import block_sockets
from revenue_selection_acceptance import runtime_hashes
from score_annual_lookup_measurement import score_case
from whole_filing_measurement import ModelCalls, check_hash, file_inputs, local_server, read_record, save


FOCUSED = ("AVT-2025", "DECK-2025", "CDW-2024", "SFM-2024")
CONTROLS = {"CRWD": (2025, 2024, 2023), "DLTR": (2024, 2023, 2022)}
CONTROL_ROOT = ROOT / "artifacts/phase06"


def one_case(source, original, question):
    archive = BytesIO()
    with ZipFile(archive, "w") as selected:
        selected.writestr("manifest.json", json_bytes({"sources": [source], "questions": [question]}))
        selected.writestr(source["path"], original)
    return archive.getvalue()


def reopen_names(original, digest, case):
    excerpts = {}
    for row in case["period_interpretation"]["dated_observations"]:
        year = row.get("fiscal_year")
        if year is None:
            continue
        sources = [locator for claim in row["fiscal_year_claims"] if claim["fiscal_year"] == year
                   for locator in claim["sources"]]
        passages = [reopen_citation(original, digest, {
            "title": f"Original issuer naming evidence for FY{year}",
            "locator": locator, **({"context_locators": {}} if "cell" in locator else {}),
        }) for locator in sources]
        require(passages and all(isinstance(passage, str) for passage in passages),
                f'{case["ticker"]} FY{year} could not reopen its original naming evidence.')
        excerpts[str(year)] = passages
    return excerpts


def capture_case(output, replay, selector, case_id, archive, baseline):
    name = f"{case_id}.json.gz"
    retained = read_record(replay / name) if replay else None
    model = ModelCalls(ALIAS, selector, [])

    def ask(_case, stage, request):
        if retained:
            return replay_case(retained["case"], stage, request)
        if stage.startswith("notes-"):
            saved = baseline.get("notes_interpretation") or {}
        elif stage.startswith(("period-", "money-")):
            saved = baseline["period_interpretation"]
        else:
            saved = baseline["search"]
        if stage in saved.get("calls", {}):
            return replay_case(baseline, stage, request)
        if stage == "period-external-headers":
            # Hold interval evidence to the retained comparison arm.
            return '{"claims":[]}'
        if stage.startswith(("money-", "notes-")) and case_id not in CONTROLS:
            raise ModelUnavailable("No matching downstream reply in the fixed naming comparison.")
        require(stage.startswith("period-naming-evidence-"), f"Unexpected {stage}.")
        reply = model(request)
        if reply.get("finish_reason") != "stop":
            raise InvalidModelResponse(reply.get("error", "The local model did not finish the request."))
        return reply["content"]

    control = case_id in CONTROLS
    after = run(archive, ask, model_statements=True, model_money=True, model_notes=True,
                include_selection_evidence=not control, expanded_original_evidence=not control,
                revised_claims=not control, interval_header_chains=case_id == "SFM-2024",
                recover_fiscal_year_names=True)[case_id]
    require(after["selection"] == baseline["selection"], f"{case_id} selected row changed.")
    before_rows = baseline["period_interpretation"]["dated_observations"]
    after_rows = after["period_interpretation"]["dated_observations"]
    for before, current in zip(before_rows, after_rows, strict=True):
        require(all(before[field] == current[field] for field in ("start", "end", "value", "annual_sources")),
                f"{case_id} original annual interval changed.")
    calls = retained["live_calls"] if retained else model.calls
    save(output / name, {"case": after, "live_calls": calls})
    return after, calls


def capture(output, replay, selector):
    custody_path = PUBLIC / "custody.zip"
    baseline_path = PUBLIC / "claims-regression/candidate-captures.zip"
    check_hash(custody_path, CUSTODY_SHA)
    check_hash(baseline_path, BASELINE_SHA)
    scores = {}
    with ExitStack() as stack:
        custody = stack.enter_context(ZipFile(custody_path))
        inputs = stack.enter_context(ZipFile(BytesIO(custody.read("runner/inputs.zip"))))
        scorer = stack.enter_context(ZipFile(BytesIO(custody.read("scorer/expected.zip"))))
        baseline = stack.enter_context(ZipFile(baseline_path))
        review = json.loads(scorer.read("review.json"))
        references = {item["accession"]: item for item in review["reviews"]}
        expected = {item["case_id"]: item for item in review["expected"]}
        for source, original, questions in file_inputs(inputs):
            for question in questions:
                case_id = question["case_id"]
                if case_id not in FOCUSED:
                    continue
                digest = source["file_sha256"]["original.htm"]
                require(sha256(original).hexdigest() == digest, f"{case_id} original differs.")
                name = f"{case_id}.json.gz"
                if case_id == "SFM-2024":
                    before = read_record(PUBLIC / "interval-headings/live" / name)["case"]
                else:
                    before = json.loads(gzip.decompress(baseline.read(f"candidate/{name}")))["case"]
                after, calls = capture_case(output, replay, selector, case_id, one_case(source, original, question),
                                            before)
                reference = references[source["accession"]]
                scores[case_id] = {
                    "before": score_case(original, digest, before, expected[case_id], reference, [])["links"],
                    **score_case(original, digest, after, expected[case_id], reference, calls),
                    "naming_evidence": after["period_interpretation"]["dated_observations"],
                    "reopened_naming_passages": reopen_names(original, digest, after),
                }
    control_run = read_record(CONTROL_ROOT / "model-notes/live-run.json.gz")
    control_inputs = CONTROL_ROOT / "model-periods/inputs.zip"
    check_hash(control_inputs, control_run["inputs"]["runner_sha256"])
    with ZipFile(control_inputs) as inputs:
        for source, original, (question,) in file_inputs(inputs):
            case_id = question["case_id"]
            before = control_run["cases"][case_id]
            after, _ = capture_case(output, replay, selector, case_id, one_case(source, original, question), before)
            rows = after["period_interpretation"]["dated_observations"]
            require(tuple(row.get("fiscal_year") for row in rows) == CONTROLS[case_id], f"{case_id} names changed.")
            prior = before["period_interpretation"]["dated_observations"][0]
            require(rows[0].get("cover_discrepancy") == prior.get("cover_discrepancy"),
                    f"{case_id} cover discrepancy changed.")
            require(after["lookup"]["answer"]["status"] == before["lookup"]["answer"]["status"]
                    == "evidence_unavailable", f"{case_id} control yielded a numeric answer.")
            scores[case_id] = {
                "naming_evidence": rows, "outcome": "evidence_gap",
                "reopened_naming_passages": reopen_names(original, source["file_sha256"]["original.htm"], after),
            }
    require(scores.keys() == set(FOCUSED) | CONTROLS.keys(), "The focused comparison is missing a case.")
    totals = {
        "exact_fiscal_years_before": sum(link["correct_fiscal_year"] is True
                                         for case in FOCUSED for link in scores[case]["before"]) + 6,
        "exact_fiscal_years_after": sum(link["correct_fiscal_year"] is True
                                        for case in FOCUSED for link in scores[case]["links"]) + 6,
        "incorrect_fiscal_years": sum(link["correct_fiscal_year"] is False
                                      for case in FOCUSED for link in scores[case]["links"]),
        "incorrect_or_unsupported_numeric_answers": sum(
            case["outcome"] in {"incorrect_numeric", "unsupported_numeric"} for case in scores.values()
        ),
    }
    save(output / "score.json", {"cases": scores, "totals": totals})
    if replay:
        for name in ("score.json", *(f"{key}.json.gz" for key in scores)):
            require((output / name).read_bytes() == (replay / name).read_bytes(), f"{name} replay differs.")
    require(all(link["correct_fiscal_year"] is True for link in scores["AVT-2025"]["links"]),
            "Avnet did not recover all three exact fiscal-year links.")
    for year in (2023, 2024, 2025):
        require(any("Saturday closest to June 30th" in passage
                    for passage in scores["AVT-2025"]["reopened_naming_passages"][str(year)]),
                f"Avnet FY{year} does not reopen the accounting policy.")
    require(any(link["correct_fiscal_year"] is True and link["assigned_fiscal_year"] == 2022
                and link["end"] == "2023-01-01" for link in scores["SFM-2024"]["links"]),
            "Sprouts did not preserve the exact FY2022 link.")
    require(not totals["incorrect_fiscal_years"] and not totals["incorrect_or_unsupported_numeric_answers"],
            "The naming comparison produced a wrong link or unsafe answer.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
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
    else:
        sys.addaudithook(block_sockets)
        server = nullcontext()
    with server as selector:
        capture(args.output, args.replay, selector)


if __name__ == "__main__":
    main()
