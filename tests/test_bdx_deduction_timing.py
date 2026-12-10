"""Replay the original Becton Dickinson revenue deduction and obligation evidence."""

import gzip
import importlib
from io import BytesIO
import json
from typing import Any
from zipfile import ZipFile

import pytest

from frag.annual_note_claims import NoteDiscoveryCache
from frag.citations import citation_text
from test_bdx_qualification_review import TAX_EXPENSE, disclosure_score
from test_model_periods import EVALUATION, PHASE, alter_original_heading, evaluation_case


CAPTURE = "remaining-evidence/captures.zip"
RECORDS = EVALUATION / "becton-dickinson-deduction-timing/cases.json.gz"
DEDUCTIONS = "8:1607567"
OBLIGATIONS = "8:1615791"
CONTROLS = {
    "later_deductions": (1607819, "same period", "next period"),
    "overlapping_obligations": (1616635, "2025", "2022"),
}


def deduction_timing_lookup(
    monkeypatch: pytest.MonkeyPatch, year: int, control: str | None = None,
) -> dict[str, Any]:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    case_id = f"BDX-{year}"
    archive, baseline = evaluation_case(case_id, captures_path=CAPTURE)
    if control is not None:
        assert year == 2023
        archive = alter_original_heading(archive, *CONTROLS[control])

    def reply(_: str, stage: str, request: dict[str, Any]) -> str:
        if control is not None and stage.startswith("notes-review-"):
            # Retain the model's review when the labeled synthetic wording
            # changes. The capture records the actual derivative request.
            prior = baseline["notes_interpretation"]["calls"][stage]["request"]
            evidence = json.loads(request["messages"][1]["content"])["candidates"]
            retained = json.loads(prior["messages"][1]["content"])["candidates"]
            assert {key: (value["topic"], set(value["sources"])) for key, value in evidence.items()} == {
                key: (value["topic"], set(value["sources"])) for key, value in retained.items()
            }
            request = prior
        return str(runner.replay_case(baseline, stage, request))

    case = runner.run(
        archive, reply, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        note_discovery_cache=NoteDiscoveryCache(), planner_alias="frag-qwen25-15b-q4km",
        validate_primary_statement=True, match_fiscal_calendar_evidence=True, ground_period_absence=True,
        scoped_interval_headers=True, match_tagged_fiscal_year_names=True,
    )[case_id]
    with ZipFile(BytesIO(archive)) as inputs:
        filing, = json.loads(inputs.read("manifest.json"))["sources"]
        original = inputs.read(filing["path"])
    fact = case["lookup"]["fact"]
    outcome = case["notes_interpretation"]["outcomes"][fact["fact_id"]]
    baseline_fact = baseline["lookup"]["fact"]
    baseline_outcome = baseline["notes_interpretation"]["outcomes"][baseline_fact["fact_id"]]
    assert fact["reporting_period"] == baseline_fact["reporting_period"]
    assert fact["locators"]["value"] == baseline_fact["locators"]["value"]
    excerpts = {
        ref: citation_text(original, case["original_sha256"], {"title": "Original note", "locator": locator})
        for decision in outcome["decisions"]
        for ref, locator in zip(decision["sources"], decision["locators"], strict=True)
        if ref in {DEDUCTIONS, OBLIGATIONS, TAX_EXPENSE}
    }
    return {
        "case": case, "gaps": outcome["gaps"], "excerpts": excerpts,
        "baseline": {
            "original_sha256": baseline["original_sha256"], "gaps": baseline_outcome["gaps"],
            "status": baseline["lookup"]["answer"]["status"],
            "score": disclosure_score(original, baseline, year) if control is None else None,
        },
        "score": disclosure_score(original, case, year) if control is None else None,
    }


def test_fy2023_revenue_passes_after_separating_deductions_and_future_obligations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = deduction_timing_lookup(monkeypatch, 2023)
    case = result["case"]
    answer = case["lookup"]["answer"]
    assert answer["status"] == "answered"
    assert case["lookup"]["fact"]["normalized_amount"] == "19372000000"
    outcome, = case["notes_interpretation"]["outcomes"].values()
    decisions = {tuple(decision["sources"]): decision for decision in outcome["decisions"]}
    for ref, status in ((DEDUCTIONS, "supported"), (OBLIGATIONS, "inapplicable"), (TAX_EXPENSE, "inapplicable")):
        assert decisions[(ref,)]["topic"] == "revenue_qualification"
        assert decisions[(ref,)]["status"] == status
    assert "rebates, sales discounts and sales returns" in result["excerpts"][DEDUCTIONS]
    assert "estimated to be approximately $2.8 billion at September 30, 2025" in result["excerpts"][OBLIGATIONS]
    assert "foreign tax" in result["excerpts"][TAX_EXPENSE] and "Embecta" in result["excerpts"][TAX_EXPENSE]
    assert "disclosure-8-1607567" in case["citation_excerpts"]
    assert result["baseline"]["score"]["outcome"] == "evidence_gap"
    score = result["score"]
    assert score["outcome"] == "supported_answer"
    assert score["reopened_citations"] == score["citations"]
    assert all(score["required_disclosure_citations"].values())
    assert result == json.loads(gzip.decompress(RECORDS.read_bytes()))["BDX-2023"]


def test_fy2024_revenue_preserves_the_supported_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    result = deduction_timing_lookup(monkeypatch, 2024)
    _, baseline = evaluation_case("BDX-2024", captures_path=CAPTURE)
    assert baseline["notes_interpretation"]["discovery"]["reused"]
    baseline["notes_interpretation"]["discovery"]["reused"] = False
    assert result["case"] == baseline
    assert result["case"]["lookup"]["fact"]["normalized_amount"] == "20178000000"
    assert result["score"]["outcome"] == "supported_answer"
    assert result == json.loads(gzip.decompress(RECORDS.read_bytes()))["BDX-2024"]


@pytest.mark.parametrize(("control", "disputed_ref", "wording"), [
    ("later_deductions", DEDUCTIONS, "recorded in the next period"),
    ("overlapping_obligations", OBLIGATIONS, "September 30, 2022"),
])
def test_fy2023_revenue_withholds_without_supported_timing(
    monkeypatch: pytest.MonkeyPatch, control: str, disputed_ref: str, wording: str,
) -> None:
    result = deduction_timing_lookup(monkeypatch, 2023, control)
    case = result["case"]
    assert case["original_sha256"] != result["baseline"]["original_sha256"]
    assert case["lookup"]["answer"]["status"] == "evidence_unavailable"
    assert result["gaps"] == result["baseline"]["gaps"]
    assert wording in result["excerpts"][disputed_ref]
    assert f"disclosure-{disputed_ref.replace(':', '-')}" in case["citation_excerpts"]
    assert result == json.loads(gzip.decompress(RECORDS.read_bytes()))[control]
