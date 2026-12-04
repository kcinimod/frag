"""Score opened annual lookups against the #100 and #85 review records."""

import argparse
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from applicable_note_experiment import BASELINE, load_baseline
from expanded_extraction_holdout import json_bytes, write_new
from frag.citations import citation_text
from frag.lookup import lookup_citation
from fresh_lookup_holdout import score_lookup_absence
from live_revenue_lookup import OPENED_ABSENCE, deterministic_lookup_record, opened_periods
from opened_note_replay import SHORTLISTS, covered_groups, reviewed_targets, score
from revenue_extraction_fresh_replay import block_sockets, hashed_bytes
from reviewed_extraction_pilot import PHASE, RUNNER_SHA, SCORER, SCORER_SHA, Record, sources

ISSUE100 = PHASE / "original-note-replay.json.gz"
ISSUE100_SHA = "0b249a93fe1bd700fe51f5502aae1bd661cab160673082710d141112ddd5596c"


def decode(compressed: bytes) -> Record:
    return json.loads(gzip.decompress(compressed))


def evaluate(run: Record) -> Record:
    slice_name = run["inputs"]["opened"]
    if run["inputs"]["runner_sha256"] != RUNNER_SHA or slice_name not in {"autodesk", "all"}:
        raise ValueError("The score requires the pinned opened inputs.")
    periods = set(opened_periods(slice_name))
    with ZipFile(BytesIO(hashed_bytes(SCORER, SCORER_SHA))) as archive:
        absence_review = json.loads(archive.read("review.json"))
    core, expanded = [decode(hashed_bytes(PHASE / path, digest)) for path, digest in SHORTLISTS.items()]
    expected = load_baseline()
    historical = decode(hashed_bytes(ISSUE100, ISSUE100_SHA))

    cases, absences = {}, {}
    for filing, original, questions in sources():
        ticker = filing["ticker"]
        if not any(company == ticker for company, _ in periods):
            continue
        digest = sha256(original).hexdigest()
        if any(entry["original_sha256"] != digest for entry in (
            historical["filings"][ticker], core["filings"][ticker], expanded["filings"][ticker], expected[ticker],
        )):
            raise ValueError(f"The frozen reviews reference a different {ticker} original.")
        for question in questions:
            case_id, year = question["case_id"], question["fiscal_year"]
            if (ticker, year) not in periods:
                continue
            case = run["cases"][case_id]
            lookup = case["lookup"]
            if (case["ticker"], case["fiscal_year"], case["original_sha256"], lookup["question"]) != (
                ticker, year, digest, question["question"],
            ):
                raise ValueError(f"Run inputs differ for {case_id}.")
            if (ticker, year) == OPENED_ABSENCE:
                reference, = (item for item in absence_review["expected"] if item["case_id"] == case_id)
                review, = (item for item in absence_review["reviews"] if item["accession"] == filing["accession"])
                citations = lookup["answer"].get("citations", [])
                record = {"answer": lookup["answer"], "excerpts": {
                    cite["id"]: {"text": citation_text(original, digest, cite)} for cite in citations
                }}
                evidence = {"statement_periods": case["statement_periods"] or {}}
                absences[case_id] = score_lookup_absence(original, record, reference, evidence, review)
                continue

            review = expanded["cases"][case_id]
            targets = reviewed_targets(core["filings"][ticker], review)
            if targets.keys() != set(review["applicable_groups"]):
                raise ValueError(f"The frozen review is incomplete for {case_id}.")
            covered = covered_groups(case["discovered"], targets)
            fact = lookup["fact"]
            if fact and lookup["answer"]["status"] == "answered":
                # The run JSON sorts object keys. Restore the lookup's original
                # context order before rendering the same locator map.
                revenue = lookup_citation({"source_id": fact["source_id"], "facts": [fact]}, year, "revenue")
                citations = [revenue if cite == revenue else cite for cite in lookup["answer"]["citations"]]
                lookup = lookup | {"answer": lookup["answer"] | {"citations": citations}}
            result = score(lookup, expected[ticker]["lookups"][case_id], targets, covered,
                           case["assessment"], original, digest)
            if result["citation_excerpts"] != case["citation_excerpts"]:
                raise ValueError(f"The citations do not reopen to the retained excerpts for {case_id}.")
            search = case["search"]
            historical_row = historical["filings"][ticker]["search_row"]
            prior = historical["cases"][case_id]["candidate"]
            prior_result = prior | {"lookup": deterministic_lookup_record(prior["lookup"])}
            table = historical_row.split("R")[0]
            cases[case_id] = {
                "reviewed_groups": sorted(targets),
                "historical_row": historical_row,
                "reviewed_table_nominated": table in search["table_nominees"] if search else None,
                "reviewed_table_opened": table in search["tables_opened"] if search else None,
                "reviewed_row_selected": search["row"] == historical_row if search else
                case["selection"] == historical["filings"][ticker]["selection"],
                "matches_issue100": result == prior_result,
                "selection_stop": case["selection_stop"], **result,
            }
    if run["cases"].keys() != cases.keys() | absences.keys():
        raise ValueError("The run includes cases outside the opened qualification.")
    return {
        "cases": cases, "absent_periods": absences,
        "totals": {
            "lookups": len(cases),
            "reviewed_rows": sum(c["reviewed_row_selected"] for c in cases.values()),
            "exact_observations": sum(c["exact_observation"] for c in cases.values()),
            "reviewed_group_years": sum(len(c["reviewed_groups"]) for c in cases.values()),
            "discovered_group_years": sum(len(c["covered_groups"]) for c in cases.values()),
            "supported_group_years": sum(len(c["supported_groups"]) for c in cases.values()),
            "verified_answers": sum(c["numeric_answer"] and not c["incorrect_or_unsupported_numeric"]
                                    for c in cases.values()),
            "incorrect_or_unsupported_numeric": (
                sum(c["incorrect_or_unsupported_numeric"] for c in cases.values())
                + sum(run["cases"][case_id]["lookup"]["answer"]["status"] == "answered" for case_id in absences)
            ),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    retained = args.run.read_bytes()
    score = evaluate(decode(retained))
    inputs = {"run_sha256": sha256(retained).hexdigest(), "issue100_sha256": ISSUE100_SHA,
              "scorer_sha256": SCORER_SHA, "disclosure_reviews": SHORTLISTS, "expected_lookups": BASELINE}
    write_new(args.output, gzip.compress(json_bytes({"inputs": inputs, **score}), mtime=0))
    print(json.dumps(score["totals"] | {"absent_periods": score["absent_periods"]}, sort_keys=True))


if __name__ == "__main__":
    main()
