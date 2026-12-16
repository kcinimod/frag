"""Replay applicability and standalone as-filed lookups on the opened #90 shortlist."""

import argparse
from collections.abc import Callable
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from applicable_note_experiment import (
    ALPHABET_ARCHIVE_SHA, ALPHABET_ORIGINAL_SHA, BASELINE, CONTROLS_SHA, load_baseline, span_contains,
)
from autodesk_notes_replay import HISTORICAL_PLANNER_ALIAS, standalone_lookups
from expanded_extraction_holdout import json_bytes, write_new
from frag.citations import citation_text
from frag.income_html import original_span
from frag.revenue_selection import FilingInventory, Selection, extract_selection, filing_inventory, run_rules
from frag.store import SourceError
from opened_note_applicability import assess, block_span
from revenue_extraction_fresh_replay import block_sockets, hashed_bytes
from reviewed_extraction_pilot import PHASE, RUNNER_SHA, Record, metadata, sources

SHORTLISTS = {
    "applicable-note-experiment.json.gz": "df48ebe9626f4adcdea30c4c8fa07267c42cf55cc2647f90137390205b7ebda2",
    "expanded-note-discovery.json.gz": "9df7326b51abf3fbb312a83a52726b7be617860d1b99ba5bce430bad0426472c",
}
FIELDS = ("raw_amount", "normalized_amount", "reporting_period", "currency", "scale", "scope")
REVIEW_TOPICS = {
    "consolidation": "consolidation", "recognition": "recognition", "disaggregation": "revenue_breakdown",
    "hedges": "hedge", "transaction_model": "sales_model", "acquisitions": "acquisition",
    "honors": "loyalty", "segment_reconciliation": "revenue_breakdown", "revenue_hedges": "hedge",
    "booking_rate_adjustments": "estimate_change", "ces_divestiture": "divestiture", "terran_orbital": "acquisition",
    "acquisitions_and_divestitures": "acquisition",
}
Discover = Callable[[FilingInventory, Selection], list[Record]]


def shortlist(core: Record, ancillary: Record) -> list[Record]:
    # Review annotations travel with the historical archives. Strip them at the input boundary.
    return [{key: record[key] for key in ("topic", "locator", "excerpt")}
            for record in [*core["candidate_passages"], *ancillary["ancillary_candidates"]]]


def reviewed_targets(core: Record, discovery: Record) -> Record:
    core_locators: Record = core["reviewed_core_locators"]
    return core_locators | {
        group: [{"line": line, "character": character + 1} for _, line, character in locations]
        for group, locations in discovery["reviewed_ancillary_locations"].items()
    }


def covered_groups(records: list[Record], targets: Record) -> list[str]:
    return sorted(group for group, points in targets.items()
                  if all(any(record["topic"] == REVIEW_TOPICS[group] and span_contains(record["locator"], point)
                             for record in records) for point in points))


def score(
    lookup: Record, expected: Record, targets: Record, coverage: list[str], assessment: Record,
    original: bytes, digest: str,
) -> Record:
    fact, answer = lookup["fact"], lookup["answer"]
    exact = (fact is not None and lookup["original_cell"] == expected["original_cell"]
             and all(fact[field] == expected["fact"][field] for field in FIELDS))
    verified = fact is not None and fact["status"] == "verified"
    numeric = answer["status"] == "answered"
    decisions = [decision for decision in assessment["decisions"] if decision["status"] == "supported"]
    supported = covered_groups(decisions, targets)
    citations = answer.get("citations", [])
    excerpts = {}
    try:
        excerpts = {cite["id"]: citation_text(original, digest, cite) for cite in citations}
    except (KeyError, SourceError, ValueError):
        pass
    expected_cell = expected["original_cell"]["citation"]["locator"]
    expected_trace = [{"operation": "lookup", "fact_id": fact["fact_id"] if fact else None,
                       "normalized_amount": expected["fact"]["normalized_amount"],
                       "currency": expected["fact"]["currency"]}]
    note_spans = [cite["locator"] for cite in citations if "start" in cite.get("locator", {})]
    supported_numeric = (exact and verified and answer.get("fact") == fact and answer.get("trace") == expected_trace
                         and len(excerpts) == len(citations)
                         and [cite["locator"] for cite in citations if cite["id"] == "revenue"] == [expected_cell]
                         and set(supported) == targets.keys()
                         and all(any(decision["topic"] == REVIEW_TOPICS[group]
                                     and span_contains(decision["locator"], point)
                                     and decision["locator"] in note_spans for decision in decisions)
                                 for group, points in targets.items() for point in points)
                         and all(note["locator"] in note_spans for note in fact["applicable_notes"]))
    return {"covered_groups": coverage, "supported_groups": supported, "verified_fact": verified,
            "exact_observation": exact, "numeric_answer": numeric, "citation_excerpts": excerpts,
            "incorrect_or_unsupported_numeric": numeric and not supported_numeric,
            "lookup": lookup, **assessment}


def evaluate(
    inventory: FilingInventory, original: bytes, source: Record, selection: Record,
    questions: list[Record], records: list[Record], *, planner_alias: str | None,
    available: list[Record] | None = None,
    render_citation: Callable[[bytes, str, Record], str | Record] = citation_text,
) -> tuple[Record, dict[int, Record]]:
    assessed, decisions = assess(inventory, selection, records if available is None else available, records)
    return standalone_lookups(original, source, assessed, questions, render_citation=render_citation,
                              planner_alias=planner_alias), decisions


def supported_controls(discover: Discover | None = None) -> Record:
    archive_path = PHASE / "expanded-extraction/development-inputs.zip"
    expected = {
        "TJX": (2025, "56360000000", "267a195a79d63c6dbe3763ef245baf6d0d5f0bbf825281ef4bd00dbe99c020eb"),
        "ROST": (2024, "21129219000", "cfb868481664f09e22d9dedffc133a7f9b70f51f7feee806755b9f7f4a5795c3"),
        "GOOG": (2023, "307394000000", ALPHABET_ORIGINAL_SHA),
    }
    with ZipFile(BytesIO(hashed_bytes(archive_path, CONTROLS_SHA))) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        inputs = {filing["ticker"]: (archive.read(filing["path"]), metadata(filing))
                  for filing in manifest["sources"] if filing["ticker"] in {"TJX", "ROST"}}
    alphabet = gzip.decompress(hashed_bytes(PHASE.parent / "phase05/originals/goog-20231231.htm.gz", ALPHABET_ARCHIVE_SHA))
    inputs["GOOG"] = (alphabet, {
        "source_id": f"sha256:{ALPHABET_ORIGINAL_SHA}", "source_hash": ALPHABET_ORIGINAL_SHA,
        "company": "Alphabet Inc.", "form": "10-K", "filing_date": "2024-01-31", "accession": "0001652044-24-000022",
        "source_url": "https://www.sec.gov/Archives/edgar/data/1652044/000165204424000022/goog-20231231.htm",
        "provenance": {"kind": "local_original"},
    })
    output = {}
    for ticker, (original, source) in inputs.items():
        year, amount, digest = expected[ticker]
        inventory = filing_inventory(original)
        if inventory.original_sha256 != digest:
            raise ValueError(f"The {ticker} positive control differs from the pinned original.")
        questions = [{"case_id": ticker, "fiscal_year": year,
                      "question": f"What was reported consolidated revenue in FY{year}?"}]
        selection = run_rules(inventory, source, include_statement_periods=True)
        ordinary = standalone_lookups(original, source, selection, questions,
                                      planner_alias=HISTORICAL_PLANNER_ALIAS)[ticker]
        records = discover(inventory, Selection(**selection["selected"])) if discover else []
        evaluated, assessments = evaluate(inventory, original, source, selection, questions, records,
                                          planner_alias=HISTORICAL_PLANNER_ALIAS)
        lookup = evaluated[ticker]
        answer = lookup["answer"]
        original_answer = ordinary["answer"]
        unchanged = (answer["status"] == original_answer["status"] == "answered"
                     and answer["trace"] == original_answer["trace"]
                     and all(answer["fact"][field] == original_answer["fact"][field] for field in FIELDS)
                     and lookup["original_cell"] == ordinary["original_cell"]
                     and all(citation in answer["citations"] for citation in original_answer["citations"]))
        if not unchanged or answer["fact"]["normalized_amount"] != amount:
            raise ValueError(f"The {ticker} positive control changed or withheld its verified answer.")
        excerpts = [citation_text(original, digest, citation) for citation in answer["citations"]]
        output[ticker] = {"original_sha256": digest, "lookup": lookup, "candidate_matches_baseline": True,
                          "citation_excerpts": excerpts}
        if discover:
            output[ticker].update(discovered=records, **assessments.get(year, {"decisions": [], "gaps": []}))
    if output.keys() != expected.keys():
        raise ValueError("A supported control is missing.")
    return output


def inapplicable_control(
    inventory: FilingInventory, original: bytes, source: Record, selection: Record, questions: list[Record],
    records: list[Record], candidate: Record, pinned: Record, topic: str,
) -> Record:
    point = pinned["locator"]
    block, = (block for block in inventory.document.blocks if block.locator() == point)
    locator = block_span(block)
    record = {"topic": topic, "locator": locator, "excerpt": original_span(inventory.lines, point, locator["end_exclusive"])}
    evaluated, assessments = evaluate(inventory, original, source, selection, questions, [*records, record],
                                      planner_alias=HISTORICAL_PLANNER_ALIAS)
    decisions = {}
    for year, assessment in assessments.items():
        decision, = (item for item in assessment["decisions"] if item["locator"] == locator)
        if decision["status"] != "inapplicable":
            raise ValueError("The control passage was not established to be inapplicable.")
        decisions[year] = decision
    if evaluated != candidate or any(lookup["answer"]["status"] != "answered" for lookup in evaluated.values()):
        raise ValueError("The inapplicable disclosure changed a supported lookup.")
    return {"added_decision": decisions[max(decisions)], "decisions_by_year": decisions, "matches_candidate_answer": True}


def negative_controls(
    inventory: FilingInventory, original: bytes, source: Record, selection: Record, question: Record, records: list[Record],
    *, discover: Discover | None = None,
) -> Record:
    case, year = question["case_id"], question["fiscal_year"]
    missing, missing_checks = evaluate(inventory, original, source, selection, [question], records,
                                      planner_alias=HISTORICAL_PLANNER_ALIAS,
                                      available=[record for record in records if record["topic"] != "recognition"])
    ancillary, ancillary_checks = evaluate(inventory, original, source, selection, [question], records,
                                           planner_alias=HISTORICAL_PLANNER_ALIAS,
                                           available=[record for record in records if record["topic"] != "hedge"])
    # Put the conflict before the shortlist and preserve every original line and character coordinate after it.
    first = min((record["locator"]["start"]["line"], record["locator"]["start"]["character"] - 1)
                for record in records)
    paragraph = f"<p>Reported consolidated revenue for fiscal {year} was misstated.</p>"
    block = next(item for item in inventory.document.blocks
                 if item.end and item.end[0] == item.position[0] and item.end < first
                 and item.end[1] - item.position[1] >= len(paragraph) and item.text.startswith("UNITED STATES"))
    line_number, start = block.position
    stop = block_span(block)["end_exclusive"]["character"] - 1
    lines = inventory.lines.copy()
    line = lines[line_number - 1]
    lines[line_number - 1] = line[:start] + paragraph.ljust(stop - start) + line[stop:]
    changed = "\n".join(lines).encode("utf-8")
    digest = sha256(changed).hexdigest()
    synthetic_source = source | {"source_id": f"sha256:{digest}", "source_hash": digest, "provenance": {"kind": "synthetic"}}
    synthetic_inventory = filing_inventory(changed)
    if discover:
        chosen = Selection(**selection["selected"])
        synthetic_selection = extract_selection(synthetic_inventory, synthetic_source, chosen, include_statement_periods=True)
        conflict_records = discover(synthetic_inventory, chosen)
    else:
        synthetic_selection = run_rules(synthetic_inventory, synthetic_source, include_statement_periods=True)
        conflict_records = records
    conflicting, conflict_checks = evaluate(synthetic_inventory, changed, synthetic_source, synthetic_selection,
                                            [question], conflict_records, planner_alias=HISTORICAL_PLANNER_ALIAS)
    result = {}
    for name, lookup, report, original_sha, synthetic in (
        ("missing", missing[case], missing_checks[year], source["source_hash"], False),
        ("missing_ancillary", ancillary[case], ancillary_checks[year], source["source_hash"], False),
        ("conflicting", conflicting[case], conflict_checks[year], digest, True),
    ):
        requirements = {"applicable_notes", "original_filing"} if synthetic else {"applicable_notes"}
        if (lookup["fact"]["status"] != "provisional" or set(lookup["fact"]["unresolved_requirements"]) != requirements
                or lookup["answer"]["status"] != "evidence_unavailable" or lookup["answer"]["reason"] == "absent"
                or lookup["planner_requests"] or lookup["original_cell"]["citation"]["locator"]
                != missing[case]["original_cell"]["citation"]["locator"]):
            raise ValueError(f"The {name} evidence control did not abstain with the original statement still located.")
        result[name] = {"lookup": lookup, "source_sha256": original_sha, "synthetic": synthetic, **report}
    if not any(item["topic"] == "basis_qualification" for item in result["conflicting"]["decisions"]):
        raise ValueError("The synthetic conflict did not reach the revenue basis check.")
    return result


def run(*, autodesk: bool = False) -> Record:
    core, expanded = [json.loads(gzip.decompress(hashed_bytes(PHASE / path, digest)))
                      for path, digest in SHORTLISTS.items()]
    baseline = load_baseline()
    cases, filings, controls = {}, {}, {}
    for filing, original, questions in sources():
        ticker = filing["ticker"]
        if ticker not in expanded["filings"] or (autodesk and ticker != "ADSK"):
            continue
        source = metadata(filing)
        digest = source["source_hash"]
        inventory = filing_inventory(original)
        prior = baseline[ticker]
        core_filing, expanded_filing = core["filings"][ticker], expanded["filings"][ticker]
        if any(digest != record["original_sha256"] for record in (prior, core_filing, expanded_filing)):
            raise ValueError(f"The pinned inputs reference different {ticker} originals.")
        if inventory.original_sha256 != digest:
            raise ValueError(f"The {ticker} original differs from its pinned hash.")
        questions = [question for question in questions if question["case_id"] in prior["lookups"]]
        selection = run_rules(inventory, source, include_statement_periods=True)
        ordinary = standalone_lookups(original, source, selection, questions, planner_alias=HISTORICAL_PLANNER_ALIAS)
        if json_bytes(ordinary) != json_bytes(prior["lookups"]):
            raise ValueError(f"The ordinary {ticker} lookups differ from the frozen replay.")
        records = shortlist(core_filing, expanded_filing)
        candidate, assessments = evaluate(inventory, original, source, selection, questions, records,
                                          planner_alias=HISTORICAL_PLANNER_ALIAS)
        filings[ticker] = {"original_sha256": digest, "source_url": source["source_url"]}
        for question in questions:
            case = question["case_id"]
            discovery = expanded["cases"][case]
            targets = reviewed_targets(core_filing, discovery)
            covered = covered_groups(records, targets)
            if covered != discovery["expanded"] or set(targets) != set(discovery["applicable_groups"]):
                raise ValueError(f"The retained shortlist and reviewed targets disagree for {case}.")
            cases[case] = {
                "applicable_groups": discovery["applicable_groups"],
                "baseline": score(ordinary[case], prior["lookups"][case], targets, discovery["ordinary"],
                                  {"decisions": [], "gaps": ordinary[case]["fact"]["unresolved_requirements"]},
                                  original, digest),
                "candidate": score(candidate[case], prior["lookups"][case], targets, covered,
                                   assessments[question["fiscal_year"]], original, digest),
            }
        if not autodesk:
            for name, pinned in expanded["controls"].items():
                if pinned["ticker"] == ticker:
                    topic = "cash_flow" if name == "cash_flow_reclassification" else "acquisition"
                    controls[name] = inapplicable_control(inventory, original, source, selection, questions, records,
                                                          candidate, pinned, topic)
            if ticker == "ADSK":
                latest = max(questions, key=lambda question: question["fiscal_year"])
                controls.update(negative_controls(inventory, original, source, selection, latest, records))
    expected_cases = {case for case in expanded["cases"] if not autodesk or case.startswith("ADSK-")}
    if cases.keys() != expected_cases:
        raise ValueError("The requested opened lookup cases differ from the pinned shortlist.")
    if not autodesk:
        controls.update(supported_controls())
    return {"inputs": {"runner_sha256": RUNNER_SHA, "shortlists": SHORTLISTS, "baseline_traces": BASELINE,
                       "control_archive_sha256": CONTROLS_SHA, "alphabet_archive_sha256": ALPHABET_ARCHIVE_SHA},
            "filings": filings, "cases": cases, "controls": controls}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--autodesk", action="store_true", help="Run the initial Autodesk slice.")
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    write_new(args.output, gzip.compress(json_bytes(run(autodesk=args.autodesk)), mtime=0))


if __name__ == "__main__":
    main()
