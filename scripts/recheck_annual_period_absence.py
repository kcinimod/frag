"""Recheck the #139 absence questions and controls from retained model replies."""

import argparse
import gzip
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from compare_fiscal_year_naming import one_case, reopen_names
from compare_scoped_intervals import BASELINE, BASELINE_SHA, CUSTODY_SHA, STAGE
from lookup_model_periods import replay_case, run

from annual_lookup_measurement import PUBLIC, require
from compare_fiscal_period_cohort import interval_links
from live_revenue_lookup import reopen_citation
from revenue_extraction_fresh_replay import block_sockets
from score_annual_lookup_measurement import score_case
from whole_filing_measurement import check_hash, file_inputs, read_record, save

from frag.local_model import ModelUnavailable
from frag.store import SourceError


EVIDENCE = PUBLIC / "period-absence-recheck"
INTERVALS = PUBLIC / "annual-interval-recovery/live"
TARGETS = {"ABBV-2021", "CDW-2021"}
CONTROLS = {"AVT-2022", "SFM-2021"}
SCOPED = {"ABBV-2021": "ABBV-2024", "AVT-2022": "AVT-2025", "SFM-2021": "SFM-2024"}


def lookup(source, original, question, history, scoped, *, fail_interval=False):
    key = question["case_id"]
    reused = []

    def retained(case, stage, request):
        reply = replay_case(case, stage, request)
        reused.append({"reused": True})
        return reply

    def ask(_, stage, request):
        if stage == STAGE:
            if fail_interval:
                raise ModelUnavailable("Synthetic control: original annual header chains are unavailable.")
            return retained(scoped, stage, request)
        if stage.startswith("notes-") and history["notes_interpretation"] is None:
            raise ModelUnavailable("No retained disclosure reply for this absence lookup.")
        try:
            return retained(history, stage, request)
        except SourceError:
            if not stage.startswith(("money-", "notes-")):
                raise
            raise ModelUnavailable("No matching retained downstream reply for this absence lookup.") from None

    candidate = run(
        one_case(source, original, question), ask, model_statements=True, model_money=True,
        model_notes=True, include_selection_evidence=True, interval_header_chains=True,
        recover_fiscal_year_names=True, validate_primary_statement=True, match_fiscal_calendar_evidence=True,
        ground_period_absence=True, scoped_interval_headers=scoped is not None, match_tagged_fiscal_year_names=True,
        planner_alias="frag-qwen25-15b-q4km",
    )[key]
    return candidate, reused


def checked_score(original, digest, candidate, expected, reference, reused):
    score = score_case(original, digest, candidate, expected, reference, reused)
    key = expected["case_id"]
    require(score["citations"] == score["reopened_citations"], f"{key} has a citation that did not reopen.")
    require(score["outcome"] in {"evidence_gap", "grounded_abstention"}, f"{key} returned an unsupported result.")
    require(all(link["correct_fiscal_year"] is not False for link in score["links"]),
            f"{key} assigned an incorrect name.")
    if score["outcome"] == "grounded_abstention":
        cited_names = {
            item["title"] for item in candidate["lookup"]["answer"]["citations"]
            if item["id"].startswith("fiscal-year-name-")
        }
        require(cited_names == {f"Issuer naming evidence for FY{year}" for year in expected["statement_period_inventory"]},
                f"{key} did not cite issuer naming evidence for every reviewed period.")
    return score


def incomplete_inventory(output, source, original, question, history, scoped, expected, reference):
    candidate, reused = lookup(source, original, question, history, scoped, fail_interval=True)
    score = checked_score(original, candidate["original_sha256"], candidate, expected, reference, reused)
    answer = candidate["lookup"]["answer"]
    require(score["outcome"] == "evidence_gap" and candidate["statement_periods"] is None,
            "The synthetic incomplete inventory did not withhold the abstention.")
    require(len(score["links"]) == score["reopened_citations"] == 3
            and all(link["exact_cell"] for link in score["links"])
            and "original annual header chains are unavailable" in answer["message"],
            "The synthetic incomplete inventory lost its original cells or specific gap.")
    save(output / "synthetic-unavailable-headers.json.gz", {"case": candidate, "score": score, "synthetic": True})


def compare(output):
    custody = PUBLIC / "custody.zip"
    check_hash(custody, CUSTODY_SHA)
    check_hash(BASELINE, BASELINE_SHA)
    scores = {}
    with (
        ZipFile(custody) as frozen,
        ZipFile(BytesIO(frozen.read("runner/inputs.zip"))) as inputs,
        ZipFile(BytesIO(frozen.read("scorer/expected.zip"))) as scorer,
        ZipFile(BASELINE) as baseline,
    ):
        review = json.loads(scorer.read("review.json"))
        references = {item["accession"]: item for item in review["reviews"]}
        expected = {item["case_id"]: item for item in review["expected"]}
        for source, original, questions in file_inputs(inputs):
            for question in questions:
                key = question["case_id"]
                if key not in TARGETS | CONTROLS:
                    continue
                historical = json.loads(gzip.decompress(baseline.read(f"candidate/{key}.json.gz")))["case"]
                scoped = read_record(INTERVALS / f"{SCOPED[key]}.json.gz")["case"] if key in SCOPED else None
                candidate, reused = lookup(source, original, question, historical, scoped)
                digest = source["file_sha256"]["original.htm"]
                reference = references[source["accession"]]
                before = score_case(original, digest, historical, expected[key], reference, [])
                after = checked_score(original, digest, candidate, expected[key], reference, reused)
                if key in CONTROLS:
                    require(after["outcome"] == "grounded_abstention", f"{key} lost its grounded abstention.")
                links = interval_links(original, candidate, reference)
                require(len(links) == 3 and all(link["exact_interval"] for link in links),
                        f"{key} lacks the three exact original intervals.")
                if after["outcome"] == "evidence_gap":
                    require(candidate["statement_periods"] is None and all(link["gap"] for link in links)
                            and after["reopened_citations"] >= len(links), f"{key} lost dated cells or specific gaps.")
                scores[key] = {"baseline": before, "candidate": after, "intervals": links,
                               "issuer_naming_passages": reopen_names(original, digest, candidate)}
                policies = []
                for item in candidate["period_interpretation"]["rejected_naming_nominations"]:
                    if item["stage"] == "period-date-only-policy":
                        passage = reopen_citation(original, digest, {"title": "Original closing policy",
                                                                    "locator": item["source"]})
                        require(isinstance(passage, str), f"{key} closing policy did not reopen.")
                        policies.append(item | {"passage": passage})
                scores[key]["rejected_closing_policies"] = policies
                save(output / f"{key}.json.gz", candidate)
                if key == "SFM-2021":
                    incomplete_inventory(output, source, original, question, historical, scoped, expected[key], reference)
    require(scores.keys() == TARGETS | CONTROLS, "The recheck is missing a question.")
    save(output / "score.json.gz", scores)
    print(json.dumps({key: entry["candidate"]["outcome"] for key, entry in scores.items()}, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--verify", action="store_true", help="Compare output byte for byte with the retained records.")
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    args.output.mkdir(parents=True, exist_ok=False)
    compare(args.output)
    if args.verify:
        generated = {path.name: path for path in args.output.glob("*.json.gz")}
        retained = {path.name: path for path in EVIDENCE.glob("*.json.gz")}
        require(generated.keys() == retained.keys(), "Replay record list differs.")
        for name, path in generated.items():
            require(path.read_bytes() == retained[name].read_bytes(), f"Replay differs for {name}.")
        print("The records and frozen score match byte for byte with sockets blocked.")


if __name__ == "__main__":
    main()
