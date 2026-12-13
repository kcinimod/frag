"""Score the opened semantic statement comparison against the frozen originals."""

import argparse
from collections import Counter
import json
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
from frag.annual_statement_claims import _context
from frag.annual_statement_review import displayed_statement_amount
from frag.filing_claims import unique_json_keys
from frag.income_html import table_grid
from frag.revenue import _normalize
from frag.revenue_selection import filing_inventory
from fresh_live_lookup_evaluation import check_hash, digest, read_json, read_record, require
from prepare_fresh_live_lookup import OriginalEvidence, marker
from revenue_extraction_fresh_replay import block_sockets
from score_annual_verifier_holdout import score_holdout
from score_fresh_live_lookup import clean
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


def captured_claim(search, calls, stage):
    review = search["calls"][stage]
    wire, = (call for call in calls if call["stage"] == stage)
    require(wire["role"] == "upstream" and wire["status"] == "complete"
            and review["request"] == {key: value for key, value in wire["request"].items() if key != "model"}
            and review["reply"] == wire["reply"]["content"], "The statement review differs from its captured call.")
    prompt = json.loads(review["request"]["messages"][-1]["content"], object_pairs_hook=unique_json_keys)
    claim, = json.loads(review["reply"], object_pairs_hook=unique_json_keys)["claims"]
    require(set(claim) == {"heading_id", "revenue_row_id", "earnings_row_id"},
            "The captured review lacks the original heading, revenue and earnings references.")
    return prompt, claim


def reviewed_claim(search, calls, table_number):
    prompt, claim = captured_claim(search, calls, f"statement-review-{table_number}")
    correction_stage = f"statement-earnings-correction-{table_number}"
    if correction_stage not in search["calls"] and not any(call["stage"] == correction_stage for call in calls):
        return prompt, claim
    corrected_prompt, corrected_claim = captured_claim(search, calls, correction_stage)
    require(corrected_prompt == prompt and corrected_claim["heading_id"] == claim["heading_id"]
            and corrected_claim["revenue_row_id"] == claim["revenue_row_id"]
            and corrected_claim["earnings_row_id"] != claim["earnings_row_id"],
            "The correction must change only the earnings citation in the original review.")
    return corrected_prompt, corrected_claim


def reviewed_positions(table, previous, selected, prompt, claim):
    table_id = f"table-{table.number}"
    rows = {f"{table_id}/row-{index}": row.cells for index, row in enumerate(table_grid(table), 1)}
    headings = {
        f"{table_id}/heading-{index}": item for index, item in enumerate(_context(table, previous).values(), 1)
    } | {
        f"{table_id}/heading-{cell.row}-{cell.physical_cell}": cell.cell
        for row in rows.values() for cell in row
    }
    heading_id = claim["heading_id"]
    heading = headings[heading_id]
    require(prompt["headings"][heading_id] == prompt["proposed_title"] == heading.text,
            "The heading cited by the review does not match its original text.")
    positions = {"heading": (selected["title"], heading.locator(), heading.text)}
    revenue_id, earnings_id = claim["revenue_row_id"], claim["earnings_row_id"]
    require(revenue_id == prompt["proposed_row"] and rows[revenue_id][0].row < rows[earnings_id][0].row,
            "Revenue and earnings must resolve to distinct original statement rows in reporting order.")
    amounts = {}
    for role, row_id, recorded in (("revenue", revenue_id, selected), ("earnings", earnings_id, selected["earnings"])):
        row = rows[row_id]
        visible = [cell for cell in row if cell.cell.text]
        require([cell.cell.text for cell in visible] == prompt["rows"][row_id],
                f"The captured {role} row does not match the original row text.")
        label = visible[0]
        if role == "revenue":
            label, = (cell for cell in visible if cell.cell.text == prompt["proposed_label"])
        positions[f"{role}_label"] = (recorded["label"], label.locator(table, original_position=True), label.cell.text)
        cells = recorded["value_cells"]
        amounts[role] = [
            cell for index, cell in enumerate(row) if cell.columns.start >= label.columns.stop
            and _normalize(displayed_statement_amount(row, index), 1) is not None
        ]
        require(bool(cells) and len(cells) == len(amounts[role]),
                f"The {role} citations do not cover the original numeric value cells.")
        for index, (locator, amount) in enumerate(zip(cells, amounts[role], strict=True), 1):
            positions[f"{role}_value_{index}"] = (locator, amount.locator(table, original_position=True), amount.cell.text)
    require(len(amounts["revenue"]) == len(amounts["earnings"]) and all(
        earnings.columns.start < revenue.columns.stop and revenue.columns.start < earnings.columns.stop
        for revenue, earnings in zip(amounts["revenue"], amounts["earnings"], strict=True)
    ), "The original earnings values do not align with the revenue reporting columns.")
    return positions


def statement_citations(evidence, tables, search, calls):
    selected = search["selected"]
    try:
        table_number = selected["table"]["table"]
        table_index, = (index for index, table in enumerate(tables) if table.number == table_number)
        table = tables[table_index]
        previous = tables[table_index - 1] if table_index else None
        require(selected["table"] == table.locator(), "The selected table locator differs from the original.")
        prompt, claim = reviewed_claim(search, calls, table_number)
        positions = reviewed_positions(table, previous, selected, prompt, claim)
        table_start = value_byte(evidence.payload, selected["table"])
    except (IndexError, KeyError, TypeError, ValueError) as error:
        return {"review": {"source_error": str(error)}}
    opened = {}
    for kind, (locator, expected_locator, expected_text) in positions.items():
        entry = {"locator": locator}
        try:
            require(locator == expected_locator, f"The {kind} locator differs from the cited original review evidence.")
            span, _ = evidence.element(value_byte(evidence.payload, locator))
            if kind == "heading" and span["byte_start"] < table_start < span["byte_end"]:
                # The original heading can wrap the entire table.
                span = marker(evidence.payload, span["byte_start"], table_start)
            original = evidence.text_at(span)
            require(bool(original) and clean(original) == clean(expected_text),
                    f"The reopened {kind} text differs from the cited original review evidence.")
        except (IndexError, ValueError) as error:
            entry["source_error"] = str(error)
        else:
            entry.update(span=span, original=original)
        opened[kind] = entry
    return opened


def case_report(path, score, evidence=None, tables=()):
    record = read_record(path)
    case = record["case"]
    answer = case["lookup"]["answer"]
    selected = case["search"].get("selected")
    calls = record["calls"]
    statement = statement_citations(evidence, tables, case["search"], calls) if evidence is not None and selected else {}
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
            tables = () if self_check else filing_inventory(original).document.visible_tables
            for question in questions:
                case_id = question["case_id"]
                filename = f"{case_id}.json.gz"
                if self_check:
                    require((baseline / filename).read_bytes() == (candidate / filename).read_bytes(),
                            f"The baseline self-check changed the retained case: {case_id}.")
                rows[case_id] = {
                    arm: case_report(directory / filename, scored["cases"][arm][case_id],
                                     evidence if arm == "candidate" else None, tables)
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
