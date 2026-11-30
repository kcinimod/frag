"""Freeze and replay the #77 revenue verification checkpoint."""

import argparse
from collections import Counter
import gzip
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import Any
from zipfile import ZipFile

from expanded_extraction_holdout import ROOT, git, json_bytes, score_filing, summarize, value_byte, write_new
from prepare_fresh_verification import PUBLIC, cover_incorporation
from verify_expanded_extraction import PHASE, PUBLIC as EXPANDED, audit, digest, disjointness, load, require, verify_cohort


Record = dict[str, Any]
REVISIONS = {
    "baseline": "a7a301627ca1cd25649fa9ca60a44da69f176e48",
    "candidate": "b3603b788b0b350c75f1f3dd9e30a6b1f3f75f46",
}
GATE = {"issuers": 12, "complete_issuers": 11, "absent_period_controls": 4, "incorrect_numeric": 0}
PATHS = ("standalone", "filing_workflow")
CHECKS = (
    Path(__file__), PHASE / "expanded_extraction_holdout.py", PHASE / "prepare_fresh_verification.py",
    PHASE / "verify_expanded_extraction.py", PHASE / "revenue_extraction_fresh_replay.py",
    PHASE / "FRESH_VERIFICATION_PROTOCOL.md", PUBLIC / "order.json", PUBLIC / "prior-inventory.json",
    EXPANDED / "receipt.json", EXPANDED / "prior-inventory.json", ROOT / "uv.lock",
    ROOT / "tests/test_fresh_verification_holdout.py",
)
# Ordered by the evidence prerequisites for a verified original observation.
VERIFICATION_CHECKS = (
    "source_identity_verification", "supplied_company_conflict", "statement_issuer_verification",
    "inline_xbrl_verification", "fiscal_calendar_verification", "applicable_notes",
)


def archive_manifest(path: Path) -> list[Record]:
    with ZipFile(path) as archive:
        return load(archive.read("manifest.json"))["sources"]


def preserve_prior(previous_custody: Path, output: Path) -> None:
    receipt = load((EXPANDED / "receipt.json").read_bytes())
    require(audit(previous_custody) == receipt["audit"], "previous cohort custody")
    held_out = archive_manifest(previous_custody / "runner/inputs.zip")
    development = archive_manifest(EXPANDED / "development-inputs.zip")
    write_new(output, json_bytes({
        "issue_65_receipt_sha256": digest((EXPANDED / "receipt.json").read_bytes()),
        "development": development, "previous_holdout": held_out,
    }))


def archive_audit(runner: ZipFile, scorer: ZipFile) -> Record:
    manifest = load(runner.read("manifest.json"))
    reference = load(scorer.read("review.json"))
    selection = load(scorer.read("selection.json"))
    sources, coverage = verify_cohort(runner, reference, scorer, "held_out")
    order = load((PUBLIC / "order.json").read_bytes())
    eligible = [(ticker, str(cik).zfill(10)) for ticker, cik in order["primary"] + order["reserves"]
                if ticker not in selection["excluded"]][:GATE["issuers"]]
    require([(source["ticker"], source["cik"]) for source in sources] == eligible, "eligibility order")
    controls = {question["accession"] for question in reference["expected"] if question["expected"] == "absent_period"}
    require(controls == {source["accession"] for source in sources[:GATE["absent_period_controls"]]},
            "prespecified absent-period controls")
    require(set(runner.namelist()) == {"manifest.json", *(
        f'{source["accession"]}/{name}' for source in sources for name in ("original.htm", "submissions.json")
    )}, "runner members")
    require(set(scorer.namelist()) == {"review.json", "selection.json", *(
        f'{source["accession"]}/companyfacts.json' for source in sources
    )}, "scorer members")
    for source in sources:
        require(cover_incorporation(runner.read(source["path"])) == source["incorporation"]
                and source["incorporation"] in {"Delaware", "Nebraska", "Pennsylvania", "New Jersey", "North Carolina"},
                (source["ticker"], "domestic incorporation"))
    earlier = load((PUBLIC / "prior-inventory.json").read_bytes())
    require(earlier["issue_65_receipt_sha256"] == digest((EXPANDED / "receipt.json").read_bytes()),
            "previous cohort receipt")
    prior = load((EXPANDED / "prior-inventory.json").read_bytes())["originals"]
    return {
        "coverage": coverage,
        "disjointness": disjointness(prior + earlier["previous_holdout"], earlier["development"], sources),
        "comparison_inventory_counts": {
            "earlier_originals": len(prior), "issue_65_development": len(earlier["development"]),
            "issue_65_holdout": len(earlier["previous_holdout"]),
        },
        "filings": manifest["sources"],
        "questions": manifest["questions"],
        "eligibility_exclusions": selection["excluded"],
    }


def check_hash(path: Path) -> str:
    name = path.relative_to(ROOT).as_posix()
    committed = git("show", f"HEAD:{name}").replace(b"\r\n", b"\n")
    require(path.read_bytes().replace(b"\r\n", b"\n") == committed, f"uncommitted evaluator input {name}")
    return digest(committed)


def freeze_record(runner_bytes: bytes, scorer_bytes: bytes) -> Record:
    with ZipFile(BytesIO(runner_bytes)) as runner, ZipFile(BytesIO(scorer_bytes)) as scorer:
        cohort = archive_audit(runner, scorer)
    return {
        "issue": 77, "gate": GATE, "python": sys.version.split()[0],
        "revisions": {name: {"commit": revision, "source_tree": git(
            "rev-parse", f"{revision}:src/frag",
        ).decode().strip()} for name, revision in REVISIONS.items()},
        "checks_sha256": {path.relative_to(ROOT).as_posix(): check_hash(path) for path in CHECKS},
        "runner_sha256": digest(runner_bytes), "scorer_sha256": digest(scorer_bytes),
        "cohort": cohort,
    }


def score_absence(original: bytes, record: Record, question: Record, evidence: Record, review: Record) -> str:
    answer = record["answer"]
    period_citation = next((cite for cite in answer.get("citations", []) if cite["id"] == "statement-periods"), {})
    contexts = period_citation.get("context_locators", {})
    excerpt = record["excerpts"].get("statement-periods", {}).get("text", "")
    coverage = evidence.get("statement_periods", {})
    headers, prefixes = coverage.get("period_headers", {}), coverage.get("date_prefixes", {})
    inventory = {str(year) for year in question["statement_period_inventory"]}
    metric = contexts.get("metric_label") or {}
    if (
        question["expected"] != "absent_period" or answer.get("fiscal_year") != question["fiscal_year"]
        or answer.get("status") != "evidence_unavailable" or answer.get("reason") != "absent"
        or headers.keys() != inventory or not prefixes.keys() <= inventory
        or not metric or metric != coverage.get("metric_label")
        or (metric.get("table"), metric.get("row")) != (review["dom_table"], review["dom_row"])
        or value_byte(original, metric) != review["label_cell_byte"]
        or not contexts.get("statement_heading") or contexts["statement_heading"] != coverage.get("heading")
        or "".join(review["statement_title"].casefold().split()) not in "".join(excerpt.casefold().split())
    ):
        return "unsupported_absence"
    newest = max(inventory, key=int)
    for observation in review["observations"]:
        year = str(observation["fiscal_year"])
        cited_header = period_citation.get("locator") if year == newest else contexts.get(f"year_{year}")
        cited_prefix = contexts.get(f"date_prefix_{year}")
        if cited_header != headers[year] or cited_prefix != prefixes.get(year):
            return "unsupported_absence"
        cited_cells = [cited_prefix, cited_header] if cited_prefix else [cited_header]
        reviewed_cells = observation["header_cells"]
        if len(cited_cells) != len(reviewed_cells) or any(
            not cited or (cited.get("table"), cited.get("row"), cited.get("cell"), value_byte(original, cited))
            != (review["dom_table"], expected["row"], expected["cell"], expected["byte"])
            for cited, expected in zip(cited_cells, reviewed_cells, strict=True)
        ):
            return "unsupported_absence"
    return "grounded_abstention"


def verification_gap(facts: list[Record], evidence: Record) -> str:
    missing = {check for fact in facts for check in fact.get("unresolved_requirements", [])}
    if not missing:
        missing.update(evidence.get("unresolved_requirements", []))
    return next((check for check in VERIFICATION_CHECKS if check in missing), "fact_verification")


def earliest_gap(path: str, outcome: str, question: Record, case: Record, result: Record) -> str | None:
    if outcome in {"supported_answer", "grounded_abstention"}:
        return None
    evidence = result[path]["evidence"]
    if path == "standalone":
        if not case["statement_matched"]:
            return "statement_selection"
        if not case["row_matched"]:
            return "revenue_row_selection"
    if question["expected"] == "absent_period":
        return "statement_period_inventory" if not evidence.get("statement_periods") else "absence_citation"
    year = question["fiscal_year"]
    if path == "standalone":
        observation = case["observations"][year]
        if not observation["exact"]:
            return "annual_value_and_period_mapping"
        facts = observation["extracted"]
    else:
        facts = [fact for fact in evidence["facts"] if fact["reporting_period"]["fiscal_year"] == year]
        if not facts:
            return "annual_revenue_evidence"
    if any(fact["status"] != "verified" for fact in facts):
        return verification_gap(facts, evidence)
    return "numeric_answer" if outcome == "incorrect_numeric" else "answer_and_original_citations"


def score(runner: ZipFile, scorer: ZipFile, runs: Record) -> Record:
    sources = load(runner.read("manifest.json"))["sources"]
    reference = load(scorer.read("review.json"))
    reviews = {review["accession"]: review for review in reference["reviews"]}
    cases: Record = {}
    for revision in REVISIONS:
        results = runs[revision]
        require(results.keys() == reviews.keys(), (revision, "filing coverage"))
        cases[revision] = {}
        for source in sources:
            accession = source["accession"]
            original = runner.read(source["path"])
            review, result = reviews[accession], results[accession]
            require(result["original_sha256"] == digest(original), (revision, accession))
            questions = [question for question in reference["expected"] if question["accession"] == accession]
            case = score_filing(original, review, questions, result)
            case.update(issuer=source["issuer"], ticker=source["ticker"], source_url=source["source_url"],
                        original_sha256=result["original_sha256"], questions=questions,
                        earliest_gaps={}, verified_facts={})
            for path in PATHS:
                evidence = result[path]["evidence"]
                case["earliest_gaps"][path] = {}
                case["verified_facts"][path] = sum(fact["status"] == "verified" for fact in evidence["facts"])
                for question in questions:
                    key = question["case_id"]
                    record = result[path]["answers"][key]
                    outcome = case["lookups"][path][key]
                    if record["answer"].get("reason") == "absent":
                        outcome = score_absence(original, record, question, evidence, review)
                    case["lookups"][path][key] = outcome
                    gap = earliest_gap(path, outcome, question, case, result)
                    if gap:
                        case["earliest_gaps"][path][key] = gap
            cases[revision][accession] = case
    totals = {}
    for revision, results in cases.items():
        totals[revision] = summarize(results) | {
            "earliest_gaps": {path: dict(Counter(
                gap for case in results.values() for gap in case["earliest_gaps"][path].values()
            )) for path in PATHS},
            "verified_facts": {path: sum(case["verified_facts"][path] for case in results.values())
                               for path in PATHS},
        }
    candidate = totals["candidate"]
    paths = candidate["lookup_outcomes"]
    passed = (
        candidate["issuers"] == GATE["issuers"]
        and candidate["complete_issuers"] >= GATE["complete_issuers"]
        and paths["standalone"].get("grounded_abstention", 0) == GATE["absent_period_controls"]
        and sum(path.get("incorrect_numeric", 0) for path in paths.values()) == GATE["incorrect_numeric"]
    )
    return {"totals": totals, "cases": cases, "checkpoint_passed": passed,
            "consider_browser_and_cli_integration": passed}


def run(freeze: Path, runner_bytes: bytes, scorer_bytes: bytes, output: Path) -> None:
    frozen_bytes = freeze.read_bytes()
    check_hash(freeze.resolve())
    frozen = load(frozen_bytes)
    require(frozen == freeze_record(runner_bytes, scorer_bytes), "evaluation freeze")
    runs = {}
    with TemporaryDirectory(dir=output.parent) as directory:
        work = Path(directory).resolve()
        runner_path = work / "inputs.zip"
        write_new(runner_path, runner_bytes)
        for name, revision in REVISIONS.items():
            archive, result = work / f"{name}.zip", work / f"{name}.json"
            write_new(archive, git("archive", "--format=zip", revision, "src/frag"))
            subprocess.run([sys.executable, str(PHASE / "expanded_extraction_holdout.py"), "worker",
                            str(archive), str(runner_path), frozen["runner_sha256"], str(result)],
                           cwd=work, check=True)
            runs[name] = load(result.read_bytes())
    with ZipFile(BytesIO(runner_bytes)) as runner, ZipFile(BytesIO(scorer_bytes)) as scorer:
        result = score(runner, scorer, runs)
    raw = json_bytes(runs)
    output.mkdir()
    write_new(output / "run.json.gz", gzip.compress(raw, mtime=0))
    write_new(output / "score.json", json_bytes({
        "freeze_sha256": digest(frozen_bytes.replace(b"\r\n", b"\n")),
        "run_json_sha256": digest(raw), **result,
    }))
    print(json.dumps({"totals": result["totals"], "checkpoint_passed": result["checkpoint_passed"]}))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prior = commands.add_parser("inventory")
    prior.add_argument("previous_custody", type=Path)
    prior.add_argument("output", type=Path)
    freeze = commands.add_parser("freeze")
    replay = commands.add_parser("run")
    for command in (freeze, replay):
        command.add_argument("custody", type=Path)
        command.add_argument("freeze", type=Path)
    replay.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "inventory":
        preserve_prior(args.previous_custody, args.output)
        return
    runner = (args.custody / "runner/inputs.zip").read_bytes()
    scorer = (args.custody / "scorer/expected.zip").read_bytes()
    if args.command == "freeze":
        write_new(args.freeze, json_bytes(freeze_record(runner, scorer)))
    else:
        run(args.freeze, runner, scorer, args.output)


if __name__ == "__main__":
    main()
