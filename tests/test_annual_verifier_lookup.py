"""Qualify the pinned candidate at the filing lookup boundary on opened data."""

import gzip
from hashlib import sha256
from importlib import import_module
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from typing import Any
from zipfile import ZipFile

from frag.filing_claims import project_annual_lookup_replay

ROOT = Path(__file__).resolve().parents[1]
PHASE = ROOT / "artifacts/phase06"
ARCHIVES = PHASE / "annual-lookup-evaluation"
RUNNER_SHA256 = "b6df1468e5ad45b35be85f6c1d04ca1e1f89b4c14961105c10f7c89b4547b882"


def test_candidate_filing_lookup_replays_with_runner_inputs_only(tmp_path: Path) -> None:
    member = "candidate/ABBV-2024.json.gz"
    stronger = ARCHIVES / "stronger-disclosure-review"
    with ZipFile(ARCHIVES / "custody.zip") as opened:
        payload = opened.read("runner/inputs.zip")
    runner = tmp_path / "inputs.zip"
    runner.write_bytes(payload)
    retained = stronger / "remaining-gap-recovery/full-capture.zip"
    prior = stronger / "release-recovery/scoped-full-capture.zip"
    for name, archive in (("retained", retained), ("prior", prior)):
        with ZipFile(archive) as records:
            # Only the model ledgers enter the lookup process.
            sample = json.loads(gzip.decompress(records.read(member)))
        ledger = {field: sample[field] for field in ("calls", "stages")}
        (tmp_path / f"{name}.json").write_text(json.dumps(ledger), encoding="utf-8")

    subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), str(tmp_path)], cwd=tmp_path, check=True)
    replayed = json.loads((tmp_path / "result.json").read_bytes())
    with ZipFile(retained) as records:
        saved = json.loads(gzip.decompress(records.read(member)))
    projected = project_annual_lookup_replay(replayed["case"], saved["case"])
    assert replayed | {"case": projected} == saved


def replay_candidate(fixture: Path) -> None:
    # This child receives a runner archive and model ledgers in its working directory.
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts"), str(PHASE)]
    preflight = import_module("annual_verifier_holdout")
    recovery = import_module("compare_disclosure_recovery")
    final = import_module("compare_remaining_disclosure_gaps")
    notes = import_module("frag.annual_note_claims")
    sys.addaudithook(recovery.block_sockets)
    payload = (fixture / "inputs.zip").read_bytes()
    preflight.verify_runner_archive(payload, RUNNER_SHA256)
    with ZipFile(BytesIO(payload)) as runner:
        source, original, question = next(
            (source, original, question)
            for source, original, questions in recovery.file_inputs(runner)
            for question in questions if question["case_id"] == "ABBV-2024"
        )
    prompt = (recovery.RECORD / "disclosure-reasons.txt").read_text(encoding="utf-8").strip()
    graph_system = recovery.GRAPH_SCOPE + prompt.replace(
        "Return exactly one decide claim.", "When concluding, return exactly one decide claim.",
    )
    result, _ = recovery.run_case(
        source, original, question, notes.NoteDiscoveryCache(discoveries=final.PolicyDiscoveries(original)),
        json.loads((fixture / "prior.json").read_bytes()), json.loads((fixture / "retained.json").read_bytes()),
        None, graph_system, qualify=final.qualification_instruction,
    )
    (fixture / "result.json").write_text(json.dumps(result), encoding="utf-8")
    exercise_capture_adapter(fixture, source, original, question, result)


def exercise_capture_adapter(
    fixture: Path, source: dict[str, Any], original: bytes, question: dict[str, Any], retained: dict[str, Any],
) -> None:
    driver = import_module("run_annual_verifier_holdout")
    selectors = import_module("revenue_selection_model")
    responses = {
        json.dumps(entry["request"], sort_keys=True): entry["reply"] for entry in retained["calls"]
    }

    def observed_reply(_selector: object, path: str, request: dict[str, Any]) -> dict[str, Any]:
        assert path == "/v1/chat/completions"
        lookup = request | {"model": "frag-layout-guidance"}
        reply = responses[json.dumps(lookup, sort_keys=True)]
        if "response" not in reply:
            raise selectors.ModelUnavailable(reply["error"])
        return dict(reply["response"], model=request["model"])

    selectors.LocalSelector.request = observed_reply
    single = fixture / "single-case.zip"
    with ZipFile(single, "w") as archive:
        archive.writestr("manifest.json", json.dumps({"sources": [source], "questions": [question]}))
        archive.writestr(source["path"], original)
    digest = sha256(single.read_bytes()).hexdigest()
    capture = fixture / "capture"
    replay = fixture / "replay"
    capture.mkdir()
    replay.mkdir()
    driver.capture_arm("candidate", single, digest, capture, None, "qualification")
    driver.capture_arm("candidate", single, digest, replay, capture, "qualification")
    name = f"{question['case_id']}.json.gz"
    assert (capture / name).read_bytes() == (replay / name).read_bytes()
    record = json.loads(gzip.decompress((capture / name).read_bytes()))
    assert record["case"] == retained["case"]
    assert {call["role"] for call in record["calls"]} == {"upstream", "verifier"}


if __name__ == "__main__":
    replay_candidate(Path(sys.argv[1]))
