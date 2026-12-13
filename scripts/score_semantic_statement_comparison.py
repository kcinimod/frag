"""Score the opened semantic statement comparison against the frozen originals."""

import argparse
from collections import Counter
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

import run_annual_verifier_holdout as frozen
from run_semantic_statement_comparison import (
    BASELINE_REVISION, FREEZE_REVISION, UPSTREAM_DEVICE, VERIFIER_DEVICE, require_semantic_revision,
)


BASELINE_SCORE = "25fe0a1f49bc5fb403de4840b32991b55fbbb7ac79c4909324403c4e94e81e37"

sys.path.insert(0, str(frozen.PHASE))

from annual_verifier_holdout import verify_runner_archive
from expanded_extraction_holdout import value_byte
from fresh_live_lookup_evaluation import check_hash, digest, read_json, read_record, require
from prepare_fresh_live_lookup import OriginalEvidence, marker
from revenue_extraction_fresh_replay import block_sockets
from score_annual_verifier_holdout import score_holdout
from whole_filing_measurement import file_inputs, save


def verify_capture(directory, revision, runner_digest, expected_files):
    run = read_json(directory / "run.json")
    expected = {
        "arm": "candidate",
        "source_revision": revision,
        "runner_sha256": runner_digest,
        "freeze_revision": FREEZE_REVISION,
        "upstream_device": UPSTREAM_DEVICE,
        "verifier_device": VERIFIER_DEVICE,
    }
    if revision != BASELINE_REVISION:
        expected["semantic_statement_review"] = True
    require(all(run.get(key) == value for key, value in expected.items())
            and "request_timeout_seconds" in run and run["request_timeout_seconds"] is None,
            f"The capture provenance differs from the comparison brief: {directory}.")
    require({path.name for path in directory.glob("*.json.gz")} == expected_files,
            f"The capture case set differs from the runner manifest: {directory}.")


def first_stop(case, outcome):
    if outcome != "evidence_gap":
        return None
    stop = case["selection_stop"]
    if not case["search"].get("selected"):
        return "statement_scope"
    if stop in {"extraction_gap", "unsupported_layout"}:
        return "extraction"
    if stop == "verification_gap":
        return "disclosure_verification" if case.get("notes_interpretation") else "observation_verification"
    return "lookup_release"


def statement_citations(evidence, selected):
    earnings = selected["earnings"]
    positions = {
        "heading": selected["title"],
        "revenue_label": selected["label"],
        "earnings_label": earnings["label"],
    }
    for row, cells in (("revenue", selected["value_cells"]), ("earnings", earnings["value_cells"])):
        require(bool(cells), f"The accepted {row} row is missing its original value locations.")
        positions.update({f"{row}_value_{index}": cell for index, cell in enumerate(cells, 1)})
    opened = {}
    table_start = value_byte(evidence.payload, selected["table"])
    for kind, locator in positions.items():
        entry = {"locator": locator}
        try:
            span, _ = evidence.element(value_byte(evidence.payload, locator))
            if kind == "heading" and span["byte_start"] < table_start < span["byte_end"]:
                # The original heading can wrap the entire table.
                span = marker(evidence.payload, span["byte_start"], table_start)
            original = evidence.text_at(span)
            require(bool(original), "The original element has no visible text.")
        except (IndexError, ValueError) as error:
            entry["source_error"] = str(error)
        else:
            entry.update(span=span, original=original)
        opened[kind] = entry
    return opened


def case_report(path, score, evidence=None):
    record = read_record(path)
    case = record["case"]
    answer = case["lookup"]["answer"]
    selected = case["search"].get("selected")
    statement = statement_citations(evidence, selected) if evidence is not None and selected else {}
    calls = record["calls"]
    return {
        "record_sha256": digest(path),
        "statement_validated": bool(selected),
        "statement_citations": statement,
        "outcome": score["outcome"],
        "first_stop": first_stop(case, score["outcome"]),
        "selection_stop": case["selection_stop"],
        "diagnostics": case["diagnostics"],
        "answer_reason": answer.get("reason"),
        "answer_message": answer.get("message"),
        "last_model_stage": calls[-1]["stage"] if calls else None,
        "exact_cell": score["exact_cell"],
        "exact_fiscal_year": score["exact_fiscal_year"],
        "required_disclosure_citations": score["required_disclosure_citations"],
        "citations": score["citations"],
        "reopened_citations": score["reopened_citations"],
    }


def report(rows, scored, candidate_revision, score_hash):
    arms = {arm: [row[arm] for row in rows.values()] for arm in ("baseline", "candidate")}
    totals = {
        arm: {
            "completed_cases": len(cases),
            "statements_validated": sum(case["statement_validated"] for case in cases),
            "first_stops": dict(Counter(case["first_stop"] for case in cases if case["first_stop"])),
            "outcomes": dict(Counter(case["outcome"] for case in cases)),
            **{key: sum(case[key] for case in cases) for key in (
                "exact_cell", "exact_fiscal_year", "citations", "reopened_citations",
            )},
        }
        for arm, cases in arms.items()
    }
    require(totals["baseline"]["first_stops"] == {
        "statement_scope": 17, "extraction": 20, "disclosure_verification": 3,
    }, "The historical first stopping points changed.")
    coverage = scored["coverage"]
    decision = scored["evidence_decision"]
    broken_statement_citations = {}
    for case_id, row in rows.items():
        broken = [kind for kind, citation in row["candidate"]["statement_citations"].items()
                  if "source_error" in citation]
        if broken:
            broken_statement_citations[case_id] = broken
    self_check = candidate_revision == BASELINE_REVISION
    gates = {
        "all_40_cases_completed": len(rows) == 40,
        "exact_cells_preserved": not coverage["exact_cell"]["lost"],
        "issuer_fiscal_year_links_preserved": not coverage["exact_fiscal_year"]["lost"],
        "no_incorrect_or_unsupported_numeric_releases": not decision["incorrect_or_unsupported_numeric_releases"],
        "no_unsupported_abstentions": not decision["unsupported_abstentions"],
        "all_emitted_citations_reopened": not any(decision["cases_with_unreopened_citations"].values()),
        "all_statement_citations_reopened": not broken_statement_citations,
    }
    return {
        "comparison": "historical_baseline_self_check" if self_check else "opened_semantic_review",
        "freeze_revision": FREEZE_REVISION,
        "baseline_revision": BASELINE_REVISION,
        "baseline_score_sha256": BASELINE_SCORE,
        "candidate_revision": candidate_revision,
        "opened_score_sha256": score_hash,
        "archive_sha256": scored["archive_sha256"],
        "totals": totals,
        "coverage_changes": coverage,
        "statement_changes": {
            "gained": [key for key, row in rows.items() if not row["baseline"]["statement_validated"]
                       and row["candidate"]["statement_validated"]],
            "lost": [key for key, row in rows.items() if row["baseline"]["statement_validated"]
                     and not row["candidate"]["statement_validated"]],
        },
        "broken_statement_citations": broken_statement_citations,
        "historical_evidence_decision": decision,
        "cohort_acceptance": None if self_check else gates | {"passed": all(gates.values())},
        "cases": rows,
    }


def score(custody, baseline, candidate, revision, output):
    freeze = frozen.accepted_freeze(FREEZE_REVISION)
    revision = frozen.git("rev-parse", f"{revision}^{{commit}}").decode().strip()
    self_check = revision == BASELINE_REVISION
    if not self_check:
        require_semantic_revision(revision)
    receipt = custody / "receipt.json"
    check_hash(receipt, freeze["custody_receipt_sha256"])
    for name, expected_hash in freeze["archives"].items():
        check_hash(custody / name, expected_hash)
    baseline_score = baseline / "score.json"
    check_hash(baseline_score, BASELINE_SCORE)
    runner = custody / "runner/inputs.zip"
    runner_digest = freeze["archives"]["runner/inputs.zip"]
    manifest = verify_runner_archive(runner.read_bytes(), runner_digest)
    expected_files = {f"{question['case_id']}.json.gz" for question in manifest["questions"]}
    verify_capture(baseline, BASELINE_REVISION, runner_digest, expected_files)
    verify_capture(candidate, revision, runner_digest, expected_files)
    output.mkdir(parents=True)
    score_path = output / "score.json"
    score_holdout(custody, receipt, baseline, candidate, score_path)
    scored = read_json(score_path)
    require(scored["cases"]["baseline"] == read_json(baseline_score)["cases"]["candidate"],
            "The reopened baseline score differs from the retained no-deadline correctness score.")
    rows = {}
    with ZipFile(runner) as archive:
        for _, original, questions in file_inputs(archive):
            evidence = None if self_check else OriginalEvidence(original)
            for question in questions:
                case_id = question["case_id"]
                filename = f"{case_id}.json.gz"
                if self_check:
                    require((baseline / filename).read_bytes() == (candidate / filename).read_bytes(),
                            f"The baseline self-check changed the retained case: {case_id}.")
                rows[case_id] = {
                    arm: case_report(directory / filename, scored["cases"][arm][case_id],
                                     evidence if arm == "candidate" else None)
                    for arm, directory in (("baseline", baseline), ("candidate", candidate))
                }
    summary = report(rows, scored, revision, digest(score_path))
    save(output / "comparison.json", summary)
    print(f"Scored {len(rows)} cases per arm. Cohort acceptance: {summary['cohort_acceptance']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("custody", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("revision")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    score(args.custody, args.baseline, args.candidate, args.revision, args.output)


if __name__ == "__main__":
    main()
