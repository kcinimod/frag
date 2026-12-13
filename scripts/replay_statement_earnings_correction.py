"""Exercise the IDT earnings citation correction with an explicit offline reply."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from replay_semantic_statement_controls import RUNNER_SHA256, checked_bytes, reopen, run

from expanded_extraction_holdout import value_byte
from prepare_fresh_live_lookup import OriginalEvidence
from revenue_extraction_fresh_replay import block_sockets
from whole_filing_measurement import read_record

from frag.local_model import ModelUnavailable


CASES = ("IDT-2023", "IDT-2024", "IDT-2025")
INITIAL_STAGE = "statement-review-177"
CORRECTION_STAGE = "statement-earnings-correction-177"


def replay_case(runner, sources, question, capture):
    case_id = question["case_id"]
    source = sources[question["accession"]]
    original = runner.read(source["path"])
    recorded = read_record(capture)
    retained = {call["stage"]: call for call in recorded["calls"]}
    initial_claim, = json.loads(retained[INITIAL_STAGE]["reply"]["content"])["claims"]
    if initial_claim["earnings_row_id"] != "table-177/row-18":
        raise ValueError(f"{case_id} does not contain the retained parent-attribution citation.")
    if recorded["case"]["selection"] is not None:
        raise ValueError(f"{case_id} did not stop at statement scope in the retained capture.")
    supplied_claim = initial_claim | {"earnings_row_id": "table-177/row-16"}
    requests = []
    unavailable = []

    def ask(_, stage, request):
        if stage == CORRECTION_STAGE:
            excerpt = json.loads(request["messages"][-1]["content"])
            if excerpt["rows"][supplied_claim["earnings_row_id"]][0] != "NET INCOME":
                raise ValueError(f"{case_id} no longer supplies the independently reviewed earnings row.")
            return json.dumps({"claims": [supplied_claim]})
        saved = retained.get(stage)
        if saved is None:
            unavailable.append(stage)
            raise ModelUnavailable(f"No retained reply at {stage}.")
        if request | {"model": saved["request"]["model"]} != saved["request"]:
            raise ValueError(f"Retained initial request changed at {case_id}/{stage}.")
        requests.append(stage)
        return saved["reply"]["content"]

    archive = BytesIO()
    with ZipFile(archive, "w") as single:
        single.writestr("manifest.json", json.dumps({"sources": [source], "questions": [question]}))
        single.writestr(source["path"], original)
    result = run(
        archive.getvalue(), ask, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        match_fiscal_calendar_evidence=True, ground_period_absence=True, scoped_interval_headers=True,
        match_tagged_fiscal_year_names=True, infer_fiscal_year_names=True, allow_rounded_breakdown=True,
        bounded_disclosure_review=True,
    )[case_id]
    if requests != list(retained) or result["selection"] != {"table_id": "table-177", "row_id": "table-177/row-2"}:
        raise ValueError(f"{case_id} did not match all retained requests and validate the corrected statement.")
    answer = result["lookup"]["answer"]
    if answer["status"] != "evidence_unavailable":
        raise ValueError(f"{case_id} released a numeric answer from the offline correction control.")

    evidence = OriginalEvidence(original)
    selected = result["search"]["selected"]
    earnings = selected["earnings"]
    return {
        "case": case_id, "capture_sha256": sha256(capture.read_bytes()).hexdigest(),
        "original_sha256": result["original_sha256"], "provenance": "offline supplied correction reply",
        "live_initial_claim": initial_claim, "offline_correction_claim": supplied_claim,
        "identical_initial_requests": requests, "unavailable_downstream_requests": unavailable,
        "first_stop": result["selection_stop"], "lookup_status": answer["status"],
        "heading": reopen(evidence, selected["title"], before=value_byte(original, selected["table"])),
        "revenue": reopen(evidence, selected["label"]),
        "earnings": reopen(evidence, earnings["label"], "NET INCOME"),
        "revenue_values": [reopen(evidence, loc) for loc in selected["value_cells"]],
        "earnings_values": [reopen(evidence, loc) for loc in earnings["value_cells"]],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runner", type=Path)
    parser.add_argument("capture", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    with ZipFile(BytesIO(checked_bytes(args.runner, RUNNER_SHA256))) as runner:
        manifest = json.loads(runner.read("manifest.json"))
        sources = {source["accession"]: source for source in manifest["sources"]}
        questions = {question["case_id"]: question for question in manifest["questions"]}
        result = [replay_case(runner, sources, questions[key], args.capture / f"{key}.json.gz") for key in CASES]
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
