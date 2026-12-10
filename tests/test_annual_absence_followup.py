"""Reopen the annual statement inventory for the FY2021 absence review."""

import gzip
from io import BytesIO
import json
from zipfile import ZipFile

import pytest

from frag.citations import citation_text
from test_issuer_naming_review import BASELINE, EXPECTED_CELLS, ISSUE_152, replay_review
from test_model_periods import EVALUATION, evaluation_case


CONTROL_RECORDS = EVALUATION / "named-inventory-recheck/inventory-controls.json.gz"
REVIEWED_STATEMENTS = {
    "ABBV": (1518507, "Consolidated Statements of Earnings", (1519573, 1519816, 1520059)),
    "CDW": (1006366, "CONSOLIDATED STATEMENTS OF OPERATIONS", (1007732, 1008041, 1008350)),
}
ORIGINAL_GAPS = {
    "ABBV": "No directly cited issuer name or matching fiscal calendar",
    "CDW": "The issuer policy gives a December 31 close without defining a fiscal-year name.",
}
INVENTORY_CONTROLS = {
    "complete": ((2022, 2022), (2023, 2023), (2024, 2024)),
    "incomplete": ((2022, 2022), (2024, 2024)),
    "conflicting": ((2022, 2022), (2023, 2023), (2024, 2024), (2025, 2024)),
}


def naming_passage(control: str) -> str:
    return " ".join(f"Fiscal year {name} ended on December 31, {close}."
                    for name, close in INVENTORY_CONTROLS[control])


@pytest.mark.parametrize("ticker", ["ABBV", "CDW"])
@pytest.mark.parametrize("captures_path", [BASELINE, ISSUE_152], ids=["issue141", "issue152"])
def test_fy2021_lookup_needs_names_for_all_original_periods(
    monkeypatch: pytest.MonkeyPatch, ticker: str, captures_path: str,
) -> None:
    case_id = f"{ticker}-2021"
    result, prior, stages = replay_review(monkeypatch, case_id, captures_path=captures_path)
    assert result == prior
    assert all(isinstance(excerpt, str) for excerpt in result["citation_excerpts"].values())
    assert result["statement_periods"] is None
    assert result["selection_stop"] == "extraction_gap"
    assert result["lookup"]["fact"] is None
    assert result["lookup"]["plan"] is None
    assert not any(stage.startswith(("money-", "notes-")) for stage in stages)
    answer = result["lookup"]["answer"]
    assert answer["reason"] == "unverified"
    assert "complete, unambiguous inventory of named annual periods" in answer["message"]

    archive, _ = evaluation_case(case_id, captures_path=captures_path)
    with ZipFile(BytesIO(archive)) as inputs:
        source, = json.loads(inputs.read("manifest.json"))["sources"]
        original = inputs.read(source["path"])
    heading, title, period_headers = REVIEWED_STATEMENTS[ticker]
    assert title in citation_text(original, result["original_sha256"], {
        "title": "Consolidated statement heading", "locator": {"line": 8, "character": heading},
        "original_element": True,
    })

    table, row, *cells = EXPECTED_CELLS[ticker]
    for index, (observation, (cell, amount), header) in enumerate(
        zip(answer["dated_observations"], cells, period_headers, strict=True), 1,
    ):
        year = 2025 - index
        value = observation["value"]
        assert (value["table"], value["row"], value["cell"]) == (table, row, cell)
        assert observation["annual_sources"][-1]["character"] == header
        assert observation["fiscal_year_claims"] == []
        assert "fiscal_year" not in observation
        assert ORIGINAL_GAPS[ticker] in observation["gap"]
        excerpt = result["citation_excerpts"][f"dated-revenue-{index}"]
        assert all(text in excerpt.splitlines() for text in (
            str(year), f"{year}-01-01", f"{year}-12-31", amount,
        ))


@pytest.mark.parametrize(("case_id", "years"), [
    ("AVT-2022", {"2023", "2024", "2025"}),
    ("SFM-2021", {"2022", "2023", "2024"}),
])
@pytest.mark.parametrize("captures_path", [BASELINE, ISSUE_152], ids=["issue141", "issue152"])
def test_grounded_absence_controls_preserve_reopened_inventory(
    monkeypatch: pytest.MonkeyPatch, case_id: str, years: set[str], captures_path: str,
) -> None:
    result, prior, _ = replay_review(monkeypatch, case_id, captures_path=captures_path)
    assert result == prior
    assert result["lookup"]["answer"]["reason"] == "absent"
    assert set(result["statement_periods"]["period_headers"]) == years
    assert set(result["statement_periods"]["fiscal_year_sources"]) == years
    citations = result["citation_excerpts"]
    assert "statement-periods" in citations
    assert all(isinstance(excerpt, str) for excerpt in citations.values())


@pytest.mark.parametrize("control", INVENTORY_CONTROLS)
def test_fy2021_absence_requires_complete_unambiguous_naming(
    monkeypatch: pytest.MonkeyPatch, control: str,
) -> None:
    result, _, stages = replay_review(monkeypatch, "CDW-2021", naming_passage(control))
    saved = json.loads(gzip.decompress(CONTROL_RECORDS.read_bytes()))
    assert result == saved[control]
    assert result["lookup"]["plan"] is None
    assert not any(stage.startswith(("money-", "notes-")) for stage in stages)
    answer = result["lookup"]["answer"]
    citations = result["citation_excerpts"]
    assert all(isinstance(excerpt, str) for excerpt in citations.values())
    if control == "complete":
        assert answer["reason"] == "absent"
        assert set(result["statement_periods"]["period_headers"]) == {"2022", "2023", "2024"}
        assert "CONSOLIDATED STATEMENTS OF OPERATIONS" in citations["statement-periods"]
        assert {citation["title"] for citation in answer["citations"] if citation["id"].startswith(
            "fiscal-year-name-",
        )} == {f"Issuer naming evidence for FY{year}" for year in (2022, 2023, 2024)}
        return

    assert answer["reason"] == "unverified"
    assert result["statement_periods"] is None
    assert {"dated-revenue-1", "dated-revenue-2", "dated-revenue-3"} <= citations.keys()
    if control == "incomplete":
        assert ORIGINAL_GAPS["CDW"] in answer["message"]
        assert [item.get("fiscal_year") for item in answer["dated_observations"]] == [2024, None, 2022]
    else:
        assert "Direct filing sources disagree on the fiscal-year name." in answer["message"]
        assert [item.get("fiscal_year") for item in answer["dated_observations"]] == [None, 2023, 2022]
