"""Replay Wingstop's statement and applicable revenue disclosures offline."""

import gzip
import importlib
from io import BytesIO
import json
from typing import Any
from zipfile import ZipFile

import pytest

from frag.filing_claims import project_annual_lookup_replay
from frag.annual_note_claims import NoteDiscoveryCache
from test_issuer_naming_review import BASELINE
from test_model_periods import EVALUATION, PHASE, alter_original_heading, evaluation_case


WINGSTOP = {
    2022: ("357521000", ["158,614", "119,011", "79,896"], ["142,900", "119,011", "4,357"]),
    2023: ("460055000", ["207,077", "157,138", "95,840"], ["186,455", "157,138", "5,064"]),
    2024: ("625807000", ["288,354", "217,630", "119,823"], ["259,632", "217,630", "6,080"]),
}
CONTROL_EDITS = {
    "partial": ("us-gaap:Revenues", "us-gaap:Expenses"),
    "wrong_period": ('contextRef="c-15"', 'contextRef="c-16"'),
    "non_reconciling": ("119,823", "119,822"),
}
REPLAY_RECORDS = EVALUATION / "wingstop-revenue-reconciliation/cases.json.gz"


def replay_wingstop(
    monkeypatch: pytest.MonkeyPatch, year: int, control: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any], bytes]:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    case_id = f"WING-{year}"
    archive, saved = evaluation_case(case_id, captures_path=BASELINE)
    if control in CONTROL_EDITS:
        assert year == 2024
        # Synthetic variants keep the physical HTML coordinates. The editor
        # records the derivative hash alongside the preserved source hash.
        assert control is not None
        archive = alter_original_heading(archive, 718350, *CONTROL_EDITS[control])

    def reply(_: str, stage: str, request: dict[str, Any]) -> str:
        if control in CONTROL_EDITS:
            # The synthetic document changes request text and source-bound fact
            # IDs. Keep the original nominations and record the new requests.
            ledger = (saved["notes_interpretation"] if stage.startswith("notes-")
                      else saved["period_interpretation"] if stage.startswith(("period-", "money-"))
                      else saved["search"])
            return str(runner.replay_case(saved, stage, ledger["calls"][stage]["request"]))
        retained = str(runner.replay_case(saved, stage, request))
        if stage == f"notes-review-{year}-4" and (year != 2024 or control == "conflicting_review"):
            # Authored follow-up reply. The original disclosure explicitly describes
            # a partial breakdown, which the retained reply treated as inapplicable.
            claims = json.loads(retained)["claims"]
            if control == "conflicting_review":
                claims[0].update(status="conflicting", reason="The note contradicts the annual statement.")
            else:
                claims[0].update(status="supported", reason="The note discloses a subset of annual revenue.")
            return json.dumps({"claims": claims})
        return retained

    result = runner.run(
        archive, reply, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        note_discovery_cache=NoteDiscoveryCache(), planner_alias="frag-qwen25-15b-q4km",
        validate_primary_statement=True, match_fiscal_calendar_evidence=True, ground_period_absence=True,
        semantic_statement_review=False,
        scoped_interval_headers=True, match_tagged_fiscal_year_names=True,
    )[case_id]
    return result, saved, archive


@pytest.mark.parametrize("year", WINGSTOP)
def test_wingstop_statement_reconciles_with_a_separate_partial_note(
    monkeypatch: pytest.MonkeyPatch, year: int,
) -> None:
    case, saved, archive = replay_wingstop(monkeypatch, year)
    amount, components, partial = WINGSTOP[year]
    lookup = case["lookup"]
    assert lookup["original_cell"] == saved["lookup"]["original_cell"]
    assert lookup["fact"]["reporting_period"] == saved["lookup"]["fact"]["reporting_period"]
    assert lookup["answer"]["status"] == "answered"
    assert lookup["fact"]["normalized_amount"] == amount
    citations = lookup["answer"]["citations"]
    for table, values in ((55, components), (121, partial)):
        excerpts = [
            case["citation_excerpts"][citation["id"]]
            for citation in citations if citation["id"].startswith("disclosure-")
            and citation["locator"].get("table") == table
        ]
        assert all(any(value in excerpt for excerpt in excerpts) for value in values)
    with ZipFile(BytesIO(archive)) as inputs, ZipFile(EVALUATION / "custody.zip") as custody, \
            ZipFile(BytesIO(custody.read("scorer/expected.zip"))) as scorer:
        source, = json.loads(inputs.read("manifest.json"))["sources"]
        original = inputs.read(source["path"])
        reviewed = json.loads(scorer.read("review.json"))
    independent, = (item for item in reviewed["reviews"] if item["accession"] == source["accession"])
    question, = (item for item in reviewed["expected"] if item["case_id"] == f"WING-{year}")
    score = importlib.import_module("score_annual_lookup_measurement").score_case
    before, after = [score(original, record["original_sha256"], record, question, independent, [])
                     for record in (saved, case)]
    assert after["outcome"] == "supported_answer"
    assert after["reopened_citations"] == after["citations"]
    assert all(after["required_disclosure_citations"][key] for key, credit
               in before["required_disclosure_citations"].items() if credit)
    saved_replay = json.loads(gzip.decompress(REPLAY_RECORDS.read_bytes()))[f"WING-{year}"]
    assert project_annual_lookup_replay(case, saved_replay) == saved_replay


@pytest.mark.parametrize("control", CONTROL_EDITS)
def test_wingstop_lookup_withholds_when_statement_breakdown_does_not_reconcile(
    monkeypatch: pytest.MonkeyPatch, control: str,
) -> None:
    case, saved, _ = replay_wingstop(monkeypatch, 2024, control)
    lookup = case["lookup"]
    assert lookup["fact"]["locators"]["value"] == saved["lookup"]["fact"]["locators"]["value"]
    assert lookup["fact"]["reporting_period"] == saved["lookup"]["fact"]["reporting_period"]
    assert lookup["answer"]["reason"] == "unverified"
    assert "reconciliation to the consolidated total" in lookup["answer"]["message"]
    assert all("Statement revenue reconciliation" != citation["title"] for citation in lookup["answer"]["citations"])
    assert any("217,630" in excerpt and "1377596" in excerpt
               for excerpt in case["citation_excerpts"].values())
    saved_replay = json.loads(gzip.decompress(REPLAY_RECORDS.read_bytes()))[control]
    assert project_annual_lookup_replay(case, saved_replay) == saved_replay


def test_wingstop_lookup_withholds_after_a_conflicting_note_review(monkeypatch: pytest.MonkeyPatch) -> None:
    case, _, _ = replay_wingstop(monkeypatch, 2024, "conflicting_review")
    assert case["lookup"]["answer"]["reason"] == "unverified"
    assert "The note contradicts the annual statement." in case["lookup"]["answer"]["message"]
    assert all(citation["title"] != "Statement revenue reconciliation"
               for citation in case["lookup"]["answer"]["citations"])
