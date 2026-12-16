"""Verify that Avnet's rounded original disclosures do not complete an exact breakdown."""

from decimal import Decimal, ROUND_HALF_UP
import gzip
import importlib
from io import BytesIO
import json
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import pytest

from frag.filing_claims import project_annual_lookup_replay
from frag.citations import citation_lines
from frag.income_html import Cell, table_grid
from frag.revenue_selection import FilingInventory, filing_inventory
from test_issuer_naming_review import BASELINE, replay_review
from test_model_periods import EVALUATION, evaluation_case


CONTROL_RECORD = EVALUATION / "avnet-revenue-breakdown-review/rounded-control.json.gz"
PERIODS = {
    2023: ("2022-07-03", "2023-07-01", 15537, "26,536,881", "26,536.9"),
    2024: ("2023-07-02", "2024-06-29", 14540, "23,757,129", "23,757.1"),
    2025: ("2024-06-30", "2025-06-28", 13541, "22,200,754", "22,200.8"),
}
SEGMENTS = {
    2023: ("24,802.6", "1,734.3"),
    2024: ("22,160.0", "1,597.1"),
    2025: ("20,755.0", "1,445.8"),
}
REGIONS = {
    2023: ("6,807.7", "9,229.4", "10,499.8"),
    2024: ("5,919.2", "8,395.0", "9,442.9"),
    2025: ("5,300.0", "6,409.6", "10,491.2"),
}
COUNTRY_TOTALS = {
    2023: ("20,191.7", "6,345.2"),
    2024: ("18,231.2", "5,525.9"),
    2025: ("17,184.4", "5,016.4"),
}
SEGMENT_AXES = ("srt:ConsolidationItemsAxis", "us-gaap:StatementBusinessSegmentsAxis")
GEOGRAPHIC_AXIS = ("srt:StatementGeographicalAxis",)
SEGMENT_CONTROL = ("72:14572", "72:21248", "72:25321", "72:29762")
POLICY_CONTROLS = (
    ("consolidation", ("48:1940",), "The policy establishes the consolidated scope."),
    ("revenue_recognition", ("51:3009", "51:4275", "51:5680", "52:1405"),
     "The note describes the transfer of control and recognition timing."),
    ("revenue_qualification", ("51:3009", "51:5680"), "The note establishes principal and agent treatment."),
)
EXACT_TOTAL_GAP = "The note total's amount or currency disagrees with the revenue observation."


def decimal(value: str) -> Decimal:
    return Decimal(value.replace(",", ""))


def original_from_archive(archive: bytes) -> bytes:
    with ZipFile(BytesIO(archive)) as custody:
        source, = json.loads(custody.read("manifest.json"))["sources"]
        return custody.read(source["path"])


def reopen(inventory: FilingInventory, locator: dict[str, int], expected: str) -> None:
    excerpt = citation_lines(inventory.lines, inventory.original_sha256, {
        "title": "Avnet original evidence", "locator": locator, "original_element": True,
    })
    assert expected in excerpt.splitlines()


def check_tagged_sales(
    inventory: FilingInventory, cell: Cell, *, amount: str, start: str, end: str,
    scale: str, decimals: str, axes: tuple[str, ...],
) -> None:
    assert cell.text == amount
    assert cell.original_number is not None
    reopen(inventory, cell.locator() | {"cell": cell.original_number}, amount)
    tag, = cell.inline_facts
    unit, = inventory.document.unit_measures[tag.attrs["unitref"] or ""]
    assert unit.text == "iso4217:USD"
    assert tag.attrs["name"] == "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax"
    assert (tag.attrs["scale"], tag.attrs["decimals"]) == (scale, decimals)
    assert tag.text == amount
    context, = inventory.document.contexts[tag.attrs["contextref"] or ""]
    assert context.fields["xbrli:identifier"].text == "0000008858"
    assert (context.fields["xbrli:startdate"].text, context.fields["xbrli:enddate"].text) == (start, end)
    assert tuple(axis for axis, _ in context.dimensions) == axes


@pytest.fixture(scope="module")
def avnet_original() -> FilingInventory:
    archive, _ = evaluation_case("AVT-2025", captures_path=BASELINE)
    return filing_inventory(original_from_archive(archive))


@pytest.mark.parametrize("year", PERIODS)
def test_original_segment_and_geographic_sales_only_reconcile_at_rounded_precision(
    avnet_original: FilingInventory, year: int,
) -> None:
    start, end, exact_character, exact, rounded = PERIODS[year]
    tables = {table.number: table_grid(table) for table in avnet_original.document.visible_tables
              if table.number in {43, 80, 81}}
    exact_cell, = (entry.cell for row in tables[43] for entry in row.cells
                   if entry.cell.locator() == {"line": 44, "character": exact_character})
    check_tagged_sales(avnet_original, exact_cell, amount=exact, start=start, end=end,
                       scale="3", decimals="-3", axes=())
    assert decimal(exact).scaleb(-3).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP) == decimal(rounded)
    assert decimal(exact).scaleb(-3) != decimal(rounded)

    reopen(avnet_original, {"line": 71, "character": 2414}, "16. Segment information")
    reopen(avnet_original, {"line": 73, "character": 4118}, "Sales by country are as follows:")
    column = 2025 - year
    for table, rows, amounts, axes in (
        (80, (7, 8, 9), (*SEGMENTS[year], rounded), SEGMENT_AXES),
        (80, (45, 46, 47, 48), (*REGIONS[year], rounded), GEOGRAPHIC_AXIS),
        (81, (13, 14, 15), (*COUNTRY_TOTALS[year], rounded), GEOGRAPHIC_AXIS),
    ):
        for row, amount in zip(rows, amounts, strict=True):
            tagged_cells = [entry.cell for entry in tables[table][row - 1].cells if entry.cell.inline_facts]
            check_tagged_sales(avnet_original, tagged_cells[column], amount=amount, start=start, end=end,
                               scale="6", decimals="-5", axes=() if row == rows[-1] else axes)
        assert sum(decimal(amount) for amount in amounts[:-1]) == decimal(rounded)


@pytest.mark.parametrize("year", [2022, *PERIODS])
def test_avnet_lookup_retains_the_frozen_disclosure_coverage(
    monkeypatch: pytest.MonkeyPatch, year: int,
) -> None:
    case_id = f"AVT-{year}"
    result, prior, _ = replay_review(monkeypatch, case_id)
    if year in (2023, 2024):
        # The frozen run reused FY2025's discovery. This standalone replay opens it.
        assert prior["notes_interpretation"]["discovery"]["reused"] is True
        assert result["notes_interpretation"]["discovery"]["reused"] is False
        prior["notes_interpretation"]["discovery"]["reused"] = False
    assert project_annual_lookup_replay(result, prior) == prior
    with ZipFile(EVALUATION / BASELINE) as captures:
        score = json.loads(gzip.decompress(captures.read("score.json.gz")))["cases"]["candidate"][case_id]
    assert score["citations"] == score["reopened_citations"] == len(result["citation_excerpts"])
    assert all(isinstance(excerpt, str) for excerpt in result["citation_excerpts"].values())
    answer = result["lookup"]["answer"]
    if year == 2022:
        assert answer["reason"] == "absent"
        assert score["outcome"] == "grounded_abstention"
        assert "statement-periods" in result["citation_excerpts"]
        return
    assert score["required_disclosure_citations"] == {"gross_vs_net-3": True, "recognition-2": True, "scope-1": True}
    assert score["stage"] == "applicable_notes_or_answer_verification"
    assert "Provide original revenue breakdown evidence for the annual consolidated observation." in answer["message"]
    assert result["lookup"]["fact"]["unresolved_requirements"] == ["applicable_notes"]
    assert answer["reason"] == "unverified"


def replay_rounded_control(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    case_id = "AVT-2025"
    archive, saved = evaluation_case(case_id, captures_path=BASELINE)
    nominations = set(SEGMENT_CONTROL) | {ref for _, refs, _ in POLICY_CONTROLS for ref in refs}

    def reply(_: str, stage: str, request: dict[str, Any]) -> str:
        if not stage.startswith("notes-"):
            return str(runner.replay_case(saved, stage, request))
        payload = json.loads(request["messages"][1]["content"])
        if stage.startswith("notes-discover-"):
            return json.dumps({"claims": sorted(nominations.intersection(payload))})
        sources = payload["sources"]
        claims = [{
            "topic": topic, "status": "supported", "reason": reason,
            "sources": list(refs), "total": None, "period_header": None,
        } for topic, refs, reason in POLICY_CONTROLS if set(refs) <= sources.keys()]
        if set(SEGMENT_CONTROL) <= sources.keys():
            claims.append({
                "topic": "revenue_breakdown", "status": "supported",
                "reason": "The two disclosed segment amounts sum to the printed total.",
                "sources": list(SEGMENT_CONTROL), "total": SEGMENT_CONTROL[-1], "period_header": SEGMENT_CONTROL[0],
            })
        return json.dumps({"claims": claims})

    result: dict[str, Any] = runner.run(
        archive, reply, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        planner_alias="frag-qwen25-15b-q4km", validate_primary_statement=True, semantic_statement_review=False,
        match_fiscal_calendar_evidence=True, ground_period_absence=True,
        scoped_interval_headers=True, match_tagged_fiscal_year_names=True,
    )[case_id]
    return result


def test_lookup_rejects_a_well_formed_claim_for_the_rounded_original_total(monkeypatch: pytest.MonkeyPatch) -> None:
    result = replay_rounded_control(monkeypatch)
    saved_replay = json.loads(gzip.decompress(CONTROL_RECORD.read_bytes()))
    assert project_annual_lookup_replay(result, saved_replay) == saved_replay
    answer = result["lookup"]["answer"]
    assert answer["reason"] == "unverified"
    assert EXACT_TOTAL_GAP in answer["message"]
    fact = result["lookup"]["fact"]
    assert fact["normalized_amount"] == "22200754000"
    decisions = result["notes_interpretation"]["outcomes"][fact["fact_id"]]["decisions"]
    assert {decision["topic"]: decision["status"] for decision in decisions} == {
        "consolidation": "supported", "revenue_recognition": "supported",
        "revenue_qualification": "supported", "revenue_breakdown": "unresolved",
    }
    assert "22,200.8" in result["citation_excerpts"]["disclosure-72-29762"]
