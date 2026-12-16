"""Check exact revenue breakdown evidence through the filing-scoped annual lookup."""

import gzip
import importlib
import json
from typing import Any

from zipfile import ZipFile

import pytest

from frag.filing_claims import project_annual_lookup_replay
from frag.annual_note_claims import NoteDiscoveryCache
from frag.income_html import table_grid
from frag.revenue_selection import filing_inventory
from test_avnet_revenue_breakdown import original_from_archive, reopen
from test_model_periods import EVALUATION, PHASE, alter_original_heading, evaluation_case


CAPTURES = "remaining-evidence/captures.zip"
CASE_ID = "BDX-2025"
CONTROLS = (
    "exact", "rounded", "visible_rounded", "rounded_total", "mixed_axis", "wrong_period", "wrong_concept",
    "untagged", "unavailable", "empty",
)
CONTROL_RECORD = EVALUATION / "breakdown-precision-followup/controls.json.gz"
GEOGRAPHIC_AMOUNTS = ("8:1931379", "8:1933636", "8:1935514", "8:1937385")


def replay_breakdown(
    monkeypatch: pytest.MonkeyPatch, case_id: str, control: str = "original", *, allow_rounded_breakdown: bool = False,
    reviewed_avnet_performance_note: bool = False, avnet_rounding_change: tuple[str, str] | None = None,
    avnet_scope_reply: str | None = None, avnet_statement_at_rounding_boundary: bool = False,
    avnet_alternate_basis: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive, saved = evaluation_case(case_id, captures_path=CAPTURES)
    if avnet_rounding_change is not None:
        archive = alter_original_heading(archive, 163340, *avnet_rounding_change, line=72)
    if avnet_statement_at_rounding_boundary:
        archive = alter_original_heading(archive, 15900, ">26,536,881<", ">26,536,950<", line=44)
    if avnet_scope_reply is not None:
        archive = alter_original_heading(
            archive, 686, "NOTES TO CONSOLIDATED FINANCIAL STATEMENTS", "NOTES TO THE CONSOLIDATED FINANCIAL REPORT", line=72,
        )
    if avnet_alternate_basis:
        archive = alter_original_heading(archive, 686, "(Continued)", "(Pro forma)", line=72)

    # Labeled synthetic controls keep the physical cell, the period, and the
    # statement amount fixed. The original components sum to USD 21,839 million.
    if control != "original":
        archive = alter_original_heading(archive, 1933881, ">4,729<", ">4,730<")
    if control in {"wrong_period", "wrong_concept", "untagged", "unavailable", "empty"}:
        # Keep the surviving valid amounts equal to the statement total. An
        # unverified row cannot be dropped to obtain a numerical tie-out.
        archive = alter_original_heading(archive, 1933881, ">4,730<", ">7,823<")
        if control == "wrong_period":
            archive = alter_original_heading(archive, 1935514, 'contextRef="c-274"', 'contextRef="c-275"')
        if control == "wrong_concept":
            archive = alter_original_heading(archive, 1935514, 'name="us-gaap:Revenues"', 'name="us-gaap:Expenses"')
        if control in {"untagged", "unavailable", "empty"}:
            archive = alter_original_heading(archive, 1935514, '<ix:nonFraction ', '<xx:nonFraction ')
            archive = alter_original_heading(archive, 1935759, '</ix:nonFraction>', '</xx:nonFraction>')
        if control == "unavailable":
            archive = alter_original_heading(archive, 1935759, ">3,093<", "> n/a <")
        if control == "empty":
            archive = alter_original_heading(archive, 1935759, ">3,093<", ">     <")
    if control == "rounded":
        archive = alter_original_heading(archive, 1933636, 'decimals="-6"', 'decimals="-7"')
    if control == "visible_rounded":
        archive = alter_original_heading(archive, 1933881, 'scale="6"', 'scale="9"')
        archive = alter_original_heading(archive, 1933881, ">4,730<", "> 4.73<")
    if control == "rounded_total":
        archive = alter_original_heading(archive, 1939331, 'decimals="-6"', 'decimals="-7"')
    if control == "mixed_axis":
        original_axis = "srt:StatementGeographicalAxis"
        new_axis = "bdx:DepartmentAxis".ljust(len(original_axis), "X")
        archive = alter_original_heading(archive, 149088, original_axis, new_axis)

    def reply(_: str, stage: str, request: dict[str, Any]) -> str:
        if control == "original":
            retained_request = request
            if avnet_scope_reply is not None and "-rounded-" in stage:
                candidates = json.loads(request["messages"][1]["content"])["candidates"]
                key, = candidates
                return json.dumps({"claims": [
                    {"candidate": key, "status": avnet_scope_reply, "reason": "Focused scope control."},
                ]})
            if (avnet_rounding_change is not None or avnet_scope_reply is not None
                    or avnet_statement_at_rounding_boundary or avnet_alternate_basis):
                ledger = (saved["notes_interpretation"] if stage.startswith("notes-")
                          else saved["period_interpretation"] if stage.startswith(("period-", "money-"))
                          else saved["search"])
                retained_request = ledger["calls"][stage]["request"]
                if stage.startswith("notes-"):
                    current = json.loads(request["messages"][1]["content"])["candidates"]
                    retained = json.loads(retained_request["messages"][1]["content"])["candidates"]
                    assert {key: list(value["sources"]) for key, value in current.items()} == {
                        key: list(value["sources"]) for key, value in retained.items()
                    }
            reply = str(runner.replay_case(saved, stage, retained_request))
            if reviewed_avnet_performance_note and stage.startswith("notes-"):
                candidates = json.loads(request["messages"][1]["content"])["candidates"]
                claims = json.loads(reply)
                for claim in claims["claims"]:
                    if "71:9306" in candidates[claim["candidate"]]["sources"]:
                        claim.update(status="inapplicable", reason="The passage describes internal segment performance monitoring.")
                return json.dumps(claims)
            return reply
        ledger = (saved["notes_interpretation"] if stage.startswith("notes-")
                  else saved["period_interpretation"] if stage.startswith(("period-", "money-"))
                  else saved["search"])
        retained = ledger["calls"][stage]
        if stage.startswith("notes-"):
            current = json.loads(request["messages"][1]["content"])["candidates"]
            previous = json.loads(retained["request"]["messages"][1]["content"])["candidates"]
            assert {key: list(value["sources"]) for key, value in current.items()} == {
                key: [ref for ref in value["sources"] if control != "empty" or ref != GEOGRAPHIC_AMOUNTS[2]]
                for key, value in previous.items()
            }
        return str(runner.replay_case(saved, stage, retained["request"]))

    result = runner.run(
        archive, reply, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        note_discovery_cache=NoteDiscoveryCache(), planner_alias="frag-qwen25-15b-q4km",
        validate_primary_statement=True, match_fiscal_calendar_evidence=True, ground_period_absence=True,
        semantic_statement_review=False,
        scoped_interval_headers=True, match_tagged_fiscal_year_names=True,
        **({"allow_rounded_breakdown": True} if allow_rounded_breakdown else {}),
    )[case_id]
    return result, saved


@pytest.mark.parametrize(("year", "amount", "total", "difference"), [
    (2023, "26536881000", "$26,536,900,000", "$19,000"),
    (2024, "23757129000", "$23,757,100,000", "$29,000"),
    (2025, "22200754000", "$22,200,800,000", "$46,000"),
])
@pytest.mark.parametrize("reviewed_avnet_performance_note", [False, True])
def test_avnet_lookup_discloses_rounding(
    monkeypatch: pytest.MonkeyPatch, year: int, amount: str, total: str, difference: str,
    reviewed_avnet_performance_note: bool,
) -> None:
    result, _ = replay_breakdown(
        monkeypatch, f"AVT-{year}", allow_rounded_breakdown=True,
        reviewed_avnet_performance_note=reviewed_avnet_performance_note,
    )
    answer = result["lookup"]["answer"]
    assert result["lookup"]["fact"]["normalized_amount"] == amount
    if reviewed_avnet_performance_note:
        assert answer["status"] == "answered"
    else:
        assert answer["status"] == "evidence_unavailable"
        assert "reconciliation to the consolidated total" not in answer["message"]
        assert "performance metrics" in answer["message"]
    assert answer["revenue_reconciliation"] == (
        f"The breakdown totals {total} at its published $100,000 precision. "
        f"The {difference} difference is consistent with rounding."
    )
    citations = result["citation_excerpts"]
    for locator in ("72-16897", {2023: "72-174869", 2024: "72-173731", 2025: "72-172592"}[year]):
        assert f"disclosure-{locator}" in citations
    assert all(isinstance(excerpt, str) for excerpt in citations.values())


@pytest.mark.parametrize("change", [
    (">6,807.7<", ">6,809.7<"),
    ('decimals="-5"', 'decimals="-4"'),
])
def test_avnet_rejects_amount_or_precision_outside_rounding_evidence(
    monkeypatch: pytest.MonkeyPatch, change: tuple[str, str],
) -> None:
    result, _ = replay_breakdown(
        monkeypatch, "AVT-2023", allow_rounded_breakdown=True, reviewed_avnet_performance_note=True,
        avnet_rounding_change=change,
    )
    answer = result["lookup"]["answer"]
    assert answer["reason"] == "unverified"
    assert "revenue breakdown evidence" in answer["message"]
    assert "revenue_reconciliation" not in answer


def test_rounding_option_preserves_exact_reconciliation(monkeypatch: pytest.MonkeyPatch) -> None:
    result, _ = replay_breakdown(monkeypatch, CASE_ID, "exact", allow_rounded_breakdown=True)
    answer = result["lookup"]["answer"]
    assert answer["status"] == "answered"
    assert "revenue_reconciliation" not in answer


def test_rounding_rejects_a_pro_forma_breakdown(monkeypatch: pytest.MonkeyPatch) -> None:
    result, _ = replay_breakdown(
        monkeypatch, "AVT-2023", allow_rounded_breakdown=True, reviewed_avnet_performance_note=True,
        avnet_alternate_basis=True,
    )
    answer = result["lookup"]["answer"]
    assert answer["status"] == "evidence_unavailable"
    assert "revenue_reconciliation" not in answer


def test_breakdown_accepts_overlapping_published_rounding_ranges(monkeypatch: pytest.MonkeyPatch) -> None:
    result, _ = replay_breakdown(
        monkeypatch, "AVT-2023", allow_rounded_breakdown=True, reviewed_avnet_performance_note=True,
        avnet_statement_at_rounding_boundary=True,
    )
    answer = result["lookup"]["answer"]
    assert answer["status"] == "answered"
    assert answer["fact"]["normalized_amount"] == "26536950000"
    assert "$50,000 difference is consistent with rounding" in answer["revenue_reconciliation"]


@pytest.mark.parametrize("control", ["mixed_axis", "wrong_period", "empty"])
def test_rounding_option_preserves_structural_rejection(monkeypatch: pytest.MonkeyPatch, control: str) -> None:
    result, _ = replay_breakdown(monkeypatch, CASE_ID, control, allow_rounded_breakdown=True)
    assert result["lookup"]["answer"]["status"] == "evidence_unavailable"
    assert "revenue_reconciliation" not in result["lookup"]["answer"]


@pytest.mark.parametrize(("scope", "expected"), [("supported", "answered"), ("inapplicable", "evidence_unavailable")])
def test_rounded_breakdown_requires_original_scope_evidence(
    monkeypatch: pytest.MonkeyPatch, scope: str, expected: str,
) -> None:
    result, _ = replay_breakdown(
        monkeypatch, "AVT-2023", allow_rounded_breakdown=True, reviewed_avnet_performance_note=True,
        avnet_scope_reply=scope,
    )
    answer = result["lookup"]["answer"]
    assert answer["status"] == expected
    assert ("revenue_reconciliation" in answer) == (scope == "supported")


@pytest.mark.parametrize("control", ["original", *CONTROLS])
def test_lookup_requires_a_complete_same_axis_breakdown_at_statement_precision(
    monkeypatch: pytest.MonkeyPatch, control: str,
) -> None:
    result, prior = replay_breakdown(monkeypatch, CASE_ID, control)
    fact = result["lookup"]["fact"]
    assert fact["reporting_period"] == prior["lookup"]["fact"]["reporting_period"]
    assert fact["locators"]["value"] == prior["lookup"]["fact"]["locators"]["value"]
    assert fact["normalized_amount"] == "21840000000"
    answer = result["lookup"]["answer"]
    citations = result["citation_excerpts"]
    assert all(isinstance(excerpt, str) for excerpt in citations.values())
    opened_amounts = {position for position in GEOGRAPHIC_AMOUNTS
                      if control != "empty" or position != GEOGRAPHIC_AMOUNTS[2]}
    assert all(f"disclosure-{position.replace(':', '-')}" in citations for position in opened_amounts)
    if control == "original":
        assert project_annual_lookup_replay(result, prior) == prior
    if control == "exact":
        assert answer["status"] == "answered"
    else:
        assert answer["reason"] == "unverified"
        assert "reconciliation to the consolidated total" in answer["message"]
    if control != "original":
        saved_replay = json.loads(gzip.decompress(CONTROL_RECORD.read_bytes()))[control]
        assert project_annual_lookup_replay(result, saved_replay) == saved_replay


@pytest.mark.parametrize("case_id", ["AVT-2022", "AVT-2023", "AVT-2024", "AVT-2025"])
def test_avnet_retains_combined_breakdown_gaps_and_grounded_absence(
    monkeypatch: pytest.MonkeyPatch, case_id: str,
) -> None:
    result, prior = replay_breakdown(monkeypatch, case_id)
    if case_id in {"AVT-2023", "AVT-2024"}:
        assert prior["notes_interpretation"]["discovery"]["reused"] is True
        assert result["notes_interpretation"]["discovery"]["reused"] is False
        prior["notes_interpretation"]["discovery"]["reused"] = False
    assert project_annual_lookup_replay(result, prior) == prior
    with ZipFile(EVALUATION / CAPTURES) as captures:
        score = json.loads(gzip.decompress(captures.read("score.json.gz")))["cases"]["candidate"][case_id]
    citations = result["citation_excerpts"]
    assert score["citations"] == score["reopened_citations"] == len(citations)
    assert all(isinstance(excerpt, str) for excerpt in citations.values())
    if case_id == "AVT-2022":
        assert score["outcome"] == "grounded_abstention"
        assert result["lookup"]["answer"]["reason"] == "absent"
        assert "statement-periods" in citations
    else:
        assert score["required_disclosure_citations"] == {"gross_vs_net-3": True, "recognition-2": True, "scope-1": True}
        assert result["lookup"]["answer"]["reason"] == "unverified"


def test_original_bdx_breakdown_axes_and_published_precision() -> None:
    archive, _ = evaluation_case(CASE_ID, captures_path=CAPTURES)
    inventory = filing_inventory(original_from_archive(archive))
    expected: dict[int, dict[int, tuple[str, tuple[str, ...]]]] = {
        39: {1157028: ("21,840", ())},
        48: {
            1643732: ("4,575", ("OperatingSegmentsMember", "MedicationDeliverySolutionsMember", "MedicalMember")),
            1650138: ("3,474", ("OperatingSegmentsMember", "MedicationManagementSolutionsMember", "MedicalMember")),
            1655287: ("2,324", ("OperatingSegmentsMember", "PharmaceuticalSystemsMember", "MedicalMember")),
            1660410: ("1,082", ("OperatingSegmentsMember", "AdvancedPatientMonitoringMember", "MedicalMember")),
            1666374: ("11,456", ("OperatingSegmentsMember", "MedicalMember")),
            1676723: ("1,871", ("OperatingSegmentsMember", "SpecimenManagementMember", "LifeSciencesMember")),
            1682998: ("1,838", ("OperatingSegmentsMember", "DiagnosticSolutionsMember", "LifeSciencesMember")),
            1688105: ("1,458", ("OperatingSegmentsMember", "BiosciencesMember", "LifeSciencesMember")),
            1694050: ("5,167", ("OperatingSegmentsMember", "LifeSciencesMember")),
            1704441: ("1,572", ("OperatingSegmentsMember", "SurgeryMember", "InterventionalMember")),
            1710777: ("1,996", ("OperatingSegmentsMember", "PeripheralInterventionMember", "InterventionalMember")),
            1715929: ("1,649", ("OperatingSegmentsMember", "UrologyandCriticalCareMember", "InterventionalMember")),
            1721936: ("5,217", ("OperatingSegmentsMember", "InterventionalMember")),
            1731145: ("\u2014", ("CorporateNonSegmentMember",)),
            1740458: ("21,840", ()),
        },
        49: {1756874: ("21,840", ("OperatingSegmentsMember",))},
        53: {
            1931379: ("12,790", ("US",)),
            1933636: ("4,729", ("EMEAMember",)),
            1935514: ("3,093", ("AsiaMember",)),
            1937385: ("1,227", ("OthersCountryMember",)),
            1939331: ("21,840", ()),
        },
    }
    for table in inventory.document.visible_tables:
        if table.number not in expected:
            continue
        observed = {}
        for row in table_grid(table):
            for entry in row.cells:
                cell = entry.cell
                character = cell.locator()["character"]
                if character not in expected[table.number]:
                    continue
                tag, = cell.inline_facts
                unit, = inventory.document.unit_measures[tag.attrs["unitref"] or ""]
                context, = inventory.document.contexts[tag.attrs["contextref"] or ""]
                assert unit.text == "iso4217:USD"
                assert context.fields["xbrli:identifier"].text == "0000010795"
                assert context.fields["xbrli:startdate"].text == "2024-10-01"
                assert context.fields["xbrli:enddate"].text == "2025-09-30"
                assert (tag.attrs["scale"], tag.attrs["decimals"]) == ("6", "-6")
                members = tuple(member.text.split(":")[-1] for _, member in context.dimensions if member is not None)
                reopen(inventory, entry.locator(table, original_position=True), cell.text)
                observed[character] = (cell.text, members)
        assert observed == expected[table.number]
    assert 4575 + 3474 + 2324 + 1082 + 1871 + 1838 + 1458 + 1572 + 1996 + 1649 == 21839
    assert 12790 + 4729 + 3093 + 1227 == 21839
    assert 11456 + 5167 + 5217 == 21840
