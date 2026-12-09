"""Exercise the Align and Xylem issuer naming review through annual revenue lookup."""

import gzip
from hashlib import sha256
from io import BytesIO
import json
from zipfile import ZipFile

import pytest

from frag.citations import citation_text
from test_issuer_naming_review import BASELINE, replay_review
from test_model_periods import EVALUATION, evaluation_case


REVIEW = EVALUATION / "align-xylem-naming-review"
EXPECTED_CELLS = {
    "ALGN": (27, 4, {
        2024: (4, 999959, "3,999,012"),
        2023: (8, 1000864, "3,862,260"),
        2022: (12, 1001769, "3,734,635"),
    }),
    "XYL": (37, 5, {
        2024: (2, 1676445, "8,562"),
        2023: (5, 1677202, "7,364"),
        2022: (8, 1677846, "5,522"),
    }),
}
REVIEWED_PASSAGES = {
    "ALGN": {
        141875: "For the fiscal year ended December 31, 2024",
        381141: "ToothFairy’s 2024 fiscal year, which ended June 30th",
        616936: "fiscal 2024 compared to fiscal 2023 is presented under Results of Operations",
        653530: "Results of Operations",
        659790: "year ended December 31, 2024, 2023 and 2022",
        705900: "Total net revenues increased by $137 million in 2024 as compared to 2023",
        1671533: "we recognized $3,999.0 million and $3,862.3 million of net revenues",
    },
    "XYL": {
        336149: "For the fiscal year ended December 31, 2024",
        928259: "Total backlog was $5,070 million at December 31, 2024",
        2172806: "on an unaudited pro forma basis",
        3546741: "As of December 31, 2024 and 2023",
        3724523: "expected to be completed during fiscal year 2025",
    },
}
REJECTED_DATE_LOCATORS = {"ALGN": 659790, "XYL": 928259}
SYNTHETIC_ASSIGNMENT = "Fiscal year 2024 ended on December 31, 2024."


@pytest.mark.parametrize("ticker", EXPECTED_CELLS)
def test_reviewed_naming_passages_reopen(ticker: str) -> None:
    archive, _ = evaluation_case(f"{ticker}-2024", captures_path=BASELINE)
    with ZipFile(BytesIO(archive)) as inputs:
        source, = json.loads(inputs.read("manifest.json"))["sources"]
        original = inputs.read(source["path"])
    digest = sha256(original).hexdigest()
    for character, text in REVIEWED_PASSAGES[ticker].items():
        excerpt = citation_text(original, digest, {
            "title": "Reviewed issuer naming evidence", "original_element": True,
            "locator": {"line": 8, "character": character},
        })
        assert text in excerpt


@pytest.mark.parametrize("ticker", EXPECTED_CELLS)
@pytest.mark.parametrize("year", (2022, 2023, 2024))
def test_original_lookup_preserves_dated_revenue_and_withholds_unsupported_year_names(
    monkeypatch: pytest.MonkeyPatch, ticker: str, year: int,
) -> None:
    result, baseline, stages = replay_review(monkeypatch, f"{ticker}-{year}")
    assert result == baseline
    answer = result["lookup"]["answer"]
    assert answer["reason"] == "unverified"
    assert result["selection_stop"] == "extraction_gap"
    assert "did not establish a unique fiscal-year name" in answer["message"]
    assert result["lookup"]["fact"] is None
    assert not any(stage.startswith(("money-", "notes-")) for stage in stages)

    table, row, cells = EXPECTED_CELLS[ticker]
    dated = answer["dated_observations"]
    assert len(dated) == 3
    for index, (observation, interval_year) in enumerate(zip(dated, cells, strict=True), 1):
        cell, character, amount = cells[interval_year]
        start, end = f"{interval_year}-01-01", f"{interval_year}-12-31"
        assert (observation["start"], observation["end"]) == (start, end)
        assert observation["value"]["table"] == table
        assert observation["value"]["row"] == row
        assert observation["value"]["cell"] == cell
        assert observation["value"]["character"] == character
        assert observation["raw_amount"] == amount
        assert "fiscal_year" not in observation
        assert "No directly cited issuer name" in observation["gap"]
        excerpt = result["citation_excerpts"][f"dated-revenue-{index}"]
        assert all(text in excerpt for text in (start, end, amount, "Year Ended December 31"))
    assert any(
        claim.get("source", {}).get("start", {}).get("character") == REJECTED_DATE_LOCATORS[ticker]
        and "does not explicitly assign the name" in claim["reason"]
        for claim in result["period_interpretation"]["rejected_naming_nominations"]
    )


def test_explicit_synthetic_assignment_reopens_its_name_and_reaches_monetary_review(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result, _, stages = replay_review(monkeypatch, "ALGN-2024", SYNTHETIC_ASSIGNMENT)
    expected = json.loads(gzip.decompress((REVIEW / "synthetic-assignment.json.gz").read_bytes()))
    assert result == expected
    current = result["period_interpretation"]["dated_observations"][0]
    assert current["fiscal_year"] == 2024
    assert (current["start"], current["end"], current["raw_amount"]) == (
        "2024-01-01", "2024-12-31", "3,999,012",
    )
    assert any(
        SYNTHETIC_ASSIGNMENT in excerpt
        for name, excerpt in result["citation_excerpts"].items()
        if name.startswith("fiscal-year-name-")
    )
    assert any(stage.startswith("money-") for stage in stages)
    assert not any(stage.startswith("notes-") for stage in stages)
    assert result["lookup"]["answer"]["reason"] == "unverified"
