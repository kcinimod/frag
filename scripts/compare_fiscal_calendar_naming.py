"""Compare original fiscal calendar evidence with the retained #128 lookup."""

import argparse
import json
from collections import Counter
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys
from zipfile import ZipFile

from compare_fiscal_year_naming import one_case, reopen_names
from compare_fiscal_period_cohort import interval_links
from compare_statement_selection import BASELINE_SHA, FREEZE_REVISION, read_capture
from lookup_model_periods import replay_case, run
from live_revenue_lookup import reopen_citation

from annual_lookup_measurement import PUBLIC, frozen_config, require
from revenue_extraction_fresh_replay import block_sockets
from score_annual_lookup_measurement import score_case
from whole_filing_measurement import file_inputs, save

from frag.local_model import ModelUnavailable


EVIDENCE = PUBLIC / "fiscal-calendar-naming"
FOCUSED = {"CDW", "BDX", "WING"}
CONTROLS = {"AVT", "DECK", "SFM"}
LOOKUP_SETTINGS = dict(
    model_statements=True, model_money=True, model_notes=True, include_selection_evidence=True,
    interval_header_chains=True, recover_fiscal_year_names=True,
)


def compare_case(source, original, question, reference, expected, history):
    case_id = question["case_id"]
    digest = source["file_sha256"]["original.htm"]
    inputs = one_case(source, original, question)
    historical_stages = {
        stage for name in ("search", "period_interpretation", "notes_interpretation")
        for stage in (history[name] or {}).get("calls", {})
    }
    unavailable = []

    def ask(_, stage, request):
        if stage in historical_stages:
            return replay_case(history, stage, request)
        require(stage.startswith(("money-", "notes-")), f"Unexpected {case_id}/{stage}.")
        unavailable.append(stage)
        raise ModelUnavailable("No retained reply for newly reached downstream verification.")

    before = run(inputs, ask, **LOOKUP_SETTINGS)[case_id]
    require(before == history and not unavailable, f"{case_id} differs from the #128 baseline.")
    after = run(inputs, ask, match_fiscal_calendar_evidence=True, **LOOKUP_SETTINGS)[case_id]
    require(before["search"] == after["search"], f"{case_id} selected statement changed.")
    old_periods, new_periods = (case["period_interpretation"] for case in (before, after))
    for old, new in zip(old_periods["dated_observations"], new_periods["dated_observations"], strict=True):
        require(all(old[field] == new[field] for field in ("start", "end", "value", "annual_sources")),
                f"{case_id} changed an original cell or interval.")
    require(all(new_periods["calls"][stage] == record for stage, record in old_periods["calls"].items()),
            f"{case_id} changed a retained period request or reply.")
    require(all(item in new_periods["rejected_naming_nominations"]
                for item in old_periods["rejected_naming_nominations"]),
            f"{case_id} lost a rejected nomination.")

    year = question["fiscal_year"]
    links = interval_links(original, after, reference)
    require(len(links) == 3 and all(link["exact_interval"] for link in links),
            f"{case_id} does not have three exact original annual intervals.")
    requested, = (item for item in links if item["expected_fiscal_year"] == year)
    reopened = reopen_names(original, digest, after)
    outcome = score_case(original, digest, after, expected, reference, [])
    require(all(link["assigned_fiscal_year"] in (None, link["expected_fiscal_year"]) for link in links)
            and all(link["correct_fiscal_year"] is not False for link in outcome["links"]),
            f"{case_id} linked an incorrect fiscal year.")
    require(outcome["outcome"] not in {"incorrect_numeric", "unsupported_numeric"},
            f"{case_id} returned an incorrect or unsupported answer.")

    rejected_policy = None
    if source["ticker"] in CONTROLS:
        require(after == before and requested["assigned_fiscal_year"] == year,
                f"{case_id} changed a previously exact fiscal-year link.")
        result = "preserved"
    elif requested["assigned_fiscal_year"] is not None:
        require(str(year) in reopened, f"{case_id} did not reopen its original naming evidence.")
        result = "recovered"
    else:
        require(requested["gap"] and after["lookup"]["answer"]["status"] == "evidence_unavailable",
                f"{case_id} withheld the requested name without an evidence gap.")
        policy, = (item for item in new_periods["rejected_naming_nominations"]
                   if item["stage"] == "period-date-only-policy")
        passage = reopen_citation(original, digest, {"title": "Original closing policy", "locator": policy["source"]})
        require(isinstance(passage, str) and policy["reason"] == requested["gap"],
                f"{case_id} did not retain the rejected policy and its specific limitation.")
        rejected_policy = policy | {"reopened_passage": passage}
        result = "withheld"
    return {"case": after, "missing_historical_replies": unavailable}, {
        "result": result, "requested_interval": requested, "reopened_naming_passages": reopened,
        "outcome": outcome["outcome"], "rejected_policy": rejected_policy,
    }


def compare(output):
    _, hashes = frozen_config(FREEZE_REVISION)
    baseline = PUBLIC / "fiscal-period-regression/captures.zip"
    require(sha256(baseline.read_bytes()).hexdigest() == BASELINE_SHA, "The #128 capture changed.")
    cases = {}
    with ZipFile(PUBLIC / "custody.zip") as custody, ZipFile(baseline) as capture:
        inputs, review = (custody.read(name) for name in ("runner/inputs.zip", "scorer/expected.zip"))
        for name, payload in (("runner/inputs.zip", inputs), ("scorer/expected.zip", review)):
            require(sha256(payload).hexdigest() == hashes[name], f"Frozen archive changed: {name}.")
        with ZipFile(BytesIO(review)) as scorer:
            reviewed = json.loads(scorer.read("review.json"))
        references = {item["accession"]: item for item in reviewed["reviews"]}
        expected = {item["case_id"]: item for item in reviewed["expected"]}
        with ZipFile(BytesIO(inputs)) as runner:
            for source, original, questions in file_inputs(runner):
                if source["ticker"] not in FOCUSED | CONTROLS:
                    continue
                reference = references[source["accession"]]
                for question in questions:
                    key = question["case_id"]
                    if expected[key]["expected"] != "present":
                        continue
                    history = read_capture(capture, f"candidate/{key}.json.gz")["case"]
                    record, cases[key] = compare_case(source, original, question, reference, expected[key], history)
                    save(output / f"{key}.json.gz", record)
    totals = dict(Counter(item["result"] for item in cases.values()))
    require(len(cases) == 18 and totals.get("preserved") == 9, "The comparison is missing required cases.")
    save(output / "score.json.gz", {"totals": totals, "cases": cases})
    print(json.dumps(totals, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--replay", type=Path, nargs="?", const=EVIDENCE / "captures.zip")
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    args.output.mkdir(parents=True, exist_ok=False)
    compare(args.output)
    if args.replay:
        with ZipFile(args.replay) as retained:
            files = {path.name: path for path in args.output.glob("*.json.gz")}
            require(files.keys() == set(retained.namelist()), "Replay record list differs.")
            for name, path in files.items():
                require(path.read_bytes() == retained.read(name), f"Replay differs for {name}.")
        print("All 18 case records and the score match byte for byte with sockets blocked.")


if __name__ == "__main__":
    main()
