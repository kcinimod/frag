"""Review original Jacobs consolidation and revenue scope through the annual lookup."""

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
from test_model_periods import EVALUATION, alter_original_heading, evaluation_case


BASELINE = "remaining-evidence/captures.zip"
RECORDS = EVALUATION / "jacobs-revenue-scope-review/focused-lookups.json.gz"
CONSOLIDATION = "8:1820967"
DEBT_EXCHANGE = "8:2426759"
MIXED_DEBT_TEXT = "of FY2025 consolidated revenues must be excluded from the statement."
REVIEWED = {
    "8:1824186": ("supported", "SpinCo results are presented as discontinued operations for all periods."),
    "8:3081765": ("supported", "Note 14 identifies the presentation of the separately reported discontinued results."),
    "8:3086538": ("supported", "This heading identifies the separate discontinued operations presentation."),
    "8:3086815": ("supported", "The table reports discontinued operations separately from the selected revenue."),
    "8:3117069": ("supported", "The footnote explains the change in separate discontinued results after divestiture."),
    "8:1937963": ("inapplicable", "Changes to remaining performance obligations concern future work."),
    "8:3251438": ("supported", "Segment disclosures exclude SpinCo in all periods following the separation."),
}
OBSERVATIONS = {
    2023: ("2022-10-01", "2023-09-29", 11, 1435493, "10851420000"),
    2024: ("2023-09-30", "2024-09-27", 7, 1434588, "11500941000"),
    2025: ("2024-09-28", "2025-09-26", 3, 1433683, "12029783000"),
}
DISCONTINUED = {
    2023: (6, 3088924, 11, 3091500, "September 29, 2023", "5,500,994"),
    2024: (4, 3088607, 7, 3090594, "September 27, 2024", "5,472,979"),
    2025: (2, 3088290, 3, 3089687, "September 26, 2025", "(3,200)"),
}


def lookup(
    monkeypatch: pytest.MonkeyPatch, year: int, *, conflict: bool = False,
) -> tuple[bytes, dict[str, Any], dict[str, Any]]:
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    case_id = f"J-{year}"
    archive, baseline = evaluation_case(case_id, captures_path=BASELINE)
    if conflict:
        financing_measure = "in discounts and expenses were recognized as Loss on extinguishment of debt."
        archive = alter_original_heading(archive, 2428522, financing_measure,
                                         MIXED_DEBT_TEXT.ljust(len(financing_measure)))
    recorded = {}
    for call in baseline["notes_interpretation"]["calls"].values():
        candidates = json.loads(call["request"]["messages"][1]["content"])["candidates"]
        for claim in json.loads(call["reply"])["claims"]:
            candidate = candidates[claim["candidate"]]
            recorded[candidate["topic"], tuple(candidate["sources"])] = claim

    def reply(_: str, stage: str, request: dict[str, Any]) -> str:
        if not stage.startswith("notes-"):
            return str(runner.replay_case(baseline, stage, request))
        candidates = json.loads(request["messages"][1]["content"])["candidates"]
        decisions = []
        for key, candidate in candidates.items():
            refs = tuple(candidate["sources"])
            if candidate["topic"] == "consolidation" and CONSOLIDATION in refs:
                status, reason = "supported", "Original basis includes Jacobs and controlled entities and eliminates intercompany amounts."
            elif refs[-1] in REVIEWED:
                status, reason = REVIEWED[refs[-1]]
            elif candidate["topic"] == "revenue_recognition" and "8:1827996" in refs:
                status, reason = "supported", "The annual policy recognizes contract revenue over time as control transfers."
            elif candidate["topic"] == "revenue_recognition" and "8:1835480" in refs:
                status, reason = "supported", "The annual policy limits recognition of claims and contingent consideration."
            elif conflict and refs == (DEBT_EXCHANGE,):
                assert MIXED_DEBT_TEXT in candidate["sources"][DEBT_EXCHANGE]["text"]
                status, reason = "conflicting", "This debt note also contradicts the FY2025 consolidated revenue amount."
            else:
                added_context = {"8:1827450", "8:1908735"}
                matches = [
                    claim for (topic, original_refs), claim in recorded.items()
                    if topic == candidate["topic"] and set(refs) - added_context <= set(original_refs)
                ]
                assert len(matches) == 1, (candidate["topic"], refs)
                prior, = matches
                status, reason = prior["status"], prior["reason"]
            decisions.append({"candidate": key, "status": status, "reason": reason})
        return json.dumps({"claims": decisions})

    result = runner.run(
        archive, reply, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        note_discovery_cache=NoteDiscoveryCache(), planner_alias="frag-qwen25-15b-q4km",
        validate_primary_statement=True, match_fiscal_calendar_evidence=True, ground_period_absence=True,
        semantic_statement_review=False,
        scoped_interval_headers=True, match_tagged_fiscal_year_names=True,
    )[case_id]
    with ZipFile(BytesIO(archive)) as inputs:
        source, = json.loads(inputs.read("manifest.json"))["sources"]
        original = inputs.read(source["path"])
    return original, result, baseline


def score_lookup(original: bytes, result: dict[str, Any], year: int) -> dict[str, Any]:
    scorer = importlib.import_module("score_annual_lookup_measurement")
    with ZipFile(EVALUATION / "custody.zip") as custody, ZipFile(BytesIO(custody.read("scorer/expected.zip"))) as expected:
        review = json.loads(expected.read("review.json"))
    question, = (item for item in review["expected"] if item["case_id"] == f"J-{year}")
    reference, = (item for item in review["reviews"] if item["accession"] == question["accession"])
    score: dict[str, Any] = scorer.score_case(original, result["original_sha256"], result, question, reference, [])
    return score


@pytest.mark.parametrize("year", OBSERVATIONS)
def test_jacobs_lookup_reopens_consolidation_and_discontinued_scope(
    monkeypatch: pytest.MonkeyPatch, year: int,
) -> None:
    original, result, baseline = lookup(monkeypatch, year)
    fact = result["lookup"]["fact"]
    ledger = result["notes_interpretation"]["outcomes"][fact["fact_id"]]
    assert any(item["status"] == "supported" and CONSOLIDATION in item["sources"]
               for item in ledger["decisions"])
    assert not ledger["gaps"]
    assert fact["status"] == "verified"
    assert result["lookup"]["original_cell"] == baseline["lookup"]["original_cell"]
    start, end, cell, coordinate, amount = OBSERVATIONS[year]
    assert fact["reporting_period"] == {"kind": "annual", "fiscal_year": year, "start": start, "end": end}
    assert (fact["locators"]["value"]["cell"], fact["locators"]["value"]["character"]) == (cell, coordinate)
    assert fact["normalized_amount"] == amount
    assert result["lookup"]["answer"]["status"] == "answered"
    score = score_lookup(original, result, year)
    assert score["outcome"] == "supported_answer"
    assert len(score["required_disclosure_citations"]) == 4
    assert all(score["required_disclosure_citations"].values())
    assert score["citations"] == score["reopened_citations"]

    for ref in ("8:1824186", "8:3081765", "8:3086538", "8:3086815", "8:3117069", "8:3251438"):
        decision, = (item for item in ledger["decisions"] if item["sources"][-1] == ref)
        assert decision["status"] == "supported"
        assert result["citation_excerpts"][f"disclosure-{ref.replace(':', '-')}"]
    obligations, = (item for item in ledger["decisions"] if item["sources"] == ["8:1937963"])
    assert obligations["status"] == "inapplicable"
    debt, = (item for item in ledger["decisions"] if item["sources"] == [DEBT_EXCHANGE])
    assert debt["status"] == "inapplicable"
    debt_excerpt = citation_text(original, result["original_sha256"], {
        "title": "Equity-for-debt financing loss", "locator": debt["locators"][0],
    })
    assert "aggregate principal amount of debt was immediately extinguished" in debt_excerpt
    assert "recognized as Loss on extinguishment of debt" in debt_excerpt

    heading_cell, heading_character, value_cell, value_character, close, printed_amount = DISCONTINUED[year]
    discontinued_revenue = citation_text(original, result["original_sha256"], {
        "title": "Note 14 separately reported discontinued revenue",
        "context_locators": {
            "lead_in": {"line": 8, "character": 3086815},
            "annual_header": {"table": 110, "row": 3, "cell": heading_cell, "line": 8, "character": heading_character},
            "row_label": {"table": 110, "row": 4, "cell": 1, "line": 8, "character": 3089185},
        },
        "locator": {"table": 110, "row": 4, "cell": value_cell, "line": 8, "character": value_character},
    })
    assert "earnings from discontinued operations, net of tax (in thousands)" in discontinued_revenue
    assert f"{close}\nRevenues\n{printed_amount}" in discontinued_revenue
    saved_replay = json.loads(gzip.decompress(RECORDS.read_bytes()))[f"J-{year}"]
    assert project_annual_lookup_replay(result, saved_replay) == saved_replay


def test_jacobs_debt_paragraph_with_conflicting_revenue_still_withholds(monkeypatch: pytest.MonkeyPatch) -> None:
    _, result, _ = lookup(monkeypatch, 2025, conflict=True)
    answer = result["lookup"]["answer"]
    assert answer["status"] == "evidence_unavailable"
    assert "contradicts the FY2025 consolidated revenue amount" in answer["message"]
    assert any(MIXED_DEBT_TEXT in excerpt for excerpt in result["citation_excerpts"].values())
    saved_replay = json.loads(gzip.decompress(RECORDS.read_bytes()))["synthetic-mixed-debt-conflict"]
    assert project_annual_lookup_replay(result, saved_replay) == saved_replay
