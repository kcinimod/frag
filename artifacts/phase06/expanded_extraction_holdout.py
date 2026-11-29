"""Freeze, run, and replay the #68 expanded extraction holdout offline."""

import argparse
from collections import Counter
from decimal import Decimal
import gzip
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import Any
from unittest.mock import patch
from zipfile import ZipFile

from revenue_extraction_fresh_replay import block_sockets, hashed_bytes, locator_byte
from verify_expanded_extraction import PHASE, PUBLIC, audit, digest, load, require


ROOT = PHASE.parents[1]
RECEIPT = PUBLIC / "receipt.json"
REVISIONS = {
    "baseline": "3f02b8d72f9c141f5cfdd5d063712777dbdf0066",
    "candidate": "a7a301627ca1cd25649fa9ca60a44da69f176e48",
}
GATE = {"complete_issuers": 11, "issuers": 12, "absent_period_controls": 4, "incorrect_numeric": 0}
CHECKS = (
    Path(__file__), PHASE / "verify_expanded_extraction.py",
    PHASE / "revenue_extraction_fresh_replay.py", PHASE / "EXPANDED_EXTRACTION_HOLDOUT_PROTOCOL.md",
    RECEIPT, ROOT / "uv.lock",
)
Record = dict[str, Any]


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=ROOT)


def freeze_record() -> Record:
    files = {}
    for check in CHECKS:
        name = check.relative_to(ROOT).as_posix()
        committed = git("show", f"HEAD:{name}").replace(b"\r\n", b"\n")
        require(check.read_bytes().replace(b"\r\n", b"\n") == committed, f"unfrozen check {name}")
        files[name] = digest(committed)
    return {
        "issue": 68, "gate": GATE, "checks_sha256": files,
        "revisions": {name: {"commit": revision, "source_tree": git(
            "rev-parse", f"{revision}:src/frag"
        ).decode().strip()} for name, revision in REVISIONS.items()},
        "custody_receipt_sha256": digest(RECEIPT.read_bytes()),
        "custody_sha256": load(RECEIPT.read_bytes())["audit"]["sha256"],
    }


def json_bytes(value: Record) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def write_new(path: Path, payload: bytes) -> None:
    with path.open("xb") as stream:
        stream.write(payload)


def lookup_plan(payload: Record) -> str:
    request = json.loads(payload["messages"][1]["content"])
    fact, = (entry for entry in request["evidence"]
             if entry["reporting_period"]["fiscal_year"] == request["requested_fiscal_year"])
    return json.dumps({"operation": "lookup", "fact_id": fact["fact_id"]})


def run_worker(archive: Path, runner_path: Path, runner_hash: str, output: Path) -> None:
    sys.path.insert(0, f"{archive}/src")
    sys.addaudithook(block_sockets)
    from frag import revenue_selection
    from frag.citations import citation_text
    from frag.lookup import ask_revenue
    from frag.store import SourceError
    from frag.verification import inspect_revenue

    require(Path(revenue_selection.__file__).is_relative_to(archive), "production import")
    cases = {}
    with ZipFile(BytesIO(hashed_bytes(runner_path, runner_hash))) as runner:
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
            inspection: Record = {}
            inspect_selected = revenue_selection.inspect_original_revenue

            def retain_inspection(*args: Any, **kwargs: Any) -> Record:
                result = inspect_selected(*args, **kwargs)
                inspection.update(result)
                return result

            # Carry the inspector's original period inventory to the lookup layer.
            with patch.object(revenue_selection, "inspect_original_revenue", retain_inspection):
                selected = revenue_selection.run_rules(inventory, metadata)
            standalone = {"facts": [], "diagnostics": selected["diagnostics"], **inspection}
            workflow = inspect_revenue(original, metadata)
            outcomes = {}
            for path, evidence in (("standalone", standalone), ("filing_workflow", workflow)):
                answers = {}
                for question in manifest["questions"]:
                    if question["accession"] != accession:
                        continue
                    answer = ask_revenue(metadata | evidence, question["question"], lookup_plan)
                    excerpts = {}
                    for citation in answer.get("citations", ()):
                        try:
                            excerpts[citation["id"]] = {"text": citation_text(original, source_hash, citation)}
                        except SourceError as exc:
                            excerpts[citation["id"]] = {"error": str(exc)}
                    answers[question["case_id"]] = {"answer": answer, "excerpts": excerpts}
                outcomes[path] = {"evidence": evidence, "answers": answers}
            cases[accession] = {"original_sha256": source_hash, "selection": selected, **outcomes}
    write_new(output, json_bytes(cases))


def value_byte(original: bytes, locator: Record) -> int:
    bom = b"\xef\xbb\xbf"
    if original.startswith(bom):
        return len(bom) + locator_byte(original[len(bom):], locator)
    return locator_byte(original, locator)


def numeric_match(fact: Record, expected: Record) -> bool:
    period = fact["reporting_period"]
    return (
        fact["normalized_amount"] is not None
        and Decimal(fact["normalized_amount"]) == Decimal(expected["normalized_amount"])
        and all(fact[key] == expected[key] for key in ("currency", "scope"))
        and all(period[key] == expected[key] for key in ("fiscal_year", "start", "end"))
    )


def exact_match(original: bytes, fact: Record, expected: Record, cell: int) -> bool:
    return (
        numeric_match(fact, expected)
        and all(fact[key] == expected[key] for key in ("raw_amount", "scale"))
        and value_byte(original, fact["locators"]["value"]) == cell
    )


def score_answer(
    original: bytes, record: Record, expected: Record, observation: Record | None, evidence: Record,
    row: Record,
) -> str:
    answer, excerpts = record["answer"], record["excerpts"]
    year = expected["fiscal_year"]
    if answer["status"] == "answered":
        fact = answer["fact"]
        if observation is None or answer["fiscal_year"] != year or not numeric_match(fact, observation["expected"]):
            return "incorrect_numeric"
        revenue = next((cite for cite in answer["citations"] if cite["id"] == "revenue"), None)
        return "supported_answer" if (
            exact_match(original, fact, observation["expected"], observation["value_cell_byte"])
            and fact["status"] == "verified" and revenue
            and value_byte(original, revenue["locator"]) == observation["value_cell_byte"]
            and all("text" in excerpt for excerpt in excerpts.values())
        ) else "unsupported_numeric"
    if answer.get("reason") == "absent":
        coverage = evidence["statement_periods"]
        return "grounded_abstention" if (
            expected["expected"] == "absent_period"
            and answer["fiscal_year"] == year
            and sorted(map(int, coverage["period_headers"])) == sorted(expected["statement_period_inventory"])
            and (coverage["metric_label"]["table"], coverage["metric_label"]["row"])
            == (row["dom_table"], row["dom_row"])
            and "text" in excerpts.get("statement-periods", {})
        ) else "unsupported_absence"
    return "evidence_gap"


def score_filing(original: bytes, review: Record, questions: list[Record], run: Record) -> Record:
    observations = {}
    lower = original.lower()
    for expected in review["observations"]:
        year = expected["fiscal_year"]
        inline = expected["original_byte_offset"]
        cell = lower.rfind(b"<td", 0, inline)
        require(0 <= cell < inline < lower.find(b"</td", cell), (review["accession"], year))
        observations[year] = {"expected": expected, "value_cell_byte": cell}

    selection = run["selection"]["selected"] or {}
    table = f'table-{review["dom_table"]}'
    row = f'{table}/row-{review["dom_row"]}'
    statement_matched = selection.get("table_id") == table
    row_matched = statement_matched and selection.get("row_id") == row
    for year, observation in observations.items():
        expected = observation["expected"]
        facts = [fact for fact in run["selection"]["observations"]
                 if fact["reporting_period"]["fiscal_year"] == year]
        match = row_matched and len(facts) == 1 and exact_match(original, facts[0], expected, observation["value_cell_byte"])
        observation.update(exact=match, verified=match and facts[0]["status"] == "verified",
                           extracted=facts)

    lookups = {}
    for path in ("standalone", "filing_workflow"):
        require(run[path]["answers"].keys() == {question["case_id"] for question in questions},
                (review["accession"], path, "question coverage"))
        lookups[path] = {question["case_id"]: score_answer(
            original, run[path]["answers"][question["case_id"]], question,
            observations.get(question["fiscal_year"]), run[path]["evidence"], review,
        ) for question in questions}
    return {
        "statement_matched": statement_matched, "row_matched": row_matched,
        "reviewed_selection": {"table_id": table, "row_id": row},
        "selected": selection or None, "stop": run["selection"]["stop"],
        "observations": observations, "complete": all(obs["exact"] for obs in observations.values()),
        "lookups": lookups,
    }


def summarize(cases: Record) -> Record:
    observations = [obs for case in cases.values() for obs in case["observations"].values()]
    return {
        "issuers": len(cases), "complete_issuers": sum(case["complete"] for case in cases.values()),
        "statements_matched": sum(case["statement_matched"] for case in cases.values()),
        "rows_matched": sum(case["row_matched"] for case in cases.values()),
        "observations": len(observations), "exact": sum(obs["exact"] for obs in observations),
        "verified": sum(obs["verified"] for obs in observations),
        "lookup_outcomes": {path: dict(Counter(
            outcome for case in cases.values() for outcome in case["lookups"][path].values()
        )) for path in ("standalone", "filing_workflow")},
    }


def score(runner: ZipFile, scoring: ZipFile, runs: Record) -> Record:
    manifest = load(runner.read("manifest.json"))
    scoring_data = load(scoring.read("review.json"))
    reviews = {entry["accession"]: entry for entry in scoring_data["reviews"]}
    for name, results in runs.items():
        require(results.keys() == reviews.keys(), (name, "filing coverage"))
    cases = {name: {} for name in REVISIONS}
    for source in manifest["sources"]:
        accession = source["accession"]
        original = runner.read(source["path"])
        questions = [question for question in scoring_data["expected"] if question["accession"] == accession]
        for name, run in runs.items():
            result = run[accession]
            require(result["original_sha256"] == digest(original), (name, accession))
            cases[name][accession] = {
                "issuer": source["issuer"], "ticker": source["ticker"], "cik": source["cik"],
                "original_sha256": result["original_sha256"], "source_url": source["source_url"],
                "questions": questions, **score_filing(original, reviews[accession], questions, result),
            }
    totals = {name: summarize(results) for name, results in cases.items()}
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


def run(freeze: Path, custody: Path, output: Path) -> None:
    frozen_bytes = freeze.read_bytes()
    frozen = load(frozen_bytes)
    require(frozen == freeze_record(), "evaluation freeze")
    receipt = load(RECEIPT.read_bytes())
    runner_path = custody / "runner/inputs.zip"
    scorer_path = custody / "scorer/expected.zip"
    runner_hash = frozen["custody_sha256"]["held_out_inputs"]
    scorer_hash = frozen["custody_sha256"]["held_out_scoring"]
    runner_bytes = hashed_bytes(runner_path, runner_hash)
    scorer_bytes = hashed_bytes(scorer_path, scorer_hash)
    require(audit(custody) == receipt["audit"], "sealed receipt and issuer disjointness")
    runs = {}
    with TemporaryDirectory(dir=output.parent) as directory:
        work = Path(directory).resolve()
        for name, revision in REVISIONS.items():
            archive = work / f"{name}.zip"
            bundle = work / f"{name}.json"
            subprocess.run(["git", "archive", "--format=zip", f"--output={archive}", revision, "src/frag"],
                           cwd=ROOT, check=True)
            subprocess.run([sys.executable, str(Path(__file__).resolve()), "worker", str(archive),
                            str(runner_path.resolve()), runner_hash, str(bundle)], cwd=work, check=True)
            runs[name] = load(bundle.read_bytes())
    with ZipFile(BytesIO(runner_bytes)) as runner, ZipFile(BytesIO(scorer_bytes)) as scoring:
        result = score(runner, scoring, runs)
    raw = json_bytes(runs)
    output.mkdir()
    write_new(output / "run.json.gz", gzip.compress(raw, mtime=0))
    write_new(output / "score.json", json_bytes({
        "freeze_sha256": digest(frozen_bytes), "run_json_sha256": digest(raw),
        "verified_custody": receipt["audit"], **result,
    }))
    print(json.dumps({"totals": result["totals"], "checkpoint_passed": result["checkpoint_passed"]}))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("freeze").add_argument("output", type=Path)
    replay = commands.add_parser("run")
    for field in ("freeze", "custody", "output"):
        replay.add_argument(field, type=Path)
    worker = commands.add_parser("worker")
    worker.add_argument("archive", type=Path)
    worker.add_argument("runner", type=Path)
    worker.add_argument("runner_hash")
    worker.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "freeze":
        write_new(args.output, json_bytes(freeze_record()))
    elif args.command == "run":
        run(args.freeze, args.custody, args.output)
    else:
        run_worker(args.archive, args.runner, args.runner_hash, args.output)


if __name__ == "__main__":
    main()
