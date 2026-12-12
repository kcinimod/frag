"""Qualify the holdout archive boundary and scorer with opened #124 and #169 evidence."""

import gzip
from hashlib import sha256
from importlib import import_module
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest


PHASE = Path(__file__).resolve().parents[1] / "artifacts/phase06"
EVALUATION = PHASE / "annual-lookup-evaluation"
RETAINED_RUNNER_SHA256 = "b6df1468e5ad45b35be85f6c1d04ca1e1f89b4c14961105c10f7c89b4547b882"
CAPTURE = EVALUATION / "stronger-disclosure-review/remaining-gap-recovery/full-capture.zip"


@pytest.mark.parametrize("control", ["sealed", "wrong_digest", "scorer_member", "reference_in_question", "wrong_order"])
def test_runner_preflight_checks_seal_and_boundary(
    control: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.syspath_prepend(str(PHASE))
    verify_runner_archive = import_module("annual_verifier_holdout").verify_runner_archive
    with ZipFile(EVALUATION / "custody.zip") as custody:
        payload = custody.read("runner/inputs.zip")

    expected_hash = RETAINED_RUNNER_SHA256
    if control == "wrong_digest":
        payload += b"changed"
    elif control != "sealed":
        # Labeled synthetic corruptions with a recomputed outer seal.
        output = BytesIO()
        with ZipFile(BytesIO(payload)) as original, ZipFile(output, "w", ZIP_DEFLATED) as changed:
            for name in original.namelist():
                member = original.read(name)
                if name == "manifest.json":
                    manifest = json.loads(member)
                    if control == "reference_in_question":
                        manifest["questions"][0]["expected"] = "present"
                    if control == "wrong_order":
                        questions = manifest["questions"]
                        questions[0], questions[1] = questions[1], questions[0]
                    member = json.dumps(manifest).encode()
                changed.writestr(name, member)
            if control == "scorer_member":
                changed.writestr("review.json", "{}")
        payload = output.getvalue()
        expected_hash = sha256(payload).hexdigest()

    if control == "sealed":
        manifest = verify_runner_archive(payload, expected_hash)
        assert len(manifest["sources"]) == 12
        assert len(manifest["questions"]) == 40
        return

    failures = {
        "wrong_digest": "runner archive SHA-256",
        "scorer_member": "archive entry allowlist",
        "reference_in_question": "frozen runner question order",
        "wrong_order": "frozen runner question order",
    }
    with pytest.raises(ValueError, match=failures[control]):
        verify_runner_archive(payload, expected_hash)


@pytest.mark.parametrize(("case_id", "control", "outcome"), [
    ("ABBV-2024", "retained", "supported_answer"),
    ("ABBV-2024", "wrong_amount", "incorrect_numeric"),
    ("ABBV-2024", "missing_disclosures", "unsupported_numeric"),
    ("CDW-2021", "retained", "grounded_abstention"),
    ("CDW-2021", "incomplete_inventory", "unsupported_abstention"),
])
def test_independent_scorer_uses_original_disclosures_and_period_inventory(
    case_id: str, control: str, outcome: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.syspath_prepend(str(PHASE))
    score_case = import_module("score_annual_lookup_measurement").score_case
    with ZipFile(CAPTURE) as capture:
        record = json.loads(gzip.decompress(capture.read(f"candidate/{case_id}.json.gz")))
    with ZipFile(EVALUATION / "custody.zip") as custody:
        with ZipFile(BytesIO(custody.read("scorer/expected.zip"))) as scorer:
            independent = json.loads(scorer.read("review.json"))
        question, = (row for row in independent["expected"] if row["case_id"] == case_id)
        reference, = (row for row in independent["reviews"] if row["accession"] == question["accession"])
        with ZipFile(BytesIO(custody.read("runner/inputs.zip"))) as runner:
            original = runner.read(f"{question['accession']}/original.htm")

    case = record["case"]
    answer = case["lookup"]["answer"]
    # The controls alter only the reported result, preserving the independent original.
    if control == "wrong_amount":
        answer["fact"]["normalized_amount"] = "56333000000"
    if control == "missing_disclosures":
        answer["citations"] = [item for item in answer["citations"] if not item["id"].startswith("disclosure-")]
    if control == "incomplete_inventory":
        case["statement_periods"]["period_headers"].pop("2022")

    score = score_case(original, sha256(original).hexdigest(), case, question, reference, record["calls"])
    assert score["outcome"] == outcome
    assert score["citations"] == score["reopened_citations"]
