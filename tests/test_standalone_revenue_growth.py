"""Replay filing answers from the pinned standalone TJX and Ross Stores evidence."""

import json
from typing import Any

import pytest

from frag.citations import citation_text
from frag.lookup import ask_revenue, replay_revenue
from frag.revenue_selection import filing_inventory, standalone_revenue_evidence
from test_chat_growth import growth_plan
from test_fiscal_calendar_revenue import EXPECTED, NOTES, PERIODS, ROSS, TJX, block_sockets, preserved_original

AMOUNTS = {
    TJX: {2023: ("49,936", "49936000000"), 2024: ("54,217", "54217000000"), 2025: ("56,360", "56360000000")},
    ROSS: {2022: ("18,695,829", "18695829000"), 2023: ("20,376,941", "20376941000"),
           2024: ("21,129,219", "21129219000")},
}
PAIRS = [
    (TJX, 2023, 2024, "8.57", "4281000000"),
    (TJX, 2024, 2025, "3.95", "2143000000"),
    (ROSS, 2022, 2023, "8.99", "1681112000"),
    (ROSS, 2023, 2024, "3.69", "752278000"),
]
COMPARISON_DISCLOSURES = {
    (TJX, 2023): (619240, 619884, "year-to-year comparisons between fiscal 2024 and fiscal 2023"),
    (TJX, 2024): (643167, 643818, "estimated year-over-year impact from the 53rd week in fiscal 2024"),
    (ROSS, 2022): (380805, 381582, "year-to-year comparisons between fiscal 2023 and fiscal 2022"),
    (ROSS, 2023): (425720, 426316, "approximately $308 million from the additional week of sales"),
}


def propose(payload: dict[str, Any]) -> str:
    evidence = json.loads(payload["messages"][1]["content"].splitlines()[0])["evidence"]
    if len(evidence) == 1:
        return json.dumps({"operation": "lookup", "fact_id": evidence[0]["fact_id"]})
    prior, current = sorted(evidence, key=lambda fact: fact["reporting_period"]["fiscal_year"])
    return json.dumps(growth_plan(prior["fact_id"], current["fact_id"]))


def fail_if_planned(payload: dict[str, Any]) -> str:
    pytest.fail("An unsupported comparison reached the planner")


def growth_question(prior: int, current: int) -> str:
    return f"What was reported consolidated revenue growth from FY{prior} to FY{current}"


def excerpts(original: bytes, result: dict[str, Any]) -> dict[str, str]:
    return {citation["id"]: citation_text(original, result["source_hash"], citation)
            for citation in result["citations"]}


def verify_replay(
    original: bytes, source: dict[str, Any], record: dict[str, Any], result: dict[str, Any],
) -> None:
    replayed = replay_revenue(source, json.loads(json.dumps(record)))
    assert replayed == result
    assert excerpts(original, replayed) == excerpts(original, result)


def verify_amount(excerpt: str, accession: str, year: int) -> None:
    lines = excerpt.splitlines()
    assert lines[0].startswith(f"FY{year} ")
    assert lines[-1] == AMOUNTS[accession][year][0]
    assert "iso4217:USD" in lines
    units = "IN MILLIONS EXCEPT PER SHARE AMOUNTS" if accession == TJX else "($000, except per share data)"
    assert units in lines


def verify_lookups(
    original: bytes, source: dict[str, Any], replay_source: dict[str, Any], accession: str, years: tuple[int, ...],
) -> None:
    for year in years:
        record: dict[str, Any] = {}
        result = ask_revenue(source, f"What was revenue in FY{year}?", propose, record=record)
        assert result["status"] == "answered"
        assert result["fact"]["status"] == "verified"
        assert result["fact"]["normalized_amount"] == AMOUNTS[accession][year][1]
        verify_amount(excerpts(original, result)["revenue"], accession, year)
        verify_replay(original, replay_source, record, result)


def verify_no_calculation(result: dict[str, Any]) -> str:
    assert result["status"] == "unavailable"
    assert result["percent"] is result["absolute_change"] is None
    assert result["trace"] == []
    issue, = result["issues"]
    assert issue["code"] == "incompatible"
    return str(issue["detail"])


@pytest.mark.parametrize(("accession", "prior", "current", "percent", "change"), PAIRS)
def test_adjacent_periods_support_reported_growth_but_not_equal_length(
    accession: str, prior: int, current: int, percent: str, change: str,
) -> None:
    original, metadata = preserved_original(accession)
    source = standalone_revenue_evidence(filing_inventory(original), metadata, prior, current)
    replay_source = standalone_revenue_evidence(filing_inventory(original), metadata, prior, current)
    source_hash, calendar_character, calendar_rule, years = EXPECTED[accession]
    assert source["source_hash"] == source_hash
    start, end, expected_disclosure = COMPARISON_DISCLOSURES[accession, prior]
    comparison_excerpt = citation_text(original, source_hash, {
        "title": "Management's discussion of year-to-year comparisons",
        "id": "management-discussion",
        "locator": {"start": {"line": 8, "character": start}, "end_exclusive": {"line": 8, "character": end}},
    })
    assert expected_disclosure in comparison_excerpt
    periods = dict(zip(years, PERIODS, strict=True))
    question = growth_question(prior, current)
    record: dict[str, Any] = {}
    result = ask_revenue(source, question + "?", propose, record=record)
    assert result["status"] == "calculated"
    assert result["percent"] == {"unit": "percent", "value": percent}
    assert result["trace"][0]["result"] == change
    assert result["comparison_basis"]
    assert [(fact["role"], fact["status"], fact["currency"], fact["normalized_amount"],
             fact["reporting_period"]) for fact in result["operands"]] == [
        (role, "verified", "USD", AMOUNTS[accession][year][1],
         {"kind": "annual", "fiscal_year": year, "start": periods[year][0], "end": periods[year][1]})
        for role, year in (("prior", prior), ("current", current))
    ]
    week_difference = f"FY{prior} spans {periods[prior][2]} weeks and FY{current} spans {periods[current][2]} weeks"
    assert any(week_difference in caveat for caveat in result["scope_caveats"])
    original_citations = excerpts(original, result)
    verify_amount(original_citations["prior"], accession, prior)
    verify_amount(original_citations["current"], accession, current)
    calendar = original_citations["fiscal_calendar_disclosure"]
    assert all(text in calendar for text in (f"character {calendar_character}", calendar_rule, "52-week", "53-week"))
    for citation in result["citations"]:
        if citation["id"].startswith("note-"):
            position = citation["locator"]["start"]["character"]
            assert all(text in original_citations[citation["id"]] for text in NOTES[accession][position])
    assert {citation["locator"]["start"]["character"] for citation in result["citations"]
            if citation["id"].startswith("note-")} == set(NOTES[accession])
    verify_replay(original, replay_source, record, result)

    abstention = ask_revenue(source, question + " using equal-length fiscal years?", fail_if_planned, record=record)
    assert week_difference in verify_no_calculation(abstention)
    assert abstention["operands"] == result["operands"]
    abstention_citations = excerpts(original, abstention)
    assert {name: abstention_citations[name] for name in original_citations} == original_citations
    for year in (prior, current):
        assert f"FY{year}" in abstention_citations["fiscal-calendar"]
        assert all(value in abstention_citations["fiscal-calendar"].splitlines() for value in periods[year][:2])
    verify_replay(original, replay_source, record, abstention)
    verify_lookups(original, source, replay_source, accession, (prior, current))


@pytest.mark.parametrize("conflict", [False, True], ids=["missing-common-basis", "explicit-conflict"])
def test_synthetic_comparison_gap_preserves_verified_lookups(conflict: bool) -> None:
    original, metadata = preserved_original(TJX)
    if conflict:
        marker = b"Net sales for fiscal 2025 totaled"
        inserted = (
            b"Consolidated net sales for FY2023 are not comparable with fiscal 2024 "
            b"because of a policy introduced in 2025. "
        )
        replacement = inserted + marker
        reason = "not comparable across these fiscal years"
    else:
        marker = b'RevenueFromContractWithCustomerIncludingAssessedTax" format="ixt:num-dot-decimal" scale="6" id="f-74"'
        replacement = marker.replace(b"IncludingAssessedTax", b"ExcludingAssessedTax")
        reason = "different inline XBRL concepts"
    assert original.count(marker) == 1
    # Synthetic mutation. Use the local-original intake to exercise the comparison checks.
    synthetic = original.replace(marker, replacement, 1)
    source = standalone_revenue_evidence(filing_inventory(synthetic), metadata, 2023, 2024)
    replay_source = standalone_revenue_evidence(filing_inventory(synthetic), metadata, 2023, 2024)
    record: dict[str, Any] = {}
    result = ask_revenue(source, growth_question(2023, 2024) + "?", fail_if_planned, record=record)
    assert reason in verify_no_calculation(result)
    assert [fact["status"] for fact in result["operands"]] == ["verified", "verified"]
    cited = excerpts(synthetic, result)
    verify_amount(cited["prior"], TJX, 2023)
    verify_amount(cited["current"], TJX, 2024)
    if conflict:
        assert inserted.decode().strip() in cited["comparison_qualification_1"]
    else:
        assert "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax" in cited["prior"]
        assert "us-gaap:RevenueFromContractWithCustomerIncludingAssessedTax" in cited["current"]
    verify_replay(synthetic, replay_source, record, result)
    verify_lookups(synthetic, source, replay_source, TJX, (2023, 2024))

    unaffected = standalone_revenue_evidence(filing_inventory(synthetic), metadata, 2024, 2025)
    other_pair = ask_revenue(unaffected, growth_question(2024, 2025) + "?", propose)
    assert other_pair["percent"] == {"unit": "percent", "value": "3.95"}


def test_standalone_lookup_does_not_cite_supplied_statement_coverage() -> None:
    original, metadata = preserved_original(TJX)
    metadata["statement_periods"] = {"period_headers": {"2020": {"line": 99}}}
    source = standalone_revenue_evidence(filing_inventory(original), metadata, 2023, 2024)
    result = ask_revenue(source, "What was revenue in FY2022?", fail_if_planned)
    assert result["status"] == "evidence_unavailable"
    assert result["reason"] == "unverified"
    assert result["citations"] == []
