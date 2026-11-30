"""Replay the opened Urban Outfitters filing against the independent #77 review."""

import json
from typing import Any

import pytest

from frag.lookup import ask_revenue, replay_revenue
from frag.revenue_selection import filing_inventory, standalone_revenue_evidence
from test_buckle_revenue import reopen
from test_opened_absent_periods import block_sockets as block_sockets
from test_opened_absent_periods import byte_offset, lookup, preserved_case
from test_standalone_revenue_growth import propose


@pytest.mark.parametrize("year", [2023, 2024, 2025])
def test_urban_outfitters_verified_lookup_reopens_original_evidence_offline(year: int) -> None:
    original, metadata, _, review = preserved_case("URBN-2022")
    assert metadata["accession"] == "0000950170-25-048506"
    expected, = (fact for fact in review["observations"] if fact["fiscal_year"] == year)
    source = standalone_revenue_evidence(filing_inventory(original), metadata, year, year + 1)
    assert source["source_hash"] == "e004434917e9e046be5982811f8936009f85a95a002295db7b67d9c4e1a78953"
    if year < 2025:
        assert source["comparison"]["unresolved_requirements"] == ["comparison_compatibility"]
    record: dict[str, Any] = {}
    answer = ask_revenue(source, f"What was revenue in FY{year}?", propose, record=record)
    assert answer["status"] == "answered", answer
    fact = answer["fact"]
    assert fact["status"] == "verified"
    for field in ("raw_amount", "normalized_amount", "currency", "scale", "scope"):
        assert fact[field] == expected[field]
    assert fact["reporting_period"] == {
        "kind": "annual", "fiscal_year": year, "start": expected["start"], "end": expected["end"],
    }
    assert fact["inline_xbrl"]["context_id"] == expected["inline_context"]
    assert fact["inline_xbrl"]["fact_element_id"] == expected["inline_id"]
    assert byte_offset(original, fact["locators"]["inline_fact"]) == expected["original_byte_offset"]
    revenue = answer["citations"][0]
    value, context = revenue["locator"], revenue["context_locators"]
    assert (value["table"], value["row"], value["cell"]) == (
        review["dom_table"], review["dom_row"], expected["dom_cell"],
    )
    assert byte_offset(original, context["metric_label"]) == review["label_cell_byte"]
    header, = expected["header_cells"]
    cell = context["year_header"]
    assert (cell["table"], cell["row"], cell["cell"], byte_offset(original, cell)) == (
        review["dom_table"], header["row"], header["cell"], header["byte"],
    )
    caption = context["annual_header"]
    assert (caption["table"], caption["row"], caption["cell"]) == (review["dom_table"], 2, 3)
    excerpts = reopen(original, source, answer)
    assert set(excerpts["revenue"].splitlines()) >= {
        review["statement_title"], review["row_label"], "URBAN OUTFITTERS, INC.",
        "Fiscal Year Ended January 31,", header["text"], "(in thousands, except share and per share data)",
        "$", "iso4217:USD", expected["start"], expected["end"],
    }
    assert excerpts["revenue"].splitlines()[-1] == expected["raw_amount"]
    notes = {
        "note-2-fiscal-year": "All references to fiscal years of the Company refer to the fiscal years ended",
        "note-2-consolidation": "All intercompany transactions and accounts have been eliminated",
        "note-2-accounting-estimates": "accounting principles generally accepted in the United States",
        "note-2-revenue": "Revenue is recognized net of estimated customer returns",
        "note-2-sales-returns": "sales return reserve for estimated product returns",
        "note-2-shipping": "includes shipping and handling revenues in net sales",
        "note-2-currency": "translated into U.S. dollars",
        "note-3-contract-revenue": "Contract liabilities represent unearned revenue",
        "note-17-segment-reporting": "Eliminated from Wholesale segment net sales were intercompany sales",
    }
    for citation_id, text in notes.items():
        assert text in excerpts[citation_id]
    replay_source = standalone_revenue_evidence(filing_inventory(original), metadata, year, year + 1)
    replayed = replay_revenue(replay_source, json.loads(json.dumps(record)))
    assert replayed == answer
    assert reopen(original, replay_source, replayed) == excerpts


def test_urban_outfitters_absence_reopens_shared_caption_and_all_year_cells() -> None:
    original, metadata, question, review = preserved_case("URBN-2022")
    source, answer = lookup(original, metadata, question["fiscal_year"])
    assert answer["reason"] == "absent"
    excerpt = reopen(original, source, answer)["statement-periods"]
    assert "Fiscal Year Ended January 31," in excerpt.splitlines()
    assert set(excerpt.splitlines()) >= {
        str(observation["fiscal_year"]) for observation in review["observations"]
    }


def test_synthetic_reordered_contract_disclosure_still_reopens_the_supporting_paragraph() -> None:
    original, metadata, _, _ = preserved_case("URBN-2022")
    liabilities = original.index(b"Contract liabilities represent unearned revenue")
    start = original.rindex(b"<p ", 0, liabilities)
    stop = original.index(b"</p>", liabilities) + len(b"</p>")
    reference = original.index(b"See Note 17,", stop)
    reference_end = original.index(b"</p>", reference) + len(b"</p>")
    changed = original[:start] + original[stop:reference_end] + original[start:stop] + original[reference_end:]
    source = standalone_revenue_evidence(filing_inventory(changed), metadata, 2024, 2025)
    answer = ask_revenue(source, "What was revenue in FY2024?", propose)
    assert answer["status"] == "answered", answer
    excerpt = reopen(changed, source, answer)["note-3-contract-revenue"]
    assert "Contract liabilities represent unearned revenue" in excerpt
    assert "See Note 17," in excerpt


@pytest.mark.parametrize(("line", "old", "new", "gap", "affected"), [
    (4423, b"in thousands", b"in unspecified units", "currency or scale declaration is unsupported", {2023, 2024, 2025}),
    (4423, b"in thousands", b"in millions", "scale conflicts with the visible statement scale", {2023, 2024, 2025}),
    (4466, b">$</span>", b"></span>", "lacks an unambiguous dollar currency marker", {2024}),
    (4466, b">$</span>", b">CAD</span>", "lacks an unambiguous dollar currency marker", {2024}),
    (4467, b' unitRef="U_USD"', b"", "currency unit does not resolve uniquely", {2024}),
    (11, b'id="U_USD"><xbrli:measure>iso4217:USD', b'id="U_USD"><xbrli:measure>iso4217:CAD',
     "USD inline XBRL unit", {2023, 2024, 2025}),
    (4467, b' scale="3"', b"", "scale conflicts with the visible statement scale", {2024}),
    (6016, b"ending January 31 of each year", b"ending January 30 of each year",
     "applicable policy for Fiscal Year-End", {2023, 2024, 2025}),
    (6016, b"All intercompany transactions and accounts have been eliminated",
     b"All intercompany transactions and accounts have been retained",
     "applicable policy for Principles of Consolidation", {2023, 2024, 2025}),
    (6117, b"Revenue is recognized net of estimated customer returns.", b"Revenue includes estimated customer returns.",
     "applicable policy for Revenue Recognition", {2023, 2024, 2025}),
    (6121, b"The Company records a sales return reserve", b"The Company never records a sales return reserve",
     "applicable policy for Sales Return Reserve", {2023, 2024, 2025}),
    (6121, b"The Company includes shipping and handling revenues", b"The Company never includes shipping and handling revenues",
     "applicable policy for Shipping and Handling Revenues and Costs", {2023, 2024, 2025}),
    (6121, b"includes shipping and handling revenues in net sales and",
     b"includes shipping and handling revenues in net sales only for fiscal 2025. The Company includes",
     "do not establish coverage for this reporting period", {2023, 2024}),
    (9970, b". Segment Reporting", b". Other Disclosures",
     "Missing or ambiguous contract revenue or segment disclosures", {2023, 2024, 2025}),
    (10729, b"Eliminated from Wholesale segment cost of sales were intercompany charges of ",
     b"This disclosure applies only to fiscal 2025. Eliminated from Wholesale segment cost of sales were intercompany charges of ",
     "do not establish coverage for this reporting period", {2023, 2024}),
    (10729, b"Eliminated from Wholesale segment cost of sales were intercompany charges of ",
     b"Consolidated net sales for FY2024 were reported on a different accounting basis. "
     b"Eliminated from Wholesale segment cost of sales were intercompany charges of ",
     "qualifies the revenue basis for this fiscal year", {2024}),
], ids=[
    "missing-scale-declaration", "conflicting-scale-declaration", "missing-dollar-marker", "conflicting-dollar-marker",
    "missing-inline-unit", "conflicting-inline-unit", "missing-inline-scale", "conflicting-fiscal-year-note",
    "conflicting-consolidation-note", "incomplete-recognition-policy", "contradictory-sales-returns",
    "contradictory-shipping-policy", "shipping-policy-limited-to-one-year", "missing-segment-heading",
    "limited-note-coverage", "qualified-revenue-basis",
])
def test_synthetic_evidence_gap_withholds_only_affected_years(
    line: int, old: bytes, new: bytes, gap: str, affected: set[int],
) -> None:
    original, metadata, _, _ = preserved_case("URBN-2022")
    lines = original.splitlines(keepends=True)
    assert lines[line - 1].count(old) == 1
    lines[line - 1] = lines[line - 1].replace(old, new)
    changed = b"".join(lines)
    for year in sorted(affected):
        source, answer = lookup(changed, metadata, year)
        assert answer["reason"] == "unverified"
        assert gap in answer["message"]
        assert answer["citations"] == []
        assert {fact["reporting_period"]["fiscal_year"] for fact in source["facts"]
                if fact["status"] == "verified"} == {2023, 2024, 2025} - affected


@pytest.mark.parametrize(("old", "new", "gap"), [
    (b"2023-01-31", b"2023-01-30", "inline XBRL period conflicts with the displayed fiscal year-end"),
    (b"2022-02-01", b"2022-02-02", "Inline XBRL duration conflicts"),
], ids=["conflicting-end", "conflicting-oldest-start"])
def test_synthetic_inline_period_conflict_withholds_affected_year(old: bytes, new: bytes, gap: str) -> None:
    original, metadata, _, review = preserved_case("URBN-2022")
    oldest = review["observations"][-1]
    start = original.index(f'<xbrli:context id="{oldest["inline_context"]}"'.encode())
    end = original.index(b"</xbrli:context>", start)
    context = original[start:end]
    assert context.count(old) == 1
    changed = original[:start] + context.replace(old, new) + original[end:]
    source, answer = lookup(changed, metadata, 2023)
    assert answer["reason"] == "unverified"
    assert gap in answer["message"]
    assert answer["citations"] == []
    assert {fact["reporting_period"]["fiscal_year"] for fact in source["facts"]
            if fact["status"] == "verified"} == {2024, 2025}
    _, absent_year = lookup(changed, metadata, 2022)
    assert absent_year["reason"] == "unverified"
    assert absent_year["citations"] == []
