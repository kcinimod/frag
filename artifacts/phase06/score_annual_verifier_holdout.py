"""Score paired annual revenue records using a separate independent review archive."""

import argparse
from collections import Counter
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from annual_verifier_holdout import verify_runner_archive
from fresh_live_lookup_evaluation import read_json, read_record, require
from revenue_extraction_fresh_replay import block_sockets
from score_annual_lookup_measurement import score_case
from verify_expanded_extraction import Record, digest
from whole_filing_measurement import file_inputs, save


ARMS = ("baseline", "candidate")
ANSWER = "supported_answer"
ABSTENTION = "grounded_abstention"


def evidence_decision(scores: dict[str, dict[str, Record]], absence_controls: list[str]) -> Record:
    before = scores["baseline"]
    after = scores["candidate"]
    require(before.keys() == after.keys(), "Paired records differ in case coverage.")
    require(len(set(absence_controls)) == 4 and set(absence_controls) <= after.keys(),
            "Expected four distinct absence controls in the frozen case set.")
    gains = [key for key in before if before[key]["outcome"] != ANSWER and after[key]["outcome"] == ANSWER]
    lost_answers = [key for key in before if before[key]["outcome"] == ANSWER and after[key]["outcome"] != ANSWER]
    lost_abstentions = [
        key for key in before if before[key]["outcome"] == ABSTENTION and after[key]["outcome"] != ABSTENTION
    ]
    numeric_errors = [key for key, row in after.items() if row["outcome"] in {"incorrect_numeric", "unsupported_numeric"}]
    unsafe_abstentions = [key for key, row in after.items() if row["outcome"] == "unsupported_abstention"]
    failed_controls = [key for key in absence_controls if after[key]["outcome"] != ABSTENTION]
    broken_citations = {
        arm: [key for key, row in scores[arm].items() if row["citations"] != row["reopened_citations"]]
        for arm in ARMS
    }
    gates = {
        "supported_numeric_gain": bool(gains),
        "baseline_supported_answers_preserved": not lost_answers,
        "baseline_grounded_abstentions_preserved": not lost_abstentions,
        "candidate_numeric_releases_supported": not numeric_errors,
        "candidate_abstentions_grounded": not unsafe_abstentions,
        "all_absence_controls_grounded": not failed_controls,
        "all_emitted_citations_reopened": not any(broken_citations.values()),
    }
    return {
        "evidence_gates_met": all(gates.values()),
        "failed_gates": [gate for gate, passed in gates.items() if not passed],
        "supported_numeric_gains": gains,
        "lost_baseline_supported_answers": lost_answers,
        "lost_baseline_grounded_abstentions": lost_abstentions,
        "incorrect_or_unsupported_numeric_releases": numeric_errors,
        "unsupported_abstentions": unsafe_abstentions,
        "ungrounded_absence_controls": failed_controls,
        "cases_with_unreopened_citations": broken_citations,
    }


def score_holdout(
    custody: Path, receipt: Path, baseline: Path, candidate: Path, output: Path,
) -> None:
    seals = read_json(receipt)["archives"]
    require(set(seals) == {"runner/inputs.zip", "scorer/expected.zip"}, "Unexpected custody archive names.")
    originals = (custody / "runner/inputs.zip").read_bytes()
    references = (custody / "scorer/expected.zip").read_bytes()
    manifest = verify_runner_archive(originals, seals["runner/inputs.zip"])
    require(digest(references) == seals["scorer/expected.zip"], "Scorer archive SHA-256 differs from the receipt.")
    with ZipFile(BytesIO(references)) as scorer:
        independent = json.loads(scorer.read("review.json"))

    reviewed = {row["accession"]: row for row in independent["reviews"]}
    expected = {row["case_id"]: row for row in independent["expected"]}
    require(len(reviewed) == len(independent["reviews"]) == 12
            and reviewed.keys() == {row["accession"] for row in manifest["sources"]}, "Reviewed filing set differs.")
    require(len(expected) == len(independent["expected"]) == 40
            and expected.keys() == {row["case_id"] for row in manifest["questions"]}, "Reviewed question set differs.")
    scores: dict[str, dict[str, Record]] = {arm: {} for arm in ARMS}
    with ZipFile(BytesIO(originals)) as runner:
        for source, original, questions in file_inputs(runner):
            reference = reviewed[source["accession"]]
            for question in questions:
                key = question["case_id"]
                label = expected[key]
                require(all(label[field] == question[field] for field in ("accession", "fiscal_year")),
                        f"Reviewed question differs for {key}.")
                for arm, directory in (("baseline", baseline), ("candidate", candidate)):
                    record = read_record(directory / f"{key}.json.gz")
                    scores[arm][key] = score_case(  # type: ignore[no-untyped-call]
                        original, source["file_sha256"]["original.htm"], record["case"], label, reference, record["calls"],
                    )
    absent = [row["case_id"] for row in manifest["questions"] if expected[row["case_id"]]["expected"] == "absent_period"]
    save(output, {
        "archive_sha256": seals,
        "evidence_decision": evidence_decision(scores, absent),
        "outcomes": {arm: dict(Counter(row["outcome"] for row in cases.values())) for arm, cases in scores.items()},
        "cases": scores,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("custody", type=Path)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    score_holdout(args.custody, args.receipt, args.baseline, args.candidate, args.output)
