"""Capture and replay the #128 normal lookup comparison on the opened cohort."""

import argparse
from collections import Counter
from contextlib import nullcontext
from io import BytesIO
import json
import os
from pathlib import Path
from statistics import median, quantiles
import subprocess
import sys
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
PHASE = ROOT / "artifacts/phase06"
REVISIONS = {
    "baseline": "e9f32241031657edf2da849a1d9deb7032b92b09",
    "candidate": "91678817ae48290f1b5c7e3904388eb0ad956c0f",
}
FREEZE_REVISION = "5a62023f7f2dc1ed0848df231f3cd11a37b64763"


def candidate_lookup(source, original, question, ask):
    from expanded_extraction_holdout import json_bytes
    from lookup_model_periods import run

    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr("manifest.json", json_bytes({"sources": [source], "questions": [question]}))
        archive.writestr(source["path"], original)
    return run(
        buffer.getvalue(), ask, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
    )[question["case_id"]]


def worker(arm, inputs, output, retained):
    # Resolve every lookup import from the worker's exported revision.
    sys.path.remove(str(Path(__file__).resolve().parent))
    import annual_lookup_measurement as measurement
    import lookup_model_periods
    from frag import annual_periods

    for module in (measurement, lookup_model_periods, annual_periods):
        measurement.require(Path(module.__file__).resolve().is_relative_to(Path.cwd()),
                            f"{module.__name__} was imported outside the pinned revision.")

    # Both arms use the freeze's candidate lookup entry point.
    if arm == "candidate":
        measurement.single_lookup = candidate_lookup
    measurement.capture("candidate", inputs, output, retained, retained is None)


def capture(output, retained):
    sys.path.insert(0, str(PHASE))
    from annual_lookup_measurement import ALIAS, PUBLIC, frozen_config, require
    from live_revenue_lookup import SETTINGS_PATH, SETTINGS_SHA
    from revenue_extraction_fresh_replay import block_sockets
    from revenue_selection_acceptance import runtime_hashes
    from whole_filing_measurement import check_hash, git, local_server, read_record

    _, archives = frozen_config(FREEZE_REVISION)
    check_hash(SETTINGS_PATH, SETTINGS_SHA)
    settings = read_record(SETTINGS_PATH)["settings"]
    if retained is None:
        check_hash(ROOT / ".frag-model/challengers" / settings["weights"]["filename"], settings["weights"]["sha256"])
        runtime = ROOT / "build/llama-b6500-vulkan/llama-server.exe"
        require(runtime_hashes(runtime) == settings["runtime_file_sha256"], "Local runtime differs from #124.")
    else:
        sys.addaudithook(block_sockets)
    output.mkdir(parents=True, exist_ok=False)
    with ZipFile(PUBLIC / "custody.zip") as custody:
        for name, sha in archives.items():
            destination = output / "custody" / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(custody.read(name))
            check_hash(destination, sha)
    for arm, revision in REVISIONS.items():
        print(f"Starting {arm} at {revision}", flush=True)
        directory = output / arm
        directory.mkdir()
        snapshot = output / "snapshots" / arm
        with ZipFile(BytesIO(git("archive", "--format=zip", revision, "src", "scripts", "artifacts/phase06"))) as archive:
            archive.extractall(snapshot)
        env = os.environ | {
            "PYTHONPATH": os.pathsep.join(str(snapshot / part) for part in ("src", "artifacts/phase06", "scripts")),
            "PYTHONNOUSERSITE": "1",
        }
        command = [sys.executable, __file__, str(directory), "--worker", arm,
                   "--inputs", str(output / "custody/runner/inputs.zip")]
        if retained is not None:
            command.extend(["--replay", str(retained / arm)])
        server = local_server(directory, settings, ALIAS) if retained is None else nullcontext()
        with server:
            subprocess.run(command, cwd=snapshot, env=env, check=True)


def interval_links(original, case, reference):
    from expanded_extraction_holdout import value_byte
    from live_revenue_lookup import reopen_citation
    from score_annual_lookup_measurement import match_cell

    rows = (case.get("period_interpretation") or {}).get("dated_observations", [])
    linked = []
    for expected in reference["observations"]:
        matches = [row for row in rows if match_cell(original, row["value"], reference, expected)]
        if len(matches) != 1:
            continue
        row, = matches
        headers = row["annual_sources"]
        exact = (
            (row["start"], row["end"]) == (expected["start"], expected["end"])
            and {cell["byte"] for cell in expected["header_cells"]} <= {
                value_byte(original, locator.get("start", locator)) for locator in headers
            }
            and isinstance(reopen_citation(original, case["original_sha256"], {
                "title": "Annual interval source", "locator": row["value"],
                "context_locators": {f"annual_header_{index}": locator
                                     for index, locator in enumerate(headers, 1)},
            }), str)
        )
        linked.append({
            "expected_fiscal_year": expected["fiscal_year"], "start": row["start"], "end": row["end"],
            "value": row["value"], "annual_sources": headers, "exact_interval": exact,
            "assigned_fiscal_year": row.get("fiscal_year"), "gap": row.get("gap"),
        })
    return linked


def lookup_stage(case, result):
    if result["outcome"] in {"supported_answer", "grounded_abstention", "incorrect_numeric",
                             "unsupported_numeric", "unsupported_abstention"}:
        return result["outcome"]
    if not case["selection"]:
        return "statement_selection"
    requested = [link for link in result["observations"] if link["expected_fiscal_year"] == case["fiscal_year"]]
    if not requested:
        return "original_value_cell" if result["expected_present"] else "statement_period_inventory"
    if not requested[0]["exact_interval"]:
        return "annual_interval"
    if not result["exact_fiscal_year"]:
        return "fiscal_year_naming"
    if not case["lookup"]["fact"]:
        return "monetary_or_original_fact_verification"
    return "applicable_notes_or_answer_verification"


def score(output, retained=None, *, revisions=REVISIONS):
    sys.path.insert(0, str(PHASE))
    from annual_lookup_measurement import frozen_config, require
    from live_revenue_lookup import SETTINGS_PATH, SETTINGS_SHA
    from revenue_extraction_fresh_replay import block_sockets
    from score_annual_lookup_measurement import score_case
    from whole_filing_measurement import check_hash, file_inputs, read_json, read_record, save

    sys.addaudithook(block_sockets)
    _, archives = frozen_config(FREEZE_REVISION)
    custody = output / "custody"
    for name, sha in archives.items():
        check_hash(custody / name, sha)
    check_hash(SETTINGS_PATH, SETTINGS_SHA)
    cases = {arm: {} for arm in revisions}
    with ZipFile(custody / "runner/inputs.zip") as runner, ZipFile(custody / "scorer/expected.zip") as scorer:
        independent = json.loads(scorer.read("review.json"))
        references = {item["accession"]: item for item in independent["reviews"]}
        expected = {item["case_id"]: item for item in independent["expected"]}
        for source, original, questions in file_inputs(runner):
            reference = references[source["accession"]]
            for question in questions:
                key = question["case_id"]
                for arm in revisions:
                    record = read_record(output / arm / f"{key}.json.gz")
                    case = record["case"]
                    result = score_case(original, source["file_sha256"]["original.htm"], case, expected[key],
                                        reference, record["calls"])
                    result["observations"] = interval_links(original, case, reference)
                    result["accession"] = source["accession"]
                    result["expected_present"] = expected[key]["expected"] == "present"
                    requested = [link for link in result["observations"]
                                 if link["exact_interval"] and link["expected_fiscal_year"] == question["fiscal_year"]]
                    result["exact_interval"] = bool(requested)
                    result["exact_fiscal_year"] = any(
                        link["assigned_fiscal_year"] == question["fiscal_year"] for link in requested
                    )
                    result["stage"] = lookup_stage(case, result)
                    cases[arm][key] = result
    require(len(expected) == 40 and all(records.keys() == expected.keys() for records in cases.values()),
            "The comparison is missing questions from the frozen cohort.")
    expected_cells = sum(len(reference["observations"]) for reference in references.values())
    totals = {}
    for arm, records in cases.items():
        def reviewed_cells(predicate):
            return {(record["accession"], row["expected_fiscal_year"])
                    for record in records.values() for row in record["observations"] if predicate(row)}

        totals[arm] = {
            "outcomes": dict(Counter(record["outcome"] for record in records.values())),
            "stages": dict(Counter(record["stage"] for record in records.values())),
            "reviewed_cells": {
                "total": expected_cells, "exact_cells": len(reviewed_cells(lambda row: True)),
                "exact_intervals": len(reviewed_cells(lambda row: row["exact_interval"])),
                "exact_fiscal_years": len(reviewed_cells(lambda row: row["exact_interval"] and
                                                        row["assigned_fiscal_year"] == row["expected_fiscal_year"])),
            },
            **{measure: sum(record[measure] for record in records.values()) for measure in (
                "exact_cell", "exact_interval", "exact_fiscal_year", "model_calls", "reused_model_replies",
                "model_call_failures", "citations", "reopened_citations",
            )},
            "incorrect_fiscal_year_links": sum(link["correct_fiscal_year"] is False
                                               for case in records.values() for link in case["links"]),
            "incorrect_or_unsupported_numeric_answers": sum(case["outcome"] in {
                "incorrect_numeric", "unsupported_numeric",
            } for case in records.values()),
        }
    baseline, candidate = cases["baseline"], cases["candidate"]
    changes = {key: {
        field: [baseline[key][field], candidate[key][field]] for field in
        ("stage", "outcome", "exact_cell", "exact_interval", "exact_fiscal_year")
        if baseline[key][field] != candidate[key][field]
    } for key in expected}
    canonical = output / "score.json.gz"
    save(canonical, {
        "revisions": revisions, "archives": archives, "settings_sha256": SETTINGS_SHA,
        "totals": totals, "cases": cases, "changes": {key: row for key, row in changes.items() if row},
        "zero_error_gates_met": all(not totals["candidate"][metric] for metric in (
            "incorrect_fiscal_year_links", "incorrect_or_unsupported_numeric_answers",
        )),
    })
    if retained is not None:
        require(canonical.read_bytes() == (retained / canonical.name).read_bytes(), "The replayed score differs.")
        print("All 80 case records and the score match byte for byte with sockets blocked.", flush=True)
    elif all((output / arm / "startup.json").is_file() for arm in revisions):
        timings = {}
        for arm in revisions:
            seconds = {key: read_json(output / arm / f"{key}-timings.json")["wall_seconds"] for key in expected}
            timings[arm] = {
                "startup": read_json(output / arm / "startup.json"), "lookup_seconds": seconds,
                "total_seconds": sum(seconds.values()), "p50_seconds": median(seconds.values()),
                "p95_seconds": quantiles(seconds.values(), n=20, method="inclusive")[-1],
            }
        save(output / "timings.json", timings)
    print(json.dumps(totals, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--score-existing", action="store_true")
    parser.add_argument("--worker", choices=REVISIONS, help=argparse.SUPPRESS)
    parser.add_argument("--inputs", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        worker(args.worker, args.inputs, args.output, args.replay)
    else:
        retained = args.replay.resolve() if args.replay else None
        output = args.output.resolve()
        if not args.score_existing:
            capture(output, retained)
        score(output, retained)


if __name__ == "__main__":
    main()
