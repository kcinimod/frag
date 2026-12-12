"""Score paired annual revenue records using a separate independent review archive."""

import argparse
from collections import Counter
from io import BytesIO
from importlib import import_module
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from annual_verifier_holdout import verify_runner_archive
from fresh_live_lookup_evaluation import read_json, read_record, require
from prepare_fresh_live_lookup import cases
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


def coverage_changes(scores: dict[str, dict[str, Record]]) -> Record:
    def compare(coverage: dict[str, set[tuple[str, ...]]]) -> Record:
        before, after = coverage["baseline"], coverage["candidate"]
        return {"baseline": len(before), "candidate": len(after),
                "gained": sorted(after - before), "lost": sorted(before - after)}

    coverage = {
        field: compare({arm: {(key,) for key, row in rows.items() if row[field]} for arm, rows in scores.items()})
        for field in ("exact_cell", "exact_fiscal_year")
    }
    covered_notes: dict[str, set[tuple[str, ...]]] = {
        arm: {(key, note) for key, row in rows.items()
              for note, covered in row["required_disclosure_citations"].items() if covered}
        for arm, rows in scores.items()
    }
    coverage["required_disclosure_groups"] = compare(covered_notes)
    return coverage


def score_holdout(
    custody: Path, receipt: Path, baseline: Path, candidate: Path, output: Path, *, freeze_revision: str | None = None,
) -> None:
    seals = read_json(receipt)["archives"]
    require(set(seals) == {"runner/inputs.zip", "scorer/expected.zip"}, "Unexpected custody archive names.")
    metadata = {}
    if freeze_revision:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
        driver = import_module("run_annual_verifier_holdout")
        revision = driver.git("rev-parse", f"{freeze_revision}^{{commit}}").decode().strip()
        freeze = driver.accepted_freeze(revision)
        require(seals == freeze["archives"] and digest(receipt.read_bytes()) == freeze["custody_receipt_sha256"],
                "Scorer custody differs from the accepted freeze.")
        for arm, directory in (("baseline", baseline), ("candidate", candidate)):
            run = read_json(directory / "run.json")
            expected_run = {"arm": arm, "source_revision": freeze["arms"][arm],
                            "runner_sha256": seals["runner/inputs.zip"], "freeze_revision": revision}
            require(all(run.get(key) == value for key, value in expected_run.items()),
                    f"{arm} capture provenance differs from the accepted freeze.")
        metadata["freeze_revision"] = revision
    originals = (custody / "runner/inputs.zip").read_bytes()
    references = (custody / "scorer/expected.zip").read_bytes()
    manifest = verify_runner_archive(originals, seals["runner/inputs.zip"])
    require(digest(references) == seals["scorer/expected.zip"], "Scorer archive SHA-256 differs from the receipt.")
    with ZipFile(BytesIO(references)) as scorer:
        independent = json.loads(scorer.read("review.json"))

    reviewed = {row["accession"]: row for row in independent["reviews"]}
    require(len(reviewed) == len(independent["reviews"]) == 12
            and reviewed.keys() == {row["accession"] for row in manifest["sources"]}, "Reviewed filing set differs.")
    reviewed_questions: list[Record] = []
    reviewed_labels: list[Record] = []
    for position, source in enumerate(manifest["sources"]):
        reference = reviewed[source["accession"]]
        inventory = reference["statement_period_inventory"]
        years = [observation["fiscal_year"] for observation in reference["observations"]]
        require(len(inventory) == len(years) == 3 and inventory == sorted(set(years), reverse=True),
                "Reviewed observation years differ from the statement period inventory.")
        questions, labels = cases(source, reference, absence=position < 4)
        reviewed_questions.extend(questions)
        reviewed_labels.extend(labels)
    require(reviewed_questions == manifest["questions"] and reviewed_labels == independent["expected"],
            "Reviewed labels and runner questions differ from the reviewed inventories.")
    expected = {row["case_id"]: row for row in reviewed_labels}
    scores: dict[str, dict[str, Record]] = {arm: {} for arm in ARMS}
    with ZipFile(BytesIO(originals)) as runner:
        for source, original, questions in file_inputs(runner):
            reference = reviewed[source["accession"]]
            for question in questions:
                key = question["case_id"]
                for arm, directory in (("baseline", baseline), ("candidate", candidate)):
                    record = read_record(directory / f"{key}.json.gz")
                    scores[arm][key] = score_case(  # type: ignore[no-untyped-call]
                        original, source["file_sha256"]["original.htm"], record["case"], expected[key], reference,
                        record["calls"],
                    )
    absent = [row["case_id"] for row in reviewed_labels if row["expected"] == "absent_period"]
    save(output, {
        **metadata,
        "archive_sha256": seals,
        "evidence_decision": evidence_decision(scores, absent),
        "coverage": coverage_changes(scores),
        "outcomes": {arm: dict(Counter(row["outcome"] for row in rows.values())) for arm, rows in scores.items()},
        "cases": scores,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("custody", type=Path)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--freeze-revision", help="Required for fresh comparisons. Omit only for opened qualification.")
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    score_holdout(args.custody, args.receipt, args.baseline, args.candidate, args.output, freeze_revision=args.freeze_revision)
