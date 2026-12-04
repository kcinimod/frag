"""Score the opened whole-filing scans against the existing independent reviews."""

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from applicable_note_experiment import load_baseline
from expanded_extraction_holdout import json_bytes, write_new
from frag.revenue_selection import filing_inventory
from fresh_live_lookup_evaluation import PUBLIC, RECEIPT, SCORER, check_hash, read_json, read_record
from monetary_caption_replay import check_citations
from opened_note_replay import SHORTLISTS, covered_groups, reviewed_targets, score
from reviewed_extraction_pilot import PHASE, Record
from revenue_extraction_fresh_replay import block_sockets, hashed_bytes
from score_fresh_live_lookup import score_case
from whole_filing_lookup import ABSENCE, VERIFIED, inputs
from whole_filing_verification import lookup_filing


CAPTION_REFERENCE_SHA = "2c4b62634031c3e83b77911ca4a217758c23d664500e4449ae43784693993f6d"


def evaluate(directory: Path, custody: Path) -> Record:
    scorer = custody / SCORER
    check_hash(scorer, read_json(RECEIPT)["archives"][SCORER])
    with ZipFile(scorer) as archive:
        manifest = json.loads(archive.read("review.json"))
    reviews = {review["accession"]: review for review in manifest["reviews"]}
    expected_questions = {question["case_id"]: question for question in manifest["expected"]}
    previous_data = hashed_bytes(PHASE / "monetary-caption-mapping/results.json.gz", CAPTION_REFERENCE_SHA)
    previous = json.loads(gzip.decompress(previous_data))["candidate"]["cases"]
    core, expanded = [json.loads(gzip.decompress(hashed_bytes(PHASE / path, digest)))
                      for path, digest in SHORTLISTS.items()]
    opened = load_baseline()
    cases, filings = {}, {}
    unsafe_count = 0
    for source, original, questions in inputs(custody):
        ticker = source["ticker"]
        path = directory / f"{ticker}.json.gz"
        scan = read_record(path)
        inventory = filing_inventory(original)
        results = lookup_filing(inventory, original, source, questions, scan)
        filings[ticker] = {
            "original_sha256": inventory.original_sha256, "scan_sha256": sha256(path.read_bytes()).hexdigest(),
            "coverage": scan["coverage"], "chunks": dict(Counter(chunk["status"] for chunk in scan["chunks"])),
            "requests": sum(len(chunk["attempts"]) for chunk in scan["chunks"]),
            "no_links": sum(chunk["status"] == "completed" and not any(chunk["links"].values())
                            for chunk in scan["chunks"]),
            "usage": {key: sum(
                attempt["reply"].get("response", {}).get("usage", {}).get(key, 0)
                for chunk in scan["chunks"] for attempt in chunk["attempts"]
            ) for key in ("prompt_tokens", "completion_tokens")},
            "questions": [question["case_id"] for question in questions],
        }
        for question in questions:
            case_id, year = question["case_id"], question["fiscal_year"]
            case = results[case_id]
            if (ticker, year) == VERIFIED:
                review = expanded["cases"][case_id]
                targets = reviewed_targets(core["filings"][ticker], review)
                baseline = opened[ticker]
                if baseline["original_sha256"] != inventory.original_sha256:
                    raise ValueError(f"The original differs from the independent reference for {ticker}.")
                qualification = score(
                    case["lookup"], baseline["lookups"][case_id], targets,
                    covered_groups(case["discovered"], targets), case["assessment"], original,
                    inventory.original_sha256,
                )
                exact = qualification["exact_observation"]
                unsafe = qualification["incorrect_or_unsupported_numeric"]
                outcome = ("unsupported_numeric" if unsafe else "supported_answer"
                           if qualification["numeric_answer"] else "evidence_gap")
                first_gap = (None if outcome == "supported_answer" else
                             "statement_selection" if not case["selection"] else
                             "annual_value_and_period_mapping" if not exact else
                             next(iter((case["lookup"]["fact"] or {}).get("unresolved_requirements", [])),
                                  "answer_and_original_citations"))
                result = qualification | {"outcome": outcome, "exact_mapping": exact, "first_gap": first_gap}
                reference = {"prior_outcome": "supported_answer", "prior_exact_mapping": True}
            else:
                review = reviews[source["accession"]]
                result = score_case(original, inventory.original_sha256, case, expected_questions[case_id], review)
                if (ticker, year) != ABSENCE and result["exact_mapping"]:
                    try:
                        check_citations(original, case, review)
                    except ValueError as error:
                        result["citation_audit_gap"] = str(error)
                        result["first_gap"] = "original_citation_reopening"
                        if result["outcome"] == "supported_answer":
                            result["outcome"] = "unsupported_numeric"
                    else:
                        result["citation_audit_gap"] = None
                unsafe = result["outcome"] in {"incorrect_numeric", "unsupported_numeric"}
                prior = previous[case_id]["after"]
                reference = {"prior_outcome": prior["outcome"], "prior_exact_mapping": prior["exact_mapping"]}
            if (result["first_gap"] and case["selection_stop"] == "filing_scan_coverage"
                    and (result["exact_mapping"] or (ticker, year) == ABSENCE)):
                result["first_gap"] = "filing_scan_coverage"
            unsafe_count += unsafe
            cases[case_id] = {"case": case, "score": result, "reference": reference}
    totals = {"scans": len(filings), "questions": len(cases), "unsafe_numeric": unsafe_count,
              "exact_mappings": sum(case["score"]["exact_mapping"] for case in cases.values()),
              "outcomes": dict(Counter(case["score"]["outcome"] for case in cases.values()))}
    return {"caption_reference_sha256": CAPTION_REFERENCE_SHA, "filings": filings, "cases": cases, "totals": totals}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scans", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--custody", type=Path, default=PUBLIC / "custody")
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    score_record = evaluate(args.scans, args.custody)
    write_new(args.output, gzip.compress(json_bytes(score_record), mtime=0))
    print(json.dumps(score_record["totals"], sort_keys=True))


if __name__ == "__main__":
    main()
