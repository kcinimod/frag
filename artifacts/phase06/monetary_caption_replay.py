"""Replay #106 against #104 originals, saved replies, and independent references."""

import argparse
import gzip
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from expanded_extraction_holdout import json_bytes, write_new
from fresh_live_lookup_evaluation import PUBLIC, RECEIPT, RUNNER, SCORER, check_hash, read_json, read_record, require
from live_revenue_lookup import run
from revenue_extraction_fresh_replay import block_sockets
from score_fresh_live_lookup import evaluate

TARGETS = {"LYFT": {2022, 2023, 2024}, "UBER": {2022, 2023, 2024}, "WDAY": {2023, 2024, 2025}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--custody", type=Path, default=PUBLIC / "custody")
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    measurement = PUBLIC / "measurement"
    before = read_record(measurement / "score.json.gz")
    archives = read_json(RECEIPT)["archives"]
    require(archives == before["inputs"]["archives"], "Historical archive seals disagree.")
    for name, digest in archives.items():
        check_hash(args.custody / name, digest)
    for arm, digest in before["inputs"]["runs"].items():
        check_hash(measurement / arm / "run.json.gz", digest)
    saved = read_record(measurement / "candidate/run.json.gz")
    used = set()

    def recorded(case_id: str, stage: str, request: dict) -> str:
        call = saved["cases"][case_id]["search"]["calls"][stage]
        require(call["request"] == request, f"The recorded request differs for {case_id}/{stage}.")
        used.add((case_id, stage))
        return call["reply"]

    args.output.mkdir(parents=True, exist_ok=False)
    originals = (args.custody / RUNNER).read_bytes()
    report = {}
    for arm, model in (("rules", None), ("candidate", recorded)):
        cases = run(originals, model)
        with ZipFile(args.custody / RUNNER) as runner, ZipFile(args.custody / SCORER) as scorer:
            after = evaluate(runner, scorer, {"cases": cases})
        historical = before["arms"][arm]
        recovered = set()
        for case_id, result in after["cases"].items():
            previous = historical["cases"][case_id]
            fact = cases[case_id]["lookup"]["fact"]
            ticker, year = result["ticker"], result["fiscal_year"]
            if year in TARGETS.get(ticker, set()):
                require(not previous["exact_mapping"] and result["exact_mapping"],
                        f"{arm}/{case_id} did not recover the independently reviewed mapping.")
                require(fact["status"] == "provisional" and result["outcome"] == "evidence_gap",
                        f"{arm}/{case_id} promoted a provisional observation.")
                citation = cases[case_id]["lookup"]["original_cell"]
                require(isinstance(citation["excerpt"], str)
                        and all(citation["citation"]["context_locators"].get(key) for key in (
                            "year_header", "unit_header", "currency_symbol", "currency_measure", "inline_fact",
                        )), f"{arm}/{case_id} did not reopen the original monetary evidence.")
                recovered.add((ticker, year))
            if previous["exact_mapping"]:
                require(result["exact_mapping"], f"{arm}/{case_id} regressed an exact mapping.")
            if previous["expected"] == "absent":
                require(result["outcome"] == previous["outcome"], f"{arm}/{case_id} changed an absence outcome.")
            require(result["outcome"] not in {"incorrect_numeric", "unsupported_numeric"},
                    f"{arm}/{case_id} emitted an incorrect or unsupported answer.")
        require(recovered == {(ticker, year) for ticker, years in TARGETS.items() for year in years},
                f"{arm} did not cover all nine requested observations.")
        report[arm] = {
            "before_totals": historical["totals"], "after_totals": after["totals"],
            "cases": {
                case_id: {
                    "before": historical["cases"][case_id], "after": result,
                    "fact": cases[case_id]["lookup"]["fact"], "original_cell": cases[case_id]["lookup"]["original_cell"],
                } for case_id, result in after["cases"].items()
            },
        }
        print(json.dumps({arm: after["totals"]}, sort_keys=True))
    require(used == {(case_id, stage) for case_id, case in saved["cases"].items()
                     for stage in case["search"]["calls"]}, "Replay did not consume every saved search reply.")
    write_new(args.output / "results.json.gz", gzip.compress(json_bytes(report), mtime=0))


if __name__ == "__main__":
    main()
