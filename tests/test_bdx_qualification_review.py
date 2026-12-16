"""Replay Becton Dickinson disclosure decisions at the original annual lookup seam."""

import gzip
import importlib
from io import BytesIO
import json
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import pytest

from frag.filing_claims import project_annual_lookup_replay
from frag.annual_note_claims import NoteDiscoveryCache
from frag.citations import citation_text
from test_issuer_naming_review import append_synthetic_naming_passage
from test_model_periods import EVALUATION, alter_original_heading, evaluation_case


BASELINE = "interval-and-name-repair/captures.zip"
RECORDS = EVALUATION / "becton-dickinson-qualification-review/focused-lookups.json.gz"
TAX_EXPENSE = "8:1399177"
REVENUE_CONFLICT = (
    "In fiscal year 2024, the Company restated consolidated revenue to include sales from discontinued operations. "
    "The affected consolidated revenue for fiscal year 2024 differs from the amount in the statement."
)
MIXED_TAX_CONFLICT = "Embecta, with fiscal 2024 consolidated top line reduced to $20,132,000,000."
OBSERVATIONS = {
    2023: (11, 1158727, "19372000000"),
    2024: (7, 1157877, "20178000000"),
    2025: (3, 1157028, "21840000000"),
}


def lookup(
    monkeypatch: pytest.MonkeyPatch, year: int, *, conflict: bool = False, review_deductions: bool = False,
    mixed_tax: bool = False,
) -> tuple[bytes, dict[str, Any], dict[str, Any]]:
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    case_id = f"BDX-{year}"
    archive, baseline = evaluation_case(case_id, captures_path=BASELINE)
    if conflict:
        archive = append_synthetic_naming_passage(archive, REVENUE_CONFLICT)
    if mixed_tax:
        original_subject = "the Company&#8217;s former Diabetes Care business as a separate publicly traded company named Embecta."
        archive = alter_original_heading(
            archive, 1400076, original_subject, MIXED_TAX_CONFLICT.ljust(len(original_subject)),
        )

    def reply(_: str, stage: str, request: dict[str, Any]) -> str:
        if mixed_tax and stage == "notes-review-2024-3":
            saved_request = baseline["notes_interpretation"]["calls"][stage]["request"]
            decisions = json.loads(runner.replay_case(baseline, stage, saved_request))
            candidates = json.loads(request["messages"][1]["content"])["candidates"]
            decision, = (claim for claim in decisions["claims"] if any(
                MIXED_TAX_CONFLICT in source["text"] for source in candidates[claim["candidate"]]["sources"].values()
            ))
            decision.update(status="conflicting", reason="The tax passage also changes the reported consolidated amount.")
            return json.dumps(decisions)
        if not conflict or not stage.startswith("notes-review-"):
            result: str = runner.replay_case(baseline, stage, request)
            if review_deductions and stage == "notes-review-2023-2":
                decisions = json.loads(result)
                candidates = json.loads(request["messages"][1]["content"])["candidates"]
                for decision in decisions["claims"]:
                    if set(candidates[decision["candidate"]]["sources"]) == {"8:1607567", "8:1615791"}:
                        decision.update(
                            status="supported",
                            reason="Deductions reduce current revenue; unsatisfied obligations identify future revenue.",
                        )
                return json.dumps(decisions)
            return result
        candidates = json.loads(request["messages"][1]["content"])["candidates"]
        prior = {}
        for call in baseline["notes_interpretation"]["calls"].values():
            shown = json.loads(call["request"]["messages"][1]["content"])["candidates"]
            for claim in json.loads(call["reply"])["claims"]:
                candidate = shown[claim["candidate"]]
                prior[candidate["topic"], tuple(candidate["sources"])] = claim
        claims = []
        for key, candidate in candidates.items():
            if any(source["text"] == REVENUE_CONFLICT for source in candidate["sources"].values()):
                claims.append({"candidate": key, "status": "conflicting",
                               "reason": "The reported consolidated revenue differs after the restatement."})
            else:
                claims.append(prior[candidate["topic"], tuple(candidate["sources"])] | {"candidate": key})
        return json.dumps({"claims": claims})

    result = runner.run(
        archive, reply, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        note_discovery_cache=NoteDiscoveryCache(), planner_alias="frag-qwen25-15b-q4km",
        validate_primary_statement=True, match_fiscal_calendar_evidence=True, ground_period_absence=True,
        semantic_statement_review=False,
        scoped_interval_headers=True, match_tagged_fiscal_year_names=True,
    )[case_id]
    with ZipFile(BytesIO(archive)) as inputs:
        filing, = json.loads(inputs.read("manifest.json"))["sources"]
        original = inputs.read(filing["path"])
    return original, result, baseline


def disclosure_score(
    original: bytes, case: dict[str, Any], year: int,
) -> dict[str, Any]:
    scorer = importlib.import_module("score_annual_lookup_measurement")
    with ZipFile(EVALUATION / "custody.zip") as custody, ZipFile(BytesIO(custody.read("scorer/expected.zip"))) as expected:
        review = json.loads(expected.read("review.json"))
    question, = (item for item in review["expected"] if item["case_id"] == f"BDX-{year}")
    reference, = (item for item in review["reviews"] if item["accession"] == question["accession"])
    score: dict[str, Any] = scorer.score_case(original, case["original_sha256"], case, question, reference, [])
    return score


@pytest.mark.parametrize("year", [2023, 2024, 2025])
def test_bdx_revenue_lookup_excludes_an_independent_tax_expense(monkeypatch: pytest.MonkeyPatch, year: int) -> None:
    original, result, baseline = lookup(monkeypatch, year)
    fact = result["lookup"]["fact"]
    outcome = result["notes_interpretation"]["outcomes"][fact["fact_id"]]
    decision, = (item for item in outcome["decisions"] if item["sources"] == [TAX_EXPENSE])
    assert decision["status"] == "inapplicable"
    locator, = decision["locators"]
    tax = citation_text(original, result["original_sha256"], {
        "title": "Tax expense within discontinued operations", "locator": locator,
    })
    assert "foreign tax associated with" in tax and "Embecta." in tax
    assert result["lookup"]["original_cell"] == baseline["lookup"]["original_cell"]
    assert fact["reporting_period"] == {
        "kind": "annual", "fiscal_year": year, "start": f"{year - 1}-10-01", "end": f"{year}-09-30",
    }
    assert fact["locators"]["value"] == baseline["lookup"]["fact"]["locators"]["value"]
    value = fact["locators"]["value"]
    assert (value["cell"], value["character"], fact["normalized_amount"]) == OBSERVATIONS[year]
    assert result["notes_interpretation"]["calls"] == baseline["notes_interpretation"]["calls"]
    historical = json.loads(gzip.decompress(RECORDS.read_bytes()))[f"BDX-{year}"]
    if year == 2023:
        assert historical["lookup"]["answer"]["status"] == "evidence_unavailable"
        assert result["notes_interpretation"]["discovery"] == historical["notes_interpretation"]["discovery"]
    else:
        assert project_annual_lookup_replay(result, historical) == historical
    score = disclosure_score(original, result, year)
    assert score["exact_cell"] and score["exact_fiscal_year"]
    assert len(score["required_disclosure_citations"]) == 4
    assert all(score["required_disclosure_citations"].values())
    assert score["citations"] == score["reopened_citations"]
    policies = [
        ("8:1604126", "when the customer obtains control"),
        ("8:1607567", "underlying revenues are recognized"),
        ("8:1615791", "unsatisfied performance obligations"),
    ]
    for ref, wording in policies:
        located = next(locator for item in outcome["decisions"]
                       for key, locator in zip(item["sources"], item["locators"], strict=True) if key == ref)
        assert wording in citation_text(original, result["original_sha256"], {
            "title": "Annual revenue recognition and qualification", "locator": located,
        })
    if year == 2025:
        assert score["outcome"] == "evidence_gap"
        assert fact["applicable_notes_gap"] == (
            "The applicable revenue components do not establish a reconciliation to the consolidated total."
        )
    else:
        assert score["outcome"] == "supported_answer"


def test_bdx_revenue_lookup_keeps_a_consolidated_revenue_conflict(monkeypatch: pytest.MonkeyPatch) -> None:
    _, result, _ = lookup(monkeypatch, 2024, conflict=True)
    saved_replay = json.loads(gzip.decompress(RECORDS.read_bytes()))["synthetic-conflict"]
    assert project_annual_lookup_replay(result, saved_replay) == saved_replay
    answer = result["lookup"]["answer"]
    assert answer["status"] == "evidence_unavailable"
    assert "The reported consolidated revenue differs after the restatement." in answer["message"]
    assert any(isinstance(excerpt, str) and REVENUE_CONFLICT in excerpt
               for excerpt in result["citation_excerpts"].values())


def test_bdx_revenue_lookup_with_a_reviewed_deduction_policy(monkeypatch: pytest.MonkeyPatch) -> None:
    original, result, _ = lookup(monkeypatch, 2023, review_deductions=True)
    saved_replay = json.loads(gzip.decompress(RECORDS.read_bytes()))["authored-deduction-review"]
    assert project_annual_lookup_replay(result, saved_replay) == saved_replay
    assert disclosure_score(original, result, 2023)["outcome"] == "supported_answer"


def test_bdx_tax_passage_with_applicable_conflict_still_withholds(monkeypatch: pytest.MonkeyPatch) -> None:
    _, result, _ = lookup(monkeypatch, 2024, mixed_tax=True)
    answer = result["lookup"]["answer"]
    assert answer["status"] == "evidence_unavailable"
    assert "The tax passage also changes the reported consolidated amount." in answer["message"]
    assert any(isinstance(excerpt, str) and MIXED_TAX_CONFLICT in excerpt
               for excerpt in result["citation_excerpts"].values())
    saved_replay = json.loads(gzip.decompress(RECORDS.read_bytes()))["mixed-tax-conflict"]
    assert project_annual_lookup_replay(result, saved_replay) == saved_replay
