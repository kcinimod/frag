"""Capture and replay the #140 annual revenue comparison against #134."""

import argparse
from contextlib import nullcontext
from functools import partial
from pathlib import Path
import sys
from zipfile import ZipFile

from compare_annual_gap_recovery import candidate_lookup, candidate_worker, run_worker, timing_metrics
from compare_fiscal_period_cohort import FREEZE_REVISION, PHASE, ROOT, score


DRIVER = Path(__file__).resolve()
REVISIONS = {
    "baseline": "e9f50f13194306cd3f27f052cd44ab24af30882f",
    "candidate": "5ea8bfa92be36982847198f93c54d603b7cd901d",
}
BASELINE_SHA = "5c8461d1c104b5881cb6e425b69daccc5ddcef76d9dc69a437a6fbb345bec144"


def compare(output, retained):
    sys.path.insert(0, str(PHASE))
    from annual_lookup_measurement import ALIAS, PUBLIC, frozen_config, require
    from live_revenue_lookup import SETTINGS_PATH, SETTINGS_SHA
    from revenue_extraction_fresh_replay import block_sockets
    from revenue_selection_acceptance import runtime_hashes
    from whole_filing_measurement import check_hash, local_server, read_record

    _, hashes = frozen_config(FREEZE_REVISION)
    history = PUBLIC / "combined-gap-recovery/captures.zip"
    check_hash(history, BASELINE_SHA)
    check_hash(SETTINGS_PATH, SETTINGS_SHA)
    settings = read_record(SETTINGS_PATH)["settings"]
    if retained is None:
        weights = settings["weights"]
        check_hash(ROOT / ".frag-model/challengers" / weights["filename"], weights["sha256"])
        runtime = ROOT / "build/llama-b6500-vulkan/llama-server.exe"
        require(runtime_hashes(runtime) == settings["runtime_file_sha256"], "Local runtime differs from #134.")
    else:
        sys.addaudithook(block_sockets)

    output.mkdir(parents=True, exist_ok=False)
    with ZipFile(PUBLIC / "custody.zip") as custody:
        for name, digest in hashes.items():
            target = output / "custody" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(custody.read(name))
            check_hash(target, digest)
    baseline = output / "baseline"
    baseline.mkdir()
    with ZipFile(history) as archive:
        for name in archive.namelist():
            path = Path(name)
            if path.parent == Path("candidate") and path.suffix in {".gz", ".json"}:
                (baseline / path.name).write_bytes(archive.read(name))
        (output / "baseline-score.json.gz").write_bytes(archive.read("score.json.gz"))

    candidate = output / "candidate"
    candidate.mkdir()
    server = local_server(candidate, settings, ALIAS) if retained is None else nullcontext()
    with server:
        run_worker("candidate", output, retained / "candidate" if retained else None,
                   revisions=REVISIONS, driver=DRIVER)
    # This scorer also checks the retained score byte for byte on replay.
    score(output, retained, revisions=REVISIONS)
    report(output, retained or output)


def report(output, timing_source):
    from annual_lookup_measurement import ALIAS, require
    from whole_filing_measurement import file_inputs, read_json, read_record, save

    summary = read_record(output / "score.json.gz")
    before, after = (summary["cases"][arm] for arm in REVISIONS)
    historical = read_record(output / "baseline-score.json.gz")
    require(before == historical["cases"]["candidate"], "Frozen scoring changed the #134 baseline cases.")
    with ZipFile(output / "custody/runner/inputs.zip") as runner:
        order = [(q, index == 0) for _, _, questions in file_inputs(runner) for index, q in enumerate(questions)]
    metrics = {}
    for arm, timings in (("baseline", output / "baseline"), ("candidate", timing_source / "candidate")):
        metrics[arm] = timing_metrics(
            lambda key: read_record(output / arm / f"{key}.json.gz"),
            lambda key: read_json(timings / f"{key}-timings.json"), order, ALIAS,
        )
        metrics[arm]["startup"] = read_json(timings / "startup.json")
        cases = metrics[arm]["cases"].values()
        metrics[arm]["discovery_reuse_count"] = sum(case["discovery_reused"] for case in cases)
        for stage in ("discovery", "review"):
            metrics[arm][f"{stage}_total_seconds"] = sum(case[f"{stage}_seconds"] for case in cases)
    changes, lost_notes = {}, {}
    for key, old in before.items():
        new = after[key]
        fields = ("stage", "outcome", "exact_cell", "exact_interval", "exact_fiscal_year", "observations",
                  "required_disclosure_citations", "citations", "reopened_citations")
        changes[key] = {field: [old[field], new[field]] for field in fields if old[field] != new[field]}
        old_notes, new_notes = (case["required_disclosure_citations"] for case in (old, new))
        lost = sorted(group for group, credited in old_notes.items() if credited and not new_notes.get(group))
        if lost:
            lost_notes[key] = lost

    def evidence_keys(records, predicate):
        return {(case["accession"], row["expected_fiscal_year"])
                for case in records.values() for row in case["observations"] if predicate(row)}

    evidence_checks = {
        "cell": lambda row: True,
        "interval": lambda row: row["exact_interval"],
        "fiscal_year": lambda row: row["exact_interval"] and row["assigned_fiscal_year"] == row["expected_fiscal_year"],
    }
    losses = {field: sorted(evidence_keys(before, predicate) - evidence_keys(after, predicate))
              for field, predicate in evidence_checks.items()}
    new_answers = [key for key in before if before[key]["outcome"] != "supported_answer"
                   and after[key]["outcome"] == "supported_answer"]
    candidate_totals = summary["totals"]["candidate"]
    gates = {
        "additional_supported_numeric_answer": bool(new_answers),
        "preserved_cells_intervals_and_names": not any(losses.values()),
        "preserved_credited_disclosures": not lost_notes,
        "preserved_sprouts_fy2024_answer": after["SFM-2024"]["outcome"] == "supported_answer",
        "preserved_grounded_abstentions": all(after[key]["outcome"] == "grounded_abstention"
                                              for key in ("SFM-2021", "AVT-2022")),
        "zero_incorrect_fiscal_year_links": not candidate_totals["incorrect_fiscal_year_links"],
        "zero_incorrect_or_unsupported_numeric_answers": not candidate_totals["incorrect_or_unsupported_numeric_answers"],
        "zero_unsupported_abstentions": not candidate_totals["outcomes"].get("unsupported_abstention"),
        "all_citations_reopened": all(case["citations"] == case["reopened_citations"] for case in after.values()),
    }
    path = output / "comparison.json"
    save(path, {
        "timings": metrics, "changes": {key: row for key, row in changes.items() if row},
        "exact_evidence_losses": losses, "credited_disclosure_losses": lost_notes,
        "supported_answer_gains": new_answers, "gates": gates, "meets_evidence_gates": all(gates.values()),
    })
    if timing_source != output:
        require(path.read_bytes() == (timing_source / path.name).read_bytes(), "The replayed comparison differs.")
        print("The 40 candidate case records, frozen score, and comparison match with sockets blocked.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--inputs", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        lookup = partial(candidate_lookup, scoped_interval_headers=True, match_tagged_fiscal_year_names=True)
        candidate_worker(args.inputs, args.output, args.replay, lookup=lookup)
    else:
        compare(args.output.resolve(), args.replay.resolve() if args.replay else None)


if __name__ == "__main__":
    main()
