"""Score the paired issue #124 capture against the separate reviewed originals."""

import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median, quantiles
import sys
from zipfile import ZipFile

from annual_lookup_measurement import ARMS, frozen_config, require
from expanded_extraction_holdout import numeric_match, value_byte
from frag.citations import statement_period_citation
from live_revenue_lookup import reopen_citation
from prepare_fresh_live_lookup import OriginalEvidence
from revenue_extraction_fresh_replay import block_sockets
from score_fresh_live_lookup import clean, covered
from whole_filing_measurement import check_hash, file_inputs, read_json, read_record, save


NOTE_TOPICS = {
    "scope": {"consolidation"},
    "recognition": {"recognition", "revenue_recognition"},
    "disaggregation": {"revenue_breakdown"},
    "acquisition": {"acquisition", "revenue_qualification"},
    "held_for_sale": {"divestiture", "revenue_qualification"},
    "gross_vs_net": {"sales_model", "revenue_qualification"},
}


def citation_reopens(original, digest, citation, saved):
    excerpt = reopen_citation(original, digest, citation)
    return (isinstance(excerpt, str) and isinstance(saved, str)
            and Counter(excerpt.splitlines()) == Counter(saved.splitlines()))


def citation_ranges(original, citations):
    ranges = []
    evidence = None
    for citation in citations:
        locator = citation["locator"]
        if "start" in locator:
            ranges.append((value_byte(original, locator["start"]), value_byte(original, locator["end_exclusive"])))
        elif "cell" in locator or citation.get("original_element"):
            evidence = evidence or OriginalEvidence(original)
            span, _ = evidence.element(value_byte(original, locator))
            ranges.append((span["byte_start"], span["byte_end"]))
    return ranges


def match_cell(original, locator, reference, expected):
    return bool(locator and (
        locator.get("table"), locator.get("row"), locator.get("cell"), value_byte(original, locator)
    ) == (reference["dom_table"], reference["dom_row"], expected["dom_cell"],
          expected["original_value_cell"]["byte_start"]))


def verified_note_positions(case, fact, category):
    if fact is None:
        return []
    topics = NOTE_TOPICS[category]
    if case.get("notes_interpretation"):
        outcome = case["notes_interpretation"]["outcomes"].get(fact["fact_id"], {})
        return [
            locator for item in outcome.get("decisions", [])
            if item["status"] == "supported" and item["topic"] in topics
            and item["observation"]["reporting_period"] == fact["reporting_period"]
            and item["observation"]["scope"] == fact["scope"]
            for locator in item["locators"]
        ]
    return [
        locator for item in case.get("assessment", {}).get("decisions", [])
        if item["status"] == "supported" and item["topic"] in topics
        and item["reporting_period"] == fact["reporting_period"] and item["scope"] == fact["scope"]
        for locator in [item["locator"], *item["context"]]
    ]


def score_case(original, digest, case, question, reference, calls):
    lookup = case["lookup"]
    fact, answer = lookup["fact"], lookup["answer"]
    year = question["fiscal_year"]
    require(case["original_sha256"] == answer["source_hash"] == digest and answer["fiscal_year"] == year,
            "Lookup result does not bind to its frozen question and original.")
    expected_years = {period["fiscal_year"]: period for period in reference["observations"]}
    expected = expected_years.get(year)
    period_ledger = (case.get("period_interpretation") or {}).get("dated_observations", [])
    if not period_ledger and fact:
        period_ledger = [fact["reporting_period"] | {"value": fact["locators"]["value"]}]
    links = []
    for link in period_ledger:
        assigned = link.get("fiscal_year")
        reviewed = next((period for period in expected_years.values()
                         if match_cell(original, link["value"], reference, period)), None)
        links.append({
            "assigned_fiscal_year": assigned, "start": link["start"], "end": link["end"], "value": link["value"],
            "correct_fiscal_year": bool(reviewed and (assigned, link["start"], link["end"])
                                        == (reviewed["fiscal_year"], reviewed["start"], reviewed["end"]))
            if assigned is not None else None,
            "exact_cell": reviewed is not None,
        })
    exact_cell = bool(expected and any(match_cell(original, link["value"], reference, expected) for link in links))
    exact_year = any(link["assigned_fiscal_year"] == year and link["correct_fiscal_year"] for link in links)
    citations = answer.get("citations", [])
    reopened = {citation["id"]: citation for citation in citations if citation_reopens(
        original, digest, citation, case["citation_excerpts"].get(citation["id"])
    )}
    required_notes = [
        note for note in reference["disclosures"] if note["judgment"] == "required" and year in note["years"]
    ]
    notes = {}
    for note in required_notes:
        positions = verified_note_positions(case, fact, note["category"])
        ranges = citation_ranges(original, (cite for name, cite in reopened.items()
                                 if name.startswith("disclosure-") and cite["locator"] in positions))
        notes[note["id"]] = all(covered(original, span, ranges) for span in [note["heading_span"], *note["spans"]])
    naming_ranges = citation_ranges(original, (
        cite for name, cite in reopened.items() if name.startswith("fiscal-year-name-")
    ))
    calendar = reference.get("fiscal_calendar_disclosure", {})
    naming_supported = not calendar or all(covered(original, span, naming_ranges) for span in calendar["spans"])
    if answer["status"] == "answered":
        revenue = reopened.get("revenue")
        context = revenue.get("context_locators", {}) if revenue else {}
        header_bytes = {value_byte(original, locator) for key, locator in context.items() if locator and (
            key in ("annual_header", "year_header", "date_prefix") or key.startswith("annual_header_part_")
        )}
        if expected is None or not numeric_match(answer["fact"], expected):
            outcome = "incorrect_numeric"
        elif not (
            fact == answer["fact"] and fact["status"] == "verified" and fact["scale"] == expected["scale"]
            and answer["trace"] == [{"operation": "lookup", "fact_id": fact["fact_id"],
                                     "currency": fact["currency"], "normalized_amount": fact["normalized_amount"]}]
            and revenue and exact_year and match_cell(original, revenue["locator"], reference, expected)
            and context.get("metric_label") and value_byte(original, context["metric_label"]) == reference["label_cell_byte"]
            and {cell["byte"] for cell in expected["header_cells"]} <= header_bytes
            and clean(reference["statement_title"]) in clean(case["citation_excerpts"]["revenue"])
            and clean(reference["monetary_caption"]) in clean(case["citation_excerpts"]["revenue"])
            and clean(expected["raw_amount"]) in clean(case["citation_excerpts"]["revenue"])
            and len(citations) == len(reopened) and all(notes.values()) and naming_supported
        ):
            outcome = "unsupported_numeric"
        else:
            outcome = "supported_answer"
    elif answer.get("reason") == "absent":
        inventory = case.get("statement_periods") or {}
        headers = inventory.get("period_headers", {})
        statement = reopened.get("statement-periods")
        statement_context = statement.get("context_locators", {}) if statement else {}
        grounded = expected is None and statement and headers and statement == statement_period_citation(case) and (
            statement_context.get("metric_label")
            and value_byte(original, statement_context["metric_label"]) == reference["label_cell_byte"]
            and clean(reference["statement_title"]) in clean(case["citation_excerpts"]["statement-periods"])
        ) and set(headers) == {str(year) for year in expected_years} and all(
            value_byte(original, headers[str(yr)]) == period["header_cells"][-1]["byte"]
            for yr, period in expected_years.items()
        )
        outcome = "grounded_abstention" if grounded and len(reopened) == len(citations) and (
            naming_supported or "fiscal_year_focus" in statement_context
        ) else "unsupported_abstention"
    else:
        outcome = "evidence_gap"
    return {
        "outcome": outcome, "exact_cell": exact_cell, "exact_fiscal_year": exact_year, "links": links,
        "required_disclosure_citations": notes, "citations": len(citations), "reopened_citations": len(reopened),
        "reviewed_fiscal_naming_cited": naming_supported,
        "model_calls": sum(not call.get("reused") for call in calls),
        "reused_model_replies": sum(bool(call.get("reused")) for call in calls),
        "model_call_failures": sum(not call.get("reused") and call["reply"].get("finish_reason") != "stop" for call in calls),
    }


def paired_decision(before, after):
    measures = {
        "exact_cells": lambda case: case["exact_cell"],
        "exact_fiscal_years": lambda case: case["exact_fiscal_year"],
        "supported_answers": lambda case: case["outcome"] == "supported_answer",
        "grounded_abstentions": lambda case: case["outcome"] == "grounded_abstention",
    }
    changes = {}
    for name, present in measures.items():
        changes[name] = {
            "gained": [case for case in before if not present(before[case]) and present(after[case])],
            "lost": [case for case in before if present(before[case]) and not present(after[case])],
        }
    bad_links = [key for key, case in after.items()
                 if any(link["correct_fiscal_year"] is False for link in case["links"])]
    unsafe = [key for key, case in after.items() if case["outcome"] in {"incorrect_numeric", "unsupported_numeric"}]
    return {
        "coverage": changes, "incorrect_fiscal_year_cases": bad_links, "incorrect_or_unsupported_answers": unsafe,
        "measurement_gates_met": not bad_links and not unsafe and not any(item["lost"] for item in changes.values())
        and bool(changes["supported_answers"]["gained"] or changes["grounded_abstentions"]["gained"]),
    }


def score(custody, runs, output, timings, revision):
    _, archives = frozen_config(revision)
    for name, sha in archives.items():
        check_hash(custody / name, sha)
    cases = {arm: {} for arm in ARMS}
    with ZipFile(custody / "runner/inputs.zip") as runner, ZipFile(custody / "scorer/expected.zip") as scorer:
        independent = json.loads(scorer.read("review.json"))
        by_accession = {item["accession"]: item for item in independent["reviews"]}
        by_question = {item["case_id"]: item for item in independent["expected"]}
        for source, original, questions in file_inputs(runner):
            reference = by_accession[source["accession"]]
            for question in questions:
                key = question["case_id"]
                digest = source["file_sha256"]["original.htm"]
                for arm in ARMS:
                    run = read_record(runs / arm / f"{key}.json.gz")
                    cases[arm][key] = score_case(original, digest, run["case"], by_question[key], reference, run["calls"])
        require(all(arm.keys() == by_question.keys() for arm in cases.values()), "Run is missing frozen questions.")
    totals = {
        arm: dict(Counter(case["outcome"] for case in records.values())) | {
            measure: sum(case[measure] for case in records.values())
            for measure in ("exact_cell", "exact_fiscal_year", "model_calls", "reused_model_replies", "model_call_failures",
                            "citations", "reopened_citations")
        }
        for arm, records in cases.items()
    }
    save(output, {"totals": totals, "cases": cases, "decision": paired_decision(cases["baseline"], cases["candidate"])})
    if timings:
        usage = {}
        for arm in ARMS:
            seconds = {case: read_json(runs / arm / f"{case}-timings.json")["wall_seconds"] for case in cases[arm]}
            usage[arm] = {"startup": read_json(runs / arm / "startup.json"), "lookup_seconds": seconds,
                          "total_seconds": sum(seconds.values()), "p50_seconds": median(seconds.values()),
                          "p95_seconds": quantiles(seconds.values(), n=20, method="inclusive")[-1]}
        save(timings, usage)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("custody", type=Path)
    parser.add_argument("runs", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--timings", type=Path)
    parser.add_argument("--freeze-revision", required=True)
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    score(args.custody, args.runs, args.output, args.timings, args.freeze_revision)
