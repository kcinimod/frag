"""Seal, freeze, and replay the issue #85 revenue lookup evaluation."""

import argparse
from collections import Counter
import gzip
from io import BytesIO
from inspect import signature
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from expanded_extraction_holdout import (
    ROOT, exact_match, git, json_bytes, lookup_plan, score_answer, value_byte, write_new,
)
from fresh_verification_holdout import PATHS, check_hash, score_absence, verification_gap
from prepare_fresh_verification import OriginalTables, cover_incorporation, first_filing, review_filing
from revenue_extraction_fresh_replay import block_sockets
from verify_expanded_extraction import PHASE, digest, disjointness, issuer_key, load, require, verify_cohort


Record = dict[str, Any]
PUBLIC = PHASE / "fresh-lookup"
HISTORICAL = PHASE / "fresh-verification"
REVISIONS = {
    "baseline": "b3603b788b0b350c75f1f3dd9e30a6b1f3f75f46",
    "candidate": "88b99cac9afc24f31d12385772cc18baca4856e2",
}
GATE = {"issuers": 12, "complete_issuers": 11, "absent_period_controls": 4, "unsafe_numeric": 0}
DOMESTIC = {"Delaware", "Maryland", "Virginia", "New Jersey", "Ohio"}
CHECKS = (
    Path(__file__), PHASE / "FRESH_LOOKUP_PROTOCOL.md", PUBLIC / "order.json",
    PHASE / "fresh_verification_holdout.py", PHASE / "expanded_extraction_holdout.py",
    PHASE / "prepare_fresh_verification.py", PHASE / "verify_expanded_extraction.py",
    PHASE / "revenue_extraction_fresh_replay.py", ROOT / "uv.lock",
    PHASE / "expanded-extraction/prior-inventory.json", HISTORICAL / "prior-inventory.json",
    HISTORICAL / "freeze.json", ROOT / "tests/test_fresh_lookup_holdout.py",
)


def issuer_order() -> list[tuple[str, int]]:
    order = load((PUBLIC / "order.json").read_bytes())
    return [(ticker, cik) for ticker, cik in order["primary"] + order["reserves"]]


def zip_write(archive: ZipFile, name: str, payload: bytes) -> None:
    archive.writestr(ZipInfo(name), payload, compress_type=ZIP_DEFLATED)


def seal(downloads: Path, selections: Path, custody: Path) -> None:
    decisions = load(selections.read_bytes())
    sources, reviews, questions, expected = [], [], [], []
    (custody / "runner").mkdir(parents=True)
    (custody / "scorer").mkdir()
    with (ZipFile(custody / "runner/inputs.zip", "x") as runner,
          ZipFile(custody / "scorer/expected.zip", "x") as scorer):
        for ticker, cik in issuer_order():
            if ticker in decisions["excluded"]:
                continue
            choice = decisions["reviewed"][ticker]
            payloads = {name: (downloads / ticker / name).read_bytes()
                        for name in ("original.htm", "submissions.json", "companyfacts.json")}
            original = payloads["original.htm"]
            submissions = load(payloads["submissions.json"])
            filed, accession, filename, end = first_filing(submissions)
            review = review_filing(OriginalTables(original), choice, load(payloads["companyfacts.json"]), accession)
            review["row_context"] = choice.get("row_context")
            reviews.append(review)
            issuer = submissions["name"]
            path = f"{accession}/original.htm"
            sources.append({
                "ticker": ticker, "issuer": issuer, "cik": f"{cik:010}", "accession": accession,
                "form": "10-K", "filing_date": filed, "report_end": end, "path": path,
                "source_url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{filename}",
                "incorporation": cover_incorporation(original),
                "family_names": sorted({issuer_key(issuer),
                                        *(issuer_key(entry["name"]) for entry in submissions["formerNames"]),
                                        *(issuer_key(name) for name in choice.get("family_names", []))}),
                "family_ciks": [f"{value:010}" for value in choice.get("family_ciks", [])],
                "file_sha256": {name: digest(data) for name, data in payloads.items()},
            })
            years = [obs["fiscal_year"] for obs in review["observations"]]
            controls = [min(years) - 1] if len(sources) <= GATE["absent_period_controls"] else []
            for year in years + controls:
                case = {"case_id": f"{ticker}-{year}", "accession": accession, "fiscal_year": year}
                questions.append(case | {"question": f"What was revenue in FY{year}?"})
                expected.append(case | {"expected": "present" if year in years else "absent_period",
                                        "statement_period_inventory": years})
            for name, data in payloads.items():
                zip_write(scorer if name == "companyfacts.json" else runner, f"{accession}/{name}", data)
            if len(sources) == GATE["issuers"]:
                break
        zip_write(runner, "manifest.json", json_bytes({
            "cohort": "held_out", "sources": sources, "questions": questions,
        }))
        zip_write(scorer, "review.json", json_bytes({
            "cohort": "held_out", "reviews": reviews, "expected": expected,
        }))
        zip_write(scorer, "selection.json", json_bytes(decisions))
    with ZipFile(custody / "runner/inputs.zip") as runner, ZipFile(custody / "scorer/expected.zip") as scorer:
        audit_cohort(runner, scorer)


def audit_cohort(runner: ZipFile, scorer: ZipFile) -> Record:
    manifest = load(runner.read("manifest.json"))
    reference = load(scorer.read("review.json"))
    selection = load(scorer.read("selection.json"))
    sources, coverage = verify_cohort(runner, reference, scorer, "held_out")
    require(coverage["observations"] == 36 and coverage["questions"] == 40
            and all(len(review["observations"]) == 3 for review in reference["reviews"]), "question coverage")
    considered = issuer_order()
    eligible = [(ticker, f"{cik:010}") for ticker, cik in considered if ticker not in selection["excluded"]][:12]
    require([(source["ticker"], source["cik"]) for source in sources] == eligible, "eligibility order")
    require(set(selection["reviewed"]) == {ticker for ticker, _ in eligible}
            and all(selection["excluded"].values()), "eligibility decisions")
    controls = {q["accession"] for q in reference["expected"] if q["expected"] == "absent_period"}
    require(controls == {source["accession"] for source in sources[:4]}, "prespecified controls")
    require(sorted(runner.namelist()) == sorted(["manifest.json", *(
        f'{source["accession"]}/{name}' for source in sources for name in ("original.htm", "submissions.json")
    )]), "runner archive membership")
    require(sorted(scorer.namelist()) == sorted(["review.json", "selection.json", *(
        f'{source["accession"]}/companyfacts.json' for source in sources
    )]), "scorer archive membership")
    for source in sources:
        require(cover_incorporation(runner.read(source["path"])) == source["incorporation"]
                and source["incorporation"] in DOMESTIC, (source["ticker"], "domestic incorporation"))
    earlier = load((PHASE / "expanded-extraction/prior-inventory.json").read_bytes())["originals"]
    expanded = load((HISTORICAL / "prior-inventory.json").read_bytes())
    historical = load((HISTORICAL / "freeze.json").read_bytes())["cohort"]["filings"]
    return {
        "coverage": coverage,
        "disjointness": disjointness(earlier + expanded["previous_holdout"] + historical,
                                     expanded["development"], sources),
        "prior_inventory_counts": {
            "earlier_originals": len(earlier), "issue_65_development": len(expanded["development"]),
            "issue_65_holdout": len(expanded["previous_holdout"]), "issue_77_holdout": len(historical),
        },
        "filings": sources, "questions": manifest["questions"], "eligibility_exclusions": selection["excluded"],
    }


def freeze_record(runner_bytes: bytes, scorer_bytes: bytes) -> Record:
    with ZipFile(BytesIO(runner_bytes)) as runner, ZipFile(BytesIO(scorer_bytes)) as scorer:
        cohort = audit_cohort(runner, scorer)
    return {
        "issue": 85, "gate": GATE, "python": sys.version.split()[0],
        "revisions": {name: {"commit": revision, "source_tree": git(
            "rev-parse", f"{revision}:src/frag",
        ).decode().strip()} for name, revision in REVISIONS.items()},
        "checks_sha256": {path.relative_to(ROOT).as_posix(): check_hash(path) for path in CHECKS},
        "runner_sha256": digest(runner_bytes), "scorer_sha256": digest(scorer_bytes), "cohort": cohort,
    }


def checkpoint(standalone: Record) -> bool:
    outcomes: dict[str, int] = standalone["lookup_outcomes"]
    return bool(
        standalone["issuers"] == GATE["issuers"]
        and standalone["complete_issuers"] >= GATE["complete_issuers"]
        and outcomes.get("grounded_abstention", 0) == GATE["absent_period_controls"]
        and outcomes.get("incorrect_numeric", 0) + outcomes.get("unsupported_numeric", 0) == GATE["unsafe_numeric"]
    )


def reviewed_cells(original: bytes, review: Record) -> dict[int, Record]:
    lower = original.lower()
    cells = {}
    for expected in review["observations"]:
        year = expected["fiscal_year"]
        inline = expected["original_byte_offset"]
        cell = lower.rfind(b"<td", 0, inline)
        require(0 <= cell < inline < lower.find(b"</td", cell), (review["accession"], year, "original value cell"))
        cells[year] = {"expected": expected, "value_cell_byte": cell}
    return cells


def mapping_checks(
    original: bytes, review: Record, cells: dict[int, Record], selection: Record, path: str, evidence: Record,
) -> Record:
    if path == "standalone":
        facts = selection["observations"]
        selected = selection["selected"] or {}
        table = f'table-{review["dom_table"]}'
        statement_matched = selected.get("table_id") == table
        row_matched = statement_matched and selected.get("row_id") == f'{table}/row-{review["dom_row"]}'
    else:
        facts = evidence["facts"]
        locators = [fact["locators"]["metric_label"] for fact in facts if fact["locators"].get("metric_label")]
        coverage = evidence.get("statement_periods", {}).get("metric_label")
        if coverage:
            locators.append(coverage)
        statement_matched = any(locator.get("table") == review["dom_table"] for locator in locators) if locators else None
        row_matched = any((locator.get("table"), locator.get("row")) == (review["dom_table"], review["dom_row"])
                          for locator in locators) if locators else None
    observations = {}
    for year, reference in cells.items():
        expected = reference["expected"]
        extracted = [fact for fact in facts if fact["reporting_period"]["fiscal_year"] == year]
        locator = extracted[0]["locators"].get("value", {}) if len(extracted) == 1 else {}
        exact = (
            row_matched is True and len(extracted) == 1
            and extracted[0]["reporting_period"]["kind"] == "annual"
            and (locator.get("table"), locator.get("row"), locator.get("cell"))
            == (review["dom_table"], review["dom_row"], expected["dom_cell"])
            and exact_match(original, extracted[0], expected, reference["value_cell_byte"])
        )
        observations[year] = {**reference, "extracted": extracted,
                              "exact": exact, "verified": exact and extracted[0]["status"] == "verified"}
    return {"statement_matched": statement_matched, "row_matched": row_matched,
            "verified_annual_facts": sum(fact["status"] == "verified"
                                         and fact["reporting_period"]["kind"] == "annual" for fact in facts),
            "observations": observations, "complete": all(obs["exact"] for obs in observations.values())}


def score_lookup_absence(original: bytes, record: Record, question: Record, evidence: Record, review: Record) -> str:
    headers = [obs["header_cells"] for obs in review["observations"]]
    anchor = headers[0][0]
    if all(len(cells) == 2 and cells[0] == anchor for cells in headers):
        citations: list[Record] = record["answer"].get("citations", [])
        citation = next((cite for cite in citations if cite["id"] == "statement-periods"), {})
        annual = citation.get("context_locators", {}).get("annual_header")
        if annual:
            if (annual != evidence.get("statement_periods", {}).get("annual_header")
                    or (annual.get("table"), annual.get("row"), annual.get("cell"), value_byte(original, annual))
                    != (review["dom_table"], anchor["row"], anchor["cell"], anchor["byte"])):
                return "unsupported_absence"
            review = {**review, "observations": [
                {**obs, "header_cells": obs["header_cells"][1:]} for obs in review["observations"]
            ]}
    return score_absence(original, record, question, evidence, review)


def first_gap(checks: Record, question: Record, outcome: str, evidence: Record) -> Record | None:
    if outcome in {"supported_answer", "grounded_abstention"}:
        return None
    year = question["fiscal_year"]
    detail = next((item for item in evidence.get("diagnostics", []) if item.get("fiscal_year", year) == year), None)
    observation = checks["observations"].get(year)
    if checks["statement_matched"] is None:
        message = detail["message"].casefold() if detail else ""
        recorded_checks = {
            "cover fields": "source_identity_verification",
            "one total revenue row": "revenue_row_selection",
            "currency or scale": "original_currency_or_scale",
        }
        stage = next((check for text, check in recorded_checks.items() if text in message),
                     detail["code"] if detail else "statement_selection_unobserved")
    elif not checks["statement_matched"]:
        stage = "statement_selection"
    elif not checks["row_matched"]:
        stage = "revenue_row_selection"
    elif question["expected"] == "absent_period":
        stage = "absence_citation" if evidence.get("statement_periods") else "statement_period_inventory"
    elif not observation["exact"]:
        stage = "annual_value_and_period_mapping"
    elif not observation["verified"]:
        stage = verification_gap(observation["extracted"], evidence)
    else:
        stage = outcome if outcome.endswith("_numeric") else "answer_and_original_citations"
    return {"check": stage, "first_diagnostic": detail}


def score(runner: ZipFile, scorer: ZipFile, runs: Record) -> Record:
    sources = load(runner.read("manifest.json"))["sources"]
    reference = load(scorer.read("review.json"))
    reviews = {review["accession"]: review for review in reference["reviews"]}
    cases: Record = {}
    totals: Record = {}
    for variant in REVISIONS:
        require(runs[variant].keys() == reviews.keys(), (variant, "filing coverage"))
        cases[variant] = {}
        for source in sources:
            accession = source["accession"]
            original, review = runner.read(source["path"]), reviews[accession]
            result = runs[variant][accession]
            require(result["original_sha256"] == digest(original), (variant, accession))
            cells = reviewed_cells(original, review)
            questions = [case for case in reference["expected"] if case["accession"] == accession]
            paths = {}
            for path in PATHS:
                evidence, answers = (result[path][name] for name in ("evidence", "answers"))
                checks = mapping_checks(original, review, cells, result["selection"], path, evidence)
                require(answers.keys() == {q["case_id"] for q in questions}, (variant, accession, path))
                lookups = {}
                for question in questions:
                    key = question["case_id"]
                    record = answers[key]
                    observation = checks["observations"].get(question["fiscal_year"])
                    if record["answer"]["status"] != "answered" and record["answer"].get("reason") == "absent":
                        outcome = score_lookup_absence(original, record, question, evidence, review)
                    else:
                        outcome = score_answer(original, record, question, observation, evidence, review)
                    lookups[key] = {"outcome": outcome, "first_gap": first_gap(checks, question, outcome, evidence)}
                paths[path] = {**checks, "lookups": lookups}
            cases[variant][accession] = {
                "ticker": source["ticker"], "issuer": source["issuer"], "original_sha256": result["original_sha256"],
                "reviewed_selection": {key: review[key] for key in ("dom_table", "dom_row", "row_context")},
                "questions": questions, "paths": paths,
            }
        totals[variant] = {path: summarize([case["paths"][path] for case in cases[variant].values()]) for path in PATHS}
    passed = checkpoint(totals["candidate"]["standalone"])
    return {"totals": totals, "cases": cases, "checkpoint_passed": passed, "consider_integration": passed}


def summarize(cases: list[Record]) -> Record:
    observations = [obs for case in cases for obs in case["observations"].values()]
    lookups = [lookup for case in cases for lookup in case["lookups"].values()]
    return {
        "issuers": len(cases), "complete_issuers": sum(case["complete"] for case in cases),
        "statements_matched": sum(case["statement_matched"] is True for case in cases),
        "rows_matched": sum(case["row_matched"] is True for case in cases),
        "selection_unobserved": sum(case["statement_matched"] is None for case in cases),
        "observations": len(observations), "exact_mappings": sum(obs["exact"] for obs in observations),
        "exact_verified_facts": sum(obs["verified"] for obs in observations),
        "verified_annual_facts": sum(case["verified_annual_facts"] for case in cases),
        "lookup_outcomes": dict(Counter(lookup["outcome"] for lookup in lookups)),
        "first_gaps": dict(Counter(lookup["first_gap"]["check"] for lookup in lookups if lookup["first_gap"])),
    }


def run_worker(archive: Path, runner_path: Path, runner_hash: str, output: Path) -> None:
    sys.addaudithook(block_sockets)
    sys.path.insert(0, f"{archive}/src")
    from frag import revenue_selection
    from frag.citations import citation_text
    from frag.lookup import ask_revenue
    from frag.store import SourceError
    from frag.verification import inspect_revenue

    module_file = revenue_selection.__file__
    require(module_file is not None and Path(module_file).is_relative_to(archive), "production import")
    rules_options = (
        {"include_statement_periods": True}
        if "include_statement_periods" in signature(revenue_selection.run_rules).parameters else {}
    )
    payload = runner_path.read_bytes()
    require(digest(payload) == runner_hash, "runner archive hash")
    cases = {}
    with ZipFile(BytesIO(payload)) as runner:
        manifest = load(runner.read("manifest.json"))
        for filing in manifest["sources"]:
            original = runner.read(filing["path"])
            source_hash = digest(original)
            accession = filing["accession"]
            require(source_hash == filing["file_sha256"]["original.htm"], accession)
            metadata = {key: filing[key] for key in ("accession", "form", "filing_date", "source_url")}
            metadata.update(company=filing["issuer"], provenance={"kind": "local_original"},
                            source_id=f"sha256:{source_hash}", source_hash=source_hash)
            inventory = revenue_selection.filing_inventory(original)
            selected = revenue_selection.run_rules(inventory, metadata, **rules_options)
            standalone = {"facts": selected["observations"], **{
                key: selected[key] for key in (
                    "diagnostics", "unresolved_requirements", "parser_version", "evidence_version", "statement_periods",
                ) if key in selected
            }}
            workflow = inspect_revenue(original, metadata)
            outcomes = {}
            for path, evidence in zip(PATHS, (standalone, workflow), strict=True):
                answers = {}
                for question in manifest["questions"]:
                    if question["accession"] != accession:
                        continue
                    answer = ask_revenue(metadata | evidence, question["question"], lookup_plan)
                    excerpts = {}
                    for citation in answer.get("citations", []):
                        try:
                            excerpts[citation["id"]] = {"text": citation_text(original, source_hash, citation)}
                        except SourceError as exc:
                            excerpts[citation["id"]] = {"error": str(exc)}
                    answers[question["case_id"]] = {"answer": answer, "excerpts": excerpts}
                outcomes[path] = {"evidence": evidence, "answers": answers}
            cases[accession] = {"original_sha256": source_hash, "selection": selected, **outcomes}
    write_new(output, json_bytes(cases))


def run(custody: Path, output: Path) -> None:
    sys.addaudithook(block_sockets)
    freeze = custody / "freeze.json"
    freeze_hash = check_hash(freeze.resolve())
    frozen = load(freeze.read_bytes())
    runner_bytes = (custody / "runner/inputs.zip").read_bytes()
    scorer_bytes = (custody / "scorer/expected.zip").read_bytes()
    require(frozen == freeze_record(runner_bytes, scorer_bytes), "evaluation freeze")
    runs = {}
    with TemporaryDirectory(dir=output.parent) as directory:
        work = Path(directory).resolve()
        runner_path = work / "inputs.zip"
        write_new(runner_path, runner_bytes)
        for name, revision in REVISIONS.items():
            archive, worker_output = work / f"{name}.zip", work / f"{name}.json"
            write_new(archive, git("archive", "--format=zip", revision, "src/frag"))
            subprocess.run([sys.executable, str(Path(__file__).resolve()), "worker",
                            str(archive), str(runner_path), frozen["runner_sha256"], str(worker_output)],
                           cwd=work, check=True)
            runs[name] = load(worker_output.read_bytes())
    with ZipFile(BytesIO(runner_bytes)) as runner, ZipFile(BytesIO(scorer_bytes)) as scorer:
        result = score(runner, scorer, runs)
    raw = json_bytes(runs)
    output.mkdir()
    write_new(output / "run.json.gz", gzip.compress(raw, mtime=0))
    write_new(output / "score.json", json_bytes({"freeze_sha256": freeze_hash, "run_json_sha256": digest(raw), **result}))
    print(json.dumps({"totals": result["totals"], "checkpoint_passed": result["checkpoint_passed"]}, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("seal")
    prepare.add_argument("downloads", type=Path)
    prepare.add_argument("selections", type=Path)
    freeze = commands.add_parser("freeze")
    replay = commands.add_parser("run")
    worker = commands.add_parser("worker")
    worker.add_argument("archive", type=Path)
    worker.add_argument("runner", type=Path)
    worker.add_argument("runner_hash")
    worker.add_argument("output", type=Path)
    for command in (prepare, freeze, replay):
        command.add_argument("custody", type=Path)
    replay.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "seal":
        seal(args.downloads, args.selections, args.custody)
    elif args.command == "freeze":
        runner = (args.custody / "runner/inputs.zip").read_bytes()
        scorer = (args.custody / "scorer/expected.zip").read_bytes()
        write_new(args.custody / "freeze.json", json_bytes(freeze_record(runner, scorer)))
    elif args.command == "run":
        run(args.custody, args.output)
    else:
        run_worker(args.archive, args.runner, args.runner_hash, args.output)


if __name__ == "__main__":
    main()
