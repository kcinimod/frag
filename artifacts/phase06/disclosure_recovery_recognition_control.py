"""Replay the six retained CAVA coverage replies and check their lookup outcomes for #207."""

import argparse
import gzip
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from frag.annual_note_claims import (
    _apply_recognition_coverage, _check_recognition_coverage, _sources, _targeted_discovery,
)
from frag.citations import citation_lines
from frag.filing_claims import ClaimCalls, replay_claim_call
from frag.lookup import ask_revenue, lookup_citation
from frag.revenue_selection import filing_inventory
from revenue_extraction_fresh_replay import block_sockets
from whole_filing_measurement import check_hash, save


EVIDENCE = Path(__file__).resolve().parent
PARTIAL_REFS = ("8:1195649", "8:1198621")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def planner_input(request):
    system, user = request["messages"]
    return {key: value for key, value in request.items() if key != "model"} | {
        "messages": [system, user | {"content": json.loads(user["content"])}],
    }


def run(output):
    sys.addaudithook(block_sockets)
    annual = EVIDENCE / "annual-lookup-evaluation"
    observations = annual / "remaining-evidence/captures.zip"
    replies = EVIDENCE / "recognition-coverage-validation.zip"
    check_hash(observations, "f5cf78b9ff51b05d88c248ed2817ab4fd8217da5ee64518134377bfba4d39ca1")
    check_hash(replies, "75019ef0d8cae8f76fb11c9d8bac97b863ab2f40d54c2d62bf2d7ff1ae1fe801")
    with ZipFile(annual / "custody.zip") as custody, ZipFile(BytesIO(custody.read("runner/inputs.zip"))) as runner:
        manifest = json.loads(runner.read("manifest.json"))
        source = next(row for row in manifest["sources"] if row["ticker"] == "CAVA")
        original = runner.read(source["path"])
    inventory = filing_inventory(original)
    require(inventory.original_sha256 == source["file_sha256"]["original.htm"], "CAVA original hash differs.")
    lines = original.decode("utf-8").splitlines()
    output.mkdir(parents=True)
    summary = {}
    questions = {row["case_id"]: row["question"] for row in manifest["questions"]}
    with ZipFile(observations) as cases, ZipFile(replies) as saved:
        for year in (2022, 2023, 2024):
            key = f"CAVA-{year}"
            case = json.loads(gzip.decompress(cases.read(f"candidate/{key}.json.gz")))["case"]
            require(case["original_sha256"] == inventory.original_sha256, f"{key} original differs.")
            fact = case["lookup"]["fact"]
            statement = fact["locators"]["value"]["table"]
            discovery = _targeted_discovery(inventory, statement)
            available = _sources(inventory, statement)
            decisions = [{"status": "supported", "topic": "revenue_recognition", "sources": list(PARTIAL_REFS),
                          "locators": [available[ref].locator for ref in PARTIAL_REFS]}]
            for arm in ("partial", "complete"):
                name = f"{key}-{arm}.json"
                retained = json.loads(saved.read(f"cava/{name}"))
                calls = ClaimCalls(lambda stage, request: replay_claim_call(retained["calls"], stage, request))
                coverage, sources = _check_recognition_coverage(inventory, calls, fact, discovery,
                                                               decisions if arm == "partial" else None, recover=False)
                require(coverage.record() == retained["coverage"] and calls.records == retained["calls"],
                        f"{key} {arm} coverage replay differs.")
                original_notes = [note for note in fact["applicable_notes"] if note["title"].casefold() != "revenue recognition"]
                if arm == "partial":
                    original_notes += [{"id": f"disclosure-{ref.replace(':', '-')}", "number": None,
                                        "title": "Revenue recognition", "locator": available[ref].locator}
                                       for ref in PARTIAL_REFS]
                updated = _apply_recognition_coverage(fact | {"applicable_notes": original_notes}, coverage, sources)
                lookup_source = {"source_id": fact["source_id"], "source_hash": inventory.original_sha256,
                                 "parser_version": fact["parser_version"], "diagnostics": case["diagnostics"],
                                 "period_interpretation": case["period_interpretation"],
                                 "statement_periods": case["statement_periods"], "facts": [updated]}
                expected_plan = case["lookup"]["plan"]

                def planner(payload):
                    require(arm == "complete", f"{key} planned a provisional amount.")
                    require(planner_input(payload) == planner_input(expected_plan["request"]),
                            f"{key} upstream planner input differs.")
                    return expected_plan["reply"]

                answer = ask_revenue(lookup_source, questions[key], planner)
                require(updated["normalized_amount"] == fact["normalized_amount"], f"{key} amount differs.")
                if arm == "complete":
                    require(not coverage.missing and answer["status"] == "answered", f"{key} complete policy failed.")
                    require(answer["fact"]["normalized_amount"] == fact["normalized_amount"], f"{key} answer differs.")
                else:
                    require(coverage.missing == ["Restaurant revenue"] and updated["status"] == "provisional"
                            and answer["status"] == "evidence_unavailable" and "fact" not in answer
                            and "Restaurant revenue" in answer["message"], f"{key} partial policy released.")
                citations = answer["citations"]
                citation_ids = {citation["id"] for citation in citations}
                required_ids = {f"disclosure-{link['policy_source'].replace(':', '-')}" for link in coverage.links.values()}
                require({"revenue", *required_ids} <= citation_ids, f"{key} {arm} lacks policy or amount citations.")
                excerpts = {}
                for citation in citations:
                    reopened = lookup_citation(lookup_source, year, citation["id"])
                    require(reopened == citation, f"{key} {arm} returned a citation that cannot be resolved.")
                    excerpts[citation["id"]] = citation_lines(lines, inventory.original_sha256, reopened)
                receipt = {"original_sha256": inventory.original_sha256, "answer": answer, "coverage": coverage.record(),
                           "coverage_calls": calls.records, "citation_excerpts": excerpts}
                save(output / name, receipt)
                summary[f"{key}-{arm}"] = {"answer": answer["status"], "missing": coverage.missing,
                                           "calls": len(calls.records), "citations_reopened": len(excerpts)}
    save(output / "summary.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output)
