"""Reopen the #152 originals and exercise the issuer scope of a fiscal-year name."""

import gzip
import importlib
from io import BytesIO
import json
from pathlib import Path
import re
from typing import Any
from zipfile import ZipFile

import pytest

from frag.annual_note_claims import NoteDiscoveryCache
from frag.citations import citation_text
from test_align_xylem_naming import EXPECTED_CELLS
from test_issuer_naming_review import append_synthetic_naming_passage
from test_model_periods import EVALUATION, evaluation_case


BASELINE = "remaining-evidence/captures.zip"
REVIEW = EVALUATION / "align-xylem-naming-followup"
CONTROLS = {
    "issuer_assignment": "Our fiscal year 2024 ended on December 31, 2024.",
    "transaction_date": "The acquisition closed on December 31, 2024, during fiscal year 2024.",
    "acquired_company": "The acquired company's fiscal year 2024 ended on December 31, 2024.",
    "acquired_company_trailing_scope": "Fiscal year 2024 ended on December 31, 2024 for the acquired company.",
    "acquired_company_governing_sentence": (
        "The following fiscal year dates apply only to the acquired company. Fiscal year 2024 ended on December 31, 2024."
    ),
    "acquired_company_parenthetical": (
        "The acquired company presents its results for the fiscal years ended December 31, 2024 (fiscal year 2024) "
        "and December 31, 2023 (fiscal year 2023)."
    ),
    "acquired_company_ordered": (
        "For the acquired company, fiscal 2024 and 2023 were years ending on December 31, 2024 and December 31, 2023, respectively."
    ),
    "issuer_parenthetical": (
        "The fiscal years ended December 31, 2024 (fiscal year 2024) and December 31, 2023 (fiscal year 2023)."
    ),
    "issuer_ordered": (
        "Fiscal 2024, fiscal 2023 and fiscal 2022 were 52-week years ending on "
        "December 31, 2024, December 31, 2023 and December 31, 2022, respectively."
    ),
    "issuer_second_sentence": (
        "The statements include controlled subsidiaries. Our fiscal year 2024 ended on December 31, 2024."
    ),
    "issuer_explicit_scope": (
        "The following fiscal year dates apply only to the acquired company. "
        "Our fiscal year 2024 ended on December 31, 2024."
    ),
}


def replay(
    monkeypatch: pytest.MonkeyPatch, case_id: str, synthetic_passage: str = "",
) -> tuple[dict[str, Any], dict[str, Any]]:
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive, retained = evaluation_case(case_id, captures_path=BASELINE)
    if synthetic_passage:
        archive = append_synthetic_naming_passage(archive, synthetic_passage)

    def reply(_: str, stage: str, request: dict[str, Any]) -> str:
        if synthetic_passage and stage.startswith("period-names-"):
            excerpts = json.loads(request["messages"][1]["content"])
            claims = [ref for ref, excerpt in excerpts.items()
                      if synthetic_passage.endswith(excerpt["text"]) and ["2024-12-31", 2024] in excerpt["pairs"]]
            return json.dumps({"claims": claims})
        if synthetic_passage and stage.startswith("period-confirm-"):
            evidence = json.loads(request["messages"][1]["content"])
            year = evidence["specified_fiscal_year"]
            printed = re.search(rf"\bfiscal(?: year)? {year}\b", evidence["excerpt"], re.I)
            assert printed is not None
            return json.dumps({"claims": [{"role": "period_end", "name": printed[0]}]}, separators=(",", ":"))
        if synthetic_passage and stage.startswith("money-"):
            return '{"claims":[]}'
        return str(runner.replay_case(retained, stage, request))

    result = runner.run(
        archive, reply, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        note_discovery_cache=NoteDiscoveryCache(), planner_alias="frag-qwen25-15b-q4km",
        validate_primary_statement=True, match_fiscal_calendar_evidence=True, ground_period_absence=True,
        semantic_statement_review=False,
        scoped_interval_headers=True, match_tagged_fiscal_year_names=True,
    )[case_id]
    return result, retained


def test_align_comparison_reopens_the_original_dated_totals() -> None:
    archive, _ = evaluation_case("ALGN-2024", captures_path=BASELINE)
    with ZipFile(BytesIO(archive)) as inputs:
        source, = json.loads(inputs.read("manifest.json"))["sources"]
        original = inputs.read(source["path"])
    digest = source["file_sha256"]["original.htm"]
    comparison = citation_text(original, digest, {
        "title": "Align fiscal comparison", "original_element": True,
        "locator": {"line": 8, "character": 616936},
    })
    assert "fiscal 2024 compared to fiscal 2023 is presented under Results of Operations" in comparison
    for cell, position, amount in [(4, 689574, "3,999.0"), (8, 690382, "3,862.3"), (23, 693468, "3,734.6")]:
        excerpt = citation_text(original, digest, {
            "title": "Align comparative net revenues",
            "context_locators": {"row_label": {"table": 12, "row": 10, "cell": 1, "line": 8, "character": 688974}},
            "locator": {"table": 12, "row": 10, "cell": cell, "line": 8, "character": position},
        })
        assert f"Total net revenues\n{amount}" in excerpt


@pytest.mark.parametrize("ticker", EXPECTED_CELLS)
@pytest.mark.parametrize("year", (2022, 2023, 2024))
def test_original_lookup_reopens_cells_without_assigning_names(
    monkeypatch: pytest.MonkeyPatch, ticker: str, year: int,
) -> None:
    result, retained = replay(monkeypatch, f"{ticker}-{year}")
    assert result == retained
    answer = result["lookup"]["answer"]
    assert result["selection_stop"] == "extraction_gap"
    assert result["lookup"]["fact"] is None
    assert answer["reason"] == "unverified"
    assert "did not establish a unique fiscal-year name" in answer["message"]
    table, row, cells = EXPECTED_CELLS[ticker]
    for index, (observation, interval_year) in enumerate(zip(answer["dated_observations"], cells, strict=True), 1):
        cell, character, amount = cells[interval_year]
        start, end = f"{interval_year}-01-01", f"{interval_year}-12-31"
        assert (observation["start"], observation["end"]) == (start, end)
        assert (observation["value"]["table"], observation["value"]["row"],
                observation["value"]["cell"], observation["value"]["character"]) == (table, row, cell, character)
        assert "fiscal_year" not in observation
        assert "directly cited issuer name" in observation["gap"]
        excerpt = result["citation_excerpts"][f"dated-revenue-{index}"]
        assert all(text in excerpt for text in (start, end, amount, "Year Ended December 31"))
    assert not any(stage.startswith("money-") for stage in result["period_interpretation"]["calls"])
    assert result["notes_interpretation"] is None


@pytest.mark.parametrize("control", CONTROLS)
def test_lookup_requires_issuer_scope_for_the_exact_interval(monkeypatch: pytest.MonkeyPatch, control: str) -> None:
    passage = CONTROLS[control]
    result, _ = replay(monkeypatch, "XYL-2024", passage)
    interpretation = result["period_interpretation"]
    observation = interpretation["dated_observations"][0]
    assert (observation["start"], observation["end"], observation["raw_amount"]) == (
        "2024-01-01", "2024-12-31", "8,562",
    )
    assert result["lookup"]["fact"] is None
    assert result["notes_interpretation"] is None
    monetary_review = any(stage.startswith("money-") for stage in interpretation["calls"])
    if control.startswith("issuer_"):
        assert observation["fiscal_year"] == 2024
        assert monetary_review
        assert any(passage in text for key, text in result["citation_excerpts"].items()
                   if key.startswith("fiscal-year-name-"))
    else:
        assert "fiscal_year" not in observation
        assert "directly cited issuer name" in observation["gap"]
        assert not monetary_review
        calls = interpretation["calls"]
        assert any(
            passage.endswith(candidate["text"])
            for stage, entry in calls.items() if stage.startswith("period-names-")
            for ref, candidate in json.loads(entry["request"]["messages"][1]["content"]).items()
            if ref in json.loads(entry["reply"])["claims"]
        )
        if control == "acquired_company_governing_sentence":
            assert any(item["reason"] == "The preceding fiscal period scope applies to a different entity."
                       for item in interpretation["rejected_naming_nominations"])
    expected = json.loads(gzip.decompress((REVIEW / "synthetic-controls.json.gz").read_bytes()))
    assert result == expected[control]
