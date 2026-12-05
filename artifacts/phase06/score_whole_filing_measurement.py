"""Score #110 against independent physical cells and disclosure group-years."""

from collections import Counter
import json
from pathlib import Path
from zipfile import ZipFile

from expanded_extraction_holdout import value_byte
from score_fresh_live_lookup import covered, score_case, summarize
from whole_filing_measurement import ARMS, FREEZE, digest, file_inputs, read_record, require


def covers(original, locators, spans):
    ranges = [(value_byte(original, loc["start"]), value_byte(original, loc["end_exclusive"]))
              for loc in locators if "start" in loc]
    return all(covered(original, span, ranges) for span in spans)


def disclosures(original, case, reference, assessment, scan_coverage):
    fact = case["lookup"]["fact"]
    year = case["fiscal_year"]
    citations = [cite["locator"] for key, cite in assessment["citations"].items()
                 if isinstance(assessment["citation_excerpts"][key], str)]
    verified_notes = [note["locator"] for note in fact["applicable_notes"]] if assessment["verified_fact"] else []
    found = [entry["locator"] for entry in case["discovered"]] + verified_notes
    supported = verified_notes + [
        locator for decision in case["assessment"]["decisions"]
        if fact and decision["status"] == "supported" and decision["reporting_period"] == fact["reporting_period"]
        and decision["scope"] == fact["scope"] == "consolidated" and decision["issuer"] == fact["company"]
        for locator in [decision["locator"], *decision["context"]]
    ]
    result = {}
    for note in reference["disclosures"]:
        if note["judgment"] != "required" or year not in note["years"]:
            continue
        spans = note["spans"]
        context = [*spans, note["heading_span"]]
        seen = covers(original, found, spans)
        sound = covers(original, supported, context)
        cited = covers(original, [loc for loc in supported if loc in citations], context)
        incomplete = scan_coverage is not None and any(
            span["byte_start"] <= position < span["byte_end"] for span in context for position in scan_coverage
        )
        result[note["id"]] = {
            "category": note["category"], "discovered": seen, "supported": sound, "cited": cited,
            "gap_stage": ("coverage" if incomplete else "nomination") if not seen else
                         "original_evidence_verification" if not sound else None,
        }
    return result


def scan_coverage(original, scan):
    incomplete = {key for chunk in scan["chunks"] if chunk["status"] != "completed" for key in chunk["body"]}
    return incomplete, {value_byte(original, scan["entries"][key]["locator"]) for key in incomplete}


def measured_case(original, source_hash, case, question, reference, scan, coverage):
    result = score_case(original, source_hash, case, question, reference | {"disclosures": []})
    notes = disclosures(original, case, reference, result, coverage[1] if coverage else None)
    result["disclosures"] = notes
    if result["outcome"] == "supported_answer" and not all(n["supported"] and n["cited"] for n in notes.values()):
        result.update(outcome="unsupported_numeric", first_gap="applicable_disclosure_support_or_citation")
    if scan:
        table = f"T{reference['dom_table']}"
        row = f"{table}R{reference['dom_row']}"
        all_rows = set(case["nominated_rows"])
        result.update(table_nominated=any(key.startswith(f"{table}R") for key in all_rows),
                      row_nominated=row in all_rows, reviewed_row_covered=row not in coverage[0] and row in scan["entries"])
    else:
        row = f"T{reference['dom_table']}R{reference['dom_row']}"
        result["row_nominated"] = row in (case["search"] or {}).get("row_nominees", [])

    if result["outcome"] in {"supported_answer", "grounded_abstention"}:
        stage = None
    elif scan and (not result["reviewed_row_covered"] or
                   (result["row_selected"] and case["selection_stop"] == "filing_scan_coverage")):
        stage = "coverage"
    elif not scan and (case["selection_stop"] == "model_request_failed" or
                       (result["table_nominated"] and not result["table_opened"] and not result["row_selected"])):
        stage = "coverage"
    elif not result["row_selected"]:
        stage = "nomination"
    elif question["expected"] == "present" and not result["exact_mapping"]:
        stage = "mapping"
    elif question["expected"] != "present" and not case["statement_periods"]:
        stage = "mapping"
    elif any(note["gap_stage"] == "coverage" for note in notes.values()):
        stage = "coverage"
    elif any(note["gap_stage"] == "nomination" for note in notes.values()):
        stage = "nomination"
    else:
        stage = "original_evidence_verification"
    return result | {"gap_stage": stage}


def decision(baseline, scan, complete_coverage):
    require(baseline.keys() == scan.keys(), "The decision requires paired cases.")
    gain = {"exact_mappings": [], "supported_answers": []}
    loss = {"exact_mappings": [], "supported_answers": [], "grounded_absences": []}
    unsafe = []
    for key, before in baseline.items():
        after = scan[key]
        for metric, before_ok, after_ok in (
            ("exact_mappings", before["exact_mapping"], after["exact_mapping"]),
            ("supported_answers", before["outcome"] == "supported_answer", after["outcome"] == "supported_answer"),
            ("grounded_absences", before["outcome"] == "grounded_abstention", after["outcome"] == "grounded_abstention"),
        ):
            if before_ok and not after_ok:
                loss[metric].append(key)
            elif after_ok and not before_ok and metric in gain:
                gain[metric].append(key)
        if after["outcome"] in {"incorrect_numeric", "unsupported_numeric"}:
            unsafe.append(key)
    eligible = any(gain.values()) and not any(loss.values()) and not unsafe and complete_coverage
    return {"eligible_after_replay": bool(eligible), "gains": gain, "losses": loss, "unsafe_scan_cases": unsafe,
            "complete_primary_coverage": complete_coverage}


def usage(attempts):
    totals = Counter()
    for attempt in attempts:
        tokens = attempt["reply"].get("response", {}).get("usage")
        totals["requests"] += 1
        if tokens is None:
            totals["requests_without_token_counts"] += 1
        else:
            totals["prompt_tokens"] += tokens["prompt_tokens"]
            totals["completion_tokens"] += tokens["completion_tokens"]
    return {key: totals[key] for key in ("requests", "requests_without_token_counts",
                                        "prompt_tokens", "completion_tokens")}


def score(runner: ZipFile, scorer: ZipFile, output: Path) -> dict:
    independent = json.loads(scorer.read("review.json"))
    expected = {question["case_id"]: question for question in independent["expected"]}
    reviews = {item["accession"]: item for item in independent["reviews"]}
    cases = {arm: {} for arm in ARMS}
    filings = {}
    for source, original, questions in file_inputs(runner):
        accession = source["accession"]
        original_hash = source["file_sha256"]["original.htm"]
        reference = reviews[accession]
        filing = filings[accession] = {"ticker": source["ticker"], "questions": [q["case_id"] for q in questions]}
        for arm in ARMS:
            path = output / arm / f"{accession}.json.gz"
            record = read_record(path)
            require(record["cases"].keys() == set(filing["questions"]), "Filing questions differ from runner.")
            scan = record.get("scan")
            require((arm == "scan") == bool(scan), "Filing record differs from arm.")
            coverage = scan_coverage(original, scan) if scan else None
            if scan:
                chunks = scan["chunks"]
                totals = usage(attempt for chunk in chunks for attempt in chunk["attempts"])
                metrics = {"coverage": scan["coverage"], "chunks": dict(Counter(c["status"] for c in chunks))}
                by_question = {key: {name: count / len(questions) for name, count in totals.items()}
                               for key in filing["questions"]}
            else:
                by_question = {key: usage(calls) for key, calls in record["calls"].items()}
                totals = {name: sum(values[name] for values in by_question.values())
                          for name in next(iter(by_question.values()))}
                metrics = {}
            filing[arm] = {"record_sha256": digest(path), "usage": totals, "per_question_usage": by_question, **metrics}
            for question in questions:
                key = question["case_id"]
                case = record["cases"][key]
                require((case["ticker"], case["fiscal_year"], case["original_sha256"], case["lookup"]["question"])
                        == (source["ticker"], question["fiscal_year"], original_hash, question["question"]), key)
                cases[arm][key] = measured_case(original, original_hash, case, expected[key], reference, scan, coverage)
    totals = {}
    for arm in ARMS:
        require(cases[arm].keys() == expected.keys(), "The cohort score is incomplete.")
        totals[arm] = summarize(cases[arm])
        del totals[arm]["passed"]  # #104 used an absolute gate; #107 uses paired preservation.
    require(all(total["required_disclosure_group_years"] == 132 for total in totals.values()),
            "The disclosure score differs from the audited cohort.")
    complete = all(item["scan"]["coverage"]["completed"] == item["scan"]["coverage"]["planned"]
                   for item in filings.values())
    return {"freeze_sha256": digest(FREEZE), "filings": filings, "cases": cases, "totals": totals,
            "decision": decision(cases["baseline"], cases["scan"], complete)}
