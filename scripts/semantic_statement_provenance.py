"""Audit the mixed semantic statement capture and its socket-blocked replay."""

import argparse
from collections import Counter
import json
from hashlib import sha256
from pathlib import Path
import re
import sys
from zipfile import ZipFile

import run_semantic_statement_comparison as driver
from semantic_statement_transport import matching_prior_calls


JOURNAL = "transport-provenance.jsonl"


def checked_calls(record, source, question, token, cache):
    case_id = question["case_id"]
    case = record["case"]
    expected = {"original_sha256": source["file_sha256"]["original.htm"],
                "fiscal_year": question["fiscal_year"], "ticker": source["ticker"]}
    driver.frozen.require(all(case.get(key) == value for key, value in expected.items()),
                          f"The capture case differs from the frozen original at {case_id}.")
    for call in record["calls"]:
        role = call["role"]
        request_sha = call["request_sha256"]
        driver.frozen.require(role in driver.frozen.PORTS and isinstance(call["stage"], str)
                              and re.fullmatch(r"[0-9a-f]{64}", request_sha) is not None
                              and call["request"]["model"] == f"{driver.ARM}-{role}-{token}",
                              f"The call identity differs at {case_id}/{call['stage']}.")
        key = (role, request_sha)
        cached = cache.get(key)
        driver.frozen.require(call["reused"] is (cached is not None),
                              f"The warm-cache decision differs at {case_id}/{call['stage']}.")
        if cached is not None:
            driver.frozen.require(call["request"] == cached["request"] and call["reply"] == cached["reply"],
                                  f"The warm-cache request or reply differs at {case_id}/{call['stage']}.")
        if role == "upstream" and call["status"] == "complete":
            cache.setdefault(key, call)
        yield call


def audit_calls(source, question, prior_calls, calls, events, fingerprint=None):
    case_id = question["case_id"]
    counts = Counter()
    for call in calls:
        if call["reused"]:
            counts["warm_cache"] += 1
            continue
        wire_sha = call["request_sha256"]
        matches = matching_prior_calls(prior_calls, call["stage"], call["role"], wire_sha, call["request"], fingerprint)
        expected = {"case_id": case_id, "accession": source["accession"],
                    "original_sha256": source["file_sha256"]["original.htm"], "stage": call["stage"],
                    "role": call["role"], "request_sha256": wire_sha}
        origin = "retained" if len(matches) == 1 else "live"
        if origin == "retained":
            driver.frozen.require(call["reply"] == matches[0]["reply"]
                                  and (fingerprint is None or call["status"] == matches[0]["status"]),
                                  f"The retained reply differs from the first capture at {case_id}/{call['stage']}.")
            expected.update(retained_case_id=case_id, retained_request_sha256=wire_sha)
        driver.frozen.require(next(events, None) == expected | {"origin": origin},
                              f"The transport journal differs at {case_id}/{call['stage']}.")
        counts[origin] += 1
    return counts


def audit(runner: Path, prior: Path, candidate: Path, replay: Path | None) -> dict[str, int]:
    from annual_verifier_holdout import verify_runner_archive
    from frag.filing_claims import unique_json_keys
    from revenue_selection_model import RUNTIME_FINGERPRINT
    from whole_filing_measurement import file_inputs, read_record

    frozen = driver.frozen
    freeze = frozen.accepted_freeze(driver.FREEZE_REVISION)
    runner_sha = freeze["archives"]["runner/inputs.zip"]
    manifest = verify_runner_archive(runner.read_bytes(), runner_sha)
    expected_cases = {f"{question['case_id']}.json.gz" for question in manifest["questions"]}
    receipt = (candidate / "run.json").read_bytes()
    run = json.loads(receipt, object_pairs_hook=unique_json_keys)
    revision = run["source_revision"]
    frozen.require(re.fullmatch(r"[0-9a-f]{40}", revision) is not None, "The candidate has no full source pin.")
    driver.require_semantic_revision(revision)
    expected_run = {
        "arm": driver.ARM, "source_revision": revision, "runner_sha256": runner_sha,
        "freeze_revision": driver.FREEZE_REVISION, "request_timeout_seconds": None,
        "upstream_device": driver.UPSTREAM_DEVICE, "verifier_device": driver.VERIFIER_DEVICE,
        "semantic_statement_review": True,
    }
    frozen.require(expected_run.items() <= run.items(), "The candidate provenance differs from the comparison brief.")
    original_receipt = run["reuse_live"]
    recorded_outcomes = original_receipt.get("reuse_recorded_outcomes", False)
    frozen.require("reuse_recorded_outcomes" not in original_receipt or recorded_outcomes is True,
                   "The recorded outcome receipt flag is invalid.")
    fingerprint = RUNTIME_FINGERPRINT if recorded_outcomes else None
    token, prior_receipt = driver.reuse_provenance(
        prior, expected_cases, expected_run, revision, reuse_recorded_outcomes=recorded_outcomes,
    )
    frozen.require(isinstance(original_receipt.get("capture"), str) and original_receipt.get("capture")
                   and {key: value for key, value in original_receipt.items() if key != "capture"} == {
                       key: value for key, value in prior_receipt.items() if key != "capture"
                   }
                   and token == run["run_token"], "The first capture differs from its retained receipt.")
    frozen.require({path.name for path in candidate.glob("*.json.gz")} == expected_cases,
                   "The mixed capture has different case coverage.")
    journal = (candidate / JOURNAL).read_bytes()
    if replay is not None:
        frozen.require(receipt == (replay / "run.json").read_bytes() and journal == (replay / JOURNAL).read_bytes(),
                       "Offline replay changed the mixed capture receipt or journal.")
        frozen.require({path.name for path in replay.glob("*.json.gz")} == expected_cases,
                       "Offline replay has different case coverage.")
    events = (json.loads(line, object_pairs_hook=unique_json_keys) for line in journal.splitlines())
    counts = Counter()
    with ZipFile(runner) as archive:
        for source, original, questions in file_inputs(archive):
            original_sha = sha256(original).hexdigest()
            frozen.require(original_sha == source["file_sha256"]["original.htm"], "The frozen original differs.")
            caches: tuple[dict, dict] = ({}, {})
            for question in questions:
                frozen.require(question["accession"] == source["accession"], "The frozen filing attribution differs.")
                name = f"{question['case_id']}.json.gz"
                old_calls = list(checked_calls(read_record(prior / name), source, question, token, caches[0]))
                new_calls = checked_calls(read_record(candidate / name), source, question, token, caches[1])
                counts.update(audit_calls(source, question, old_calls, new_calls, events, fingerprint))
                if replay is not None:
                    frozen.require((candidate / name).read_bytes() == (replay / name).read_bytes(),
                                   f"Offline replay changed the mixed case record at {name}.")
    frozen.require(next(events, None) is None, "The transport journal has extra entries.")
    return {key: counts[key] for key in ("retained", "live", "warm_cache")}


def main() -> None:
    sys.path.insert(0, str(driver.frozen.PHASE))
    from revenue_extraction_fresh_replay import block_sockets

    sys.addaudithook(block_sockets)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runner", type=Path)
    parser.add_argument("first_capture", type=Path)
    parser.add_argument("mixed_capture", type=Path)
    parser.add_argument("--replay", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.runner, args.first_capture, args.mixed_capture, args.replay), sort_keys=True))


if __name__ == "__main__":
    main()
