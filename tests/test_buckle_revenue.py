"""Check the opened Buckle filing through its offline standalone lookup."""

from datetime import date
import json
import re
from typing import Any

import pytest

from frag.citations import citation_text
from frag.lookup import ask_revenue, lookup_citation, replay_revenue
from frag.revenue_selection import filing_inventory, standalone_revenue_evidence
from test_opened_absent_periods import block_sockets as block_sockets
from test_opened_absent_periods import byte_offset, lookup, preserved_case
from test_standalone_revenue_growth import (
    excerpts, fail_if_planned, growth_question, propose, verify_no_calculation, verify_replay,
)


def reopen(original: bytes, source: dict[str, Any], answer: dict[str, Any]) -> dict[str, str]:
    excerpts = {}
    for citation in answer["citations"]:
        citation_id = citation["id"]
        assert lookup_citation(source, answer["fiscal_year"], citation_id) == citation
        excerpts[citation_id] = citation_text(original, source["source_hash"], citation)
    return excerpts


@pytest.mark.parametrize("year", [2022, 2023, 2024])
def test_buckle_verified_lookup_reopens_original_evidence_offline(year: int) -> None:
    original, metadata, _, review = preserved_case("BKE-2021")
    expected, = (fact for fact in review["observations"] if fact["fiscal_year"] == year)
    source = standalone_revenue_evidence(filing_inventory(original), metadata, year, year + 1)
    assert source["source_hash"] == "d7821d197801d0f5693583f4e828d206981fdd2132cfd9ca99f3da714294d0a0"
    record: dict[str, Any] = {}
    answer = ask_revenue(source, f"What was revenue in FY{year}?", propose, record=record)
    assert answer["status"] == "answered", answer
    fact = answer["fact"]
    assert fact["status"] == "verified"
    for field in ("raw_amount", "normalized_amount", "currency", "scale", "scope"):
        assert fact[field] == expected[field]
    period = fact["reporting_period"]
    assert period == {"kind": "annual", "fiscal_year": year, "start": expected["start"], "end": expected["end"]}
    assert (date.fromisoformat(period["end"]) - date.fromisoformat(period["start"])).days + 1 == expected["days"]
    assert fact["inline_xbrl"]["context_id"] == expected["inline_context"]
    value = fact["locators"]["value"]
    assert (value["table"], value["row"], value["cell"]) == (
        review["dom_table"], review["dom_row"], expected["dom_cell"],
    )
    inline = byte_offset(original, fact["locators"]["inline_fact"])
    assert inline == expected["original_byte_offset"]
    assert byte_offset(original, value) < inline < original.index(b"</td>", byte_offset(original, value))
    header = fact["locators"]["year_header"]
    assert byte_offset(original, header) == expected["header_cells"][0]["byte"]

    excerpts = reopen(original, source, answer)
    assert expected["raw_amount"] == excerpts["revenue"].splitlines()[-1]
    assert review["statement_title"].casefold() in excerpts["revenue"].casefold()
    assert review["row_label"] in excerpts["revenue"]
    assert "iso4217:USD" in excerpts["revenue"]
    policy_text = {
        "note-fiscal-year": f"Fiscal {year} represents the {expected['days'] // 7}-week period ended",
        "note-consolidation": "All intercompany accounts and transactions have been eliminated",
        "note-accounting-estimates": "generally accepted in the United States of America",
        "note-revenue": "net of expected returns",
        "note-sales-returns": "liability for estimated merchandise returns",
        "note-rewards": "net of both current period reward redemptions and accruals",
        "note-revenue-scope": "of the Company's net sales",
    }
    for citation_id, expected_text in policy_text.items():
        assert expected_text.casefold() in excerpts[citation_id].casefold()
    for expected_text in ("Shipping fees charged to customers", "gift certificate breakage",
                          "Sales tax collected from customers is excluded", "layaway program"):
        assert expected_text in excerpts["note-revenue"]

    replay_source = standalone_revenue_evidence(filing_inventory(original), metadata, year, year + 1)
    replayed = replay_revenue(replay_source, json.loads(json.dumps(record)))
    assert replayed == answer
    assert reopen(original, replay_source, replayed) == excerpts


@pytest.mark.parametrize(("prior", "current", "percent", "change", "discussion"), [
    (2022, 2023, "-6.25", "-84085000", "year-over-year comparisons between fiscal 2023 and fiscal 2022"),
    (2023, 2024, "-3.44", "-43413000", "decreased 3.4% to $1.218 billion"),
])
def test_buckle_growth_reopens_reported_basis_and_replays_equal_length_abstention(
    prior: int, current: int, percent: str, change: str, discussion: str,
) -> None:
    original, metadata, _, review = preserved_case("BKE-2021")
    by_year = {fact["fiscal_year"]: fact for fact in review["observations"]}
    source = standalone_revenue_evidence(filing_inventory(original), metadata, prior, current)
    replay_source = standalone_revenue_evidence(filing_inventory(original), metadata, prior, current)
    question = growth_question(prior, current)
    record: dict[str, Any] = {}
    result = ask_revenue(source, question + "?", propose, record=record)
    assert result["status"] == "calculated", result["issues"]
    assert result["percent"] == {"unit": "percent", "value": percent}
    assert result["trace"][0]["result"] == change
    assert "same statement and reporting basis" in result["comparison_basis"]
    cited = excerpts(original, result)
    for role, year, operand in zip(("prior", "current"), (prior, current), result["operands"], strict=True):
        expected = by_year[year]
        assert operand["role"] == role
        for field in ("normalized_amount", "currency", "scale", "scope"):
            assert operand[field] == expected[field]
        assert operand["reporting_period"] == {
            "kind": "annual", "fiscal_year": year, "start": expected["start"], "end": expected["end"],
        }
        assert cited[role].splitlines()[-1] == expected["raw_amount"]
        assert review["statement_title"].casefold() in cited[role].casefold()
        assert "iso4217:USD" in cited[role]
    assert discussion in cited["year_to_year_discussion"]
    assert f"Fiscal {current} Compared to Fiscal {prior}" in cited["year_to_year_discussion"]
    change_table = cited["year_to_year_net_sales"]
    assert f"Fiscal Year {prior} to {current}" in change_table
    assert "Net sales" in change_table
    assert "(3.4) %" in change_table and "(6.3) %" in change_table
    assert "Note A" in cited["note-consolidation"]
    assert "generally accepted in the United States of America" in cited["note-accounting-estimates"]
    assert "net of expected returns" in cited["note-revenue"]
    assert "Note M" in cited["note-revenue-scope"]
    assert "online revenues" in cited["note-revenue-scope"]
    assert "52-week" in cited["fiscal_calendar_disclosure"]
    assert "53-week" in cited["fiscal_calendar_disclosure"]
    difference = f"FY{prior} spans {by_year[prior]['days'] // 7} weeks and FY{current} spans {by_year[current]['days'] // 7} weeks"
    assert any(difference in caveat for caveat in result["scope_caveats"])
    verify_replay(original, replay_source, record, result)

    abstention = ask_revenue(source, question + " using equal-length fiscal years?", fail_if_planned, record=record)
    assert difference in verify_no_calculation(abstention)
    assert abstention["operands"] == result["operands"]
    reopened = excerpts(original, abstention)
    assert {key: reopened[key] for key in cited} == cited
    for year in (prior, current):
        assert f"FY{year}" in reopened["fiscal-calendar"]
        assert by_year[year]["start"] in reopened["fiscal-calendar"]
        assert by_year[year]["end"] in reopened["fiscal-calendar"]
    verify_replay(original, replay_source, record, abstention)


@pytest.mark.parametrize(("original_text", "replacement", "reason"), [
    (b"ended February&#160;1, 2025, decreased 3.4%", b"ended March 1, 2025, decreased 3.4%",
     "applicable comparison disclosures could not be established"),
    (b"to $1.218 billion from net sales", b"to $9.999 billion from net sales",
     "applicable comparison disclosures could not be established"),
    (b"ended February&#160;3, 2024. Comparable store",
     b"ended February 3, 2024. Net sales for fiscal 2024 are not comparable with fiscal 2023. Comparable store",
     "not comparable across these fiscal years"),
], ids=["conflicting-discussion-date", "conflicting-discussion-amount", "explicit-comparison-conflict"])
def test_synthetic_buckle_comparison_conflict_preserves_verified_lookups(
    original_text: bytes, replacement: bytes, reason: str,
) -> None:
    original, metadata, _, review = preserved_case("BKE-2021")
    # Change only the Item 7 comparison paragraph. Leave all three statement observations intact.
    assert original.count(original_text) == 1
    changed = original.replace(original_text, replacement, 1)
    source = standalone_revenue_evidence(filing_inventory(changed), metadata, 2023, 2024)
    record: dict[str, Any] = {}
    result = ask_revenue(source, growth_question(2023, 2024) + "?", fail_if_planned, record=record)
    assert reason in verify_no_calculation(result)
    assert [fact["status"] for fact in result["operands"]] == ["verified", "verified"]
    if "not comparable" in reason:
        assert replacement.decode() in excerpts(changed, result)["comparison_qualification_1"]
    verify_replay(changed, source, record, result)
    for expected in review["observations"]:
        answer = ask_revenue(source, f"What was revenue in FY{expected['fiscal_year']}?", propose, record=record)
        assert answer["status"] == "answered"
        assert answer["fact"]["normalized_amount"] == expected["normalized_amount"]
        assert reopen(changed, source, answer)["revenue"].splitlines()[-1] == expected["raw_amount"]
        verify_replay(changed, source, record, answer)

    unaffected = standalone_revenue_evidence(filing_inventory(changed), metadata, 2022, 2023)
    other = ask_revenue(unaffected, growth_question(2022, 2023) + "?", propose)
    assert other["percent"] == {"unit": "percent", "value": "-6.25"}


@pytest.mark.parametrize(("old", "new", "requirement", "detail", "affected"), [
    (b"Fiscal Year -", b"Reporting details -", "fiscal_calendar_verification", "disclosure could not be established",
     {2022, 2023, 2024}),
    (b"fiscal 2023 represents the 53-week", b"fiscal 2023 represents the 52-week",
     "fiscal_calendar_verification", "calendar conflicts", {2023}),
    (b"net of both current period reward redemptions",
     b"before current period reward redemptions",
     "applicable_notes", "rewards", {2022, 2023, 2024}),
    (b'>REVENUES</ix:nonNumeric>', b'>OTHER DISCLOSURES</ix:nonNumeric>',
     "applicable_notes", "missing", {2022, 2023, 2024}),
    (b"During fiscal years 2024, 2023, and 2022, online revenues", b"During fiscal years 2024 and 2022, online revenues",
     "applicable_notes", "coverage", {2023}),
    (b"respectively, of the Company's net sales.", b"respectively, of the Company's net sales. "
     b"Revenues include collected sales taxes.", "applicable_notes", "conflicting", {2022, 2023, 2024}),
], ids=["missing-calendar", "conflicting-weeks", "missing-rewards-basis", "missing-revenues-note",
        "inapplicable-revenue-disclosure", "conflicting-revenues-note"])
def test_synthetic_buckle_lookup_withholds_unverified_amount(
    old: bytes, new: bytes, requirement: str, detail: str, affected: set[int],
) -> None:
    original, metadata, _, _ = preserved_case("BKE-2021")
    # Limit mutations to the financial statement notes. MD&A repeats some of the same policy wording.
    note_start = original.index(b"SUMMARY OF SIGNIFICANT ACCOUNTING POLICIES")
    notes = original[note_start:]
    assert notes.count(old) == 1
    changed = original[:note_start] + notes.replace(old, new)
    if detail == "coverage":
        # Keep the disclosure valid for the two remaining years.
        changed, substitutions = re.subn(rb', <ix:nonFraction [^>]*id="f-585">16\.4</ix:nonFraction>%', b"", changed)
        assert substitutions == 1
    # Use the local-file path so each mutation must fail on its specific evidence requirement.
    for year in sorted(affected):
        source, answer = lookup(changed, metadata, year)
        assert answer["reason"] == "unverified"
        assert detail.casefold() in answer["message"].casefold()
        assert answer["citations"] == []
        assert {fact["reporting_period"]["fiscal_year"] for fact in source["facts"]
                if fact["status"] == "provisional" and requirement in fact["unresolved_requirements"]} == affected
        assert {fact["reporting_period"]["fiscal_year"] for fact in source["facts"]
                if fact["status"] == "verified"} == {2022, 2023, 2024} - affected
