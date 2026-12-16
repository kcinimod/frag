"""Verify the Wingstop follow-up against the combined #152 replay replies."""

import gzip
import importlib
from io import BytesIO
import json
from typing import Any
from zipfile import ZipFile

import pytest

from frag.filing_claims import project_annual_lookup_replay
from frag.annual_note_claims import NoteDiscoveryCache
from test_model_periods import EVALUATION, PHASE, alter_original_heading, evaluation_case


COMBINED_CAPTURE = "remaining-evidence/captures.zip"
REPLAY_RECORDS = EVALUATION / "wingstop-combined-reconciliation/cases.json.gz"
ORIGINAL_CHECKS = {
    2022: ("357521000", (715459, 717345, 719264), (158614, 119011, 79896), 1378734),
    2023: ("460055000", (714684, 716777, 718697), (207077, 157138, 95840), 1378165),
    2024: ("625807000", (713910, 716209, 718129), (288354, 217630, 119823), 1377596),
}
CONTROLS = {
    "partial": (718350, "us-gaap:Revenues", "us-gaap:Expenses"),
    "wrong_period": (718350, 'contextRef="c-15"', 'contextRef="c-16"'),
    "non_reconciling": (718350, "119,823", "119,822"),
    "uncorroborated_partial": (1377347, "Advertising fees", "Promotional fees"),
}


def replay_combined(
    monkeypatch: pytest.MonkeyPatch, year: int, control: str | None = None,
) -> dict[str, Any]:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    case_id = f"WING-{year}"
    archive, baseline = evaluation_case(case_id, captures_path=COMBINED_CAPTURE)
    if control is not None:
        assert year == 2024
        archive = alter_original_heading(archive, *CONTROLS[control])

    def reply(_: str, stage: str, request: dict[str, Any]) -> str:
        if control is not None:
            # Apply the retained nominations to a labeled derivative. The case
            # records the derivative requests and hash alongside the original.
            ledger = (baseline["notes_interpretation"] if stage.startswith("notes-")
                      else baseline["period_interpretation"] if stage.startswith(("period-", "money-"))
                      else baseline["search"])
            request = ledger["calls"][stage]["request"]
        return str(runner.replay_case(baseline, stage, request))

    case = runner.run(
        archive, reply, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        note_discovery_cache=NoteDiscoveryCache(), planner_alias="frag-qwen25-15b-q4km",
        validate_primary_statement=True, match_fiscal_calendar_evidence=True, ground_period_absence=True,
        semantic_statement_review=False,
        scoped_interval_headers=True, match_tagged_fiscal_year_names=True,
    )[case_id]
    with ZipFile(BytesIO(archive)) as inputs, ZipFile(EVALUATION / "custody.zip") as custody, \
            ZipFile(BytesIO(custody.read("scorer/expected.zip"))) as scorer:
        source, = json.loads(inputs.read("manifest.json"))["sources"]
        original = inputs.read(source["path"])
        reviewed = json.loads(scorer.read("review.json"))
    independent, = (item for item in reviewed["reviews"] if item["accession"] == source["accession"])
    question, = (item for item in reviewed["expected"] if item["case_id"] == case_id)
    score = importlib.import_module("score_annual_lookup_measurement").score_case
    before = None if control else score(original, baseline["original_sha256"], baseline, question, independent, [])
    after = None if control else score(original, case["original_sha256"], case, question, independent, [])
    before_fact = baseline["lookup"]["fact"]
    after_fact = case["lookup"]["fact"]
    assert after_fact["locators"]["value"] == before_fact["locators"]["value"]
    assert after_fact["reporting_period"] == before_fact["reporting_period"]
    if control is None:
        assert case["lookup"]["original_cell"] == baseline["lookup"]["original_cell"]
        assert all(case["citation_excerpts"][key] == value for key, value in baseline["citation_excerpts"].items())
        if year == 2024:
            assert project_annual_lookup_replay(case, baseline) == baseline
    baseline_gaps, = (item["gaps"] for item in baseline["notes_interpretation"]["outcomes"].values())
    candidate_gaps, = (item["gaps"] for item in case["notes_interpretation"]["outcomes"].values())
    return {
        "baseline": {"original_sha256": baseline["original_sha256"], "gaps": baseline_gaps,
                     "stop": baseline["lookup"]["answer"]["status"], "score": before},
        "case": case, "gaps": candidate_gaps, "score": after,
    }


@pytest.mark.parametrize("year", ORIGINAL_CHECKS)
def test_combined_wingstop_lookup_credits_statement_and_independent_partial_note(
    monkeypatch: pytest.MonkeyPatch, year: int,
) -> None:
    result = replay_combined(monkeypatch, year)
    amount, positions, values, advertising_position = ORIGINAL_CHECKS[year]
    case = result["case"]
    lookup = case["lookup"]
    assert lookup["answer"]["status"] == "answered"
    assert lookup["fact"]["normalized_amount"] == amount
    assert lookup["fact"]["scale"] == 1000
    assert lookup["fact"]["currency"] == "USD"
    assert lookup["fact"]["scope"] == "consolidated"
    citations = lookup["answer"]["citations"]
    for position, value in zip(positions, values, strict=True):
        citation, = (item for item in citations if item["title"] == "Statement revenue reconciliation"
                     and item["locator"]["character"] == position and item["locator"]["table"] == 55)
        assert f"{value:,}" in case["citation_excerpts"][citation["id"]]
    note, = (item for item in citations if item["id"].startswith("disclosure-")
             and item["locator"].get("table") == 121 and item["locator"]["character"] == advertising_position)
    assert f"{values[1]:,}" in case["citation_excerpts"][note["id"]]
    before, after = result["baseline"]["score"], result["score"]
    assert after["outcome"] == "supported_answer"
    assert after["reopened_citations"] == after["citations"]
    assert all(after["required_disclosure_citations"].values())
    assert all(after["required_disclosure_citations"][topic] for topic, credit
               in before["required_disclosure_citations"].items() if credit)
    saved_replay = json.loads(gzip.decompress(REPLAY_RECORDS.read_bytes()))[f"WING-{year}"]
    assert result | {"case": project_annual_lookup_replay(case, saved_replay["case"])} == saved_replay


@pytest.mark.parametrize("control", CONTROLS)
def test_combined_wingstop_lookup_requires_an_exact_breakdown_and_matching_partial_note(
    monkeypatch: pytest.MonkeyPatch, control: str,
) -> None:
    result = replay_combined(monkeypatch, 2024, control)
    case = result["case"]
    assert case["original_sha256"] != result["baseline"]["original_sha256"]
    answer = case["lookup"]["answer"]
    assert answer["status"] == "evidence_unavailable"
    assert "reconciliation to the consolidated total" in answer["message"]
    assert all(item["title"] != "Statement revenue reconciliation" for item in answer["citations"])
    assert any(item["id"] == "disclosure-8-1377596" for item in answer["citations"])
    saved_replay = json.loads(gzip.decompress(REPLAY_RECORDS.read_bytes()))[control]
    assert result | {"case": project_annual_lookup_replay(case, saved_replay["case"])} == saved_replay
