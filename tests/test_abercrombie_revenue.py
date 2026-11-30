"""Replay the opened Abercrombie & Fitch filing with the independent #77 review."""

import json
from typing import Any

import pytest

from frag.lookup import ask_revenue, replay_revenue
from frag.revenue_selection import filing_inventory, standalone_revenue_evidence
from test_buckle_revenue import reopen
from test_opened_absent_periods import block_sockets as block_sockets
from test_opened_absent_periods import byte_offset, lookup, preserved_case
from test_standalone_revenue_growth import propose


@pytest.mark.parametrize("year", [2022, 2023, 2024])
def test_abercrombie_verified_lookup_reopens_original_evidence_offline(year: int) -> None:
    original, metadata, _, review = preserved_case("ANF-2021")
    assert metadata["accession"] == "0001018840-25-000013"
    expected, = (fact for fact in review["observations"] if fact["fiscal_year"] == year)
    source = standalone_revenue_evidence(filing_inventory(original), metadata, year, year + 1)
    assert source["source_hash"] == "ea713b274b5faa0044061d90e4e11a3074255577de5b1b111822509f6dba17cc"
    assert source["comparison"]["unresolved_requirements"] == ["comparison_compatibility"]
    record: dict[str, Any] = {}
    answer = ask_revenue(source, f"What was revenue in FY{year}?", propose, record=record)
    assert answer["status"] == "answered", answer
    fact = answer["fact"]
    assert fact["status"] == "verified"
    assert fact["metric_label"] == review["row_label"]
    for field in ("raw_amount", "normalized_amount", "currency", "scale", "scope"):
        assert fact[field] == expected[field]
    assert fact["reporting_period"] == {
        "kind": "annual", "fiscal_year": year, "start": expected["start"], "end": expected["end"],
    }
    assert fact["inline_xbrl"]["context_id"] == expected["inline_context"]
    assert byte_offset(original, fact["locators"]["inline_fact"]) == expected["original_byte_offset"]
    revenue = answer["citations"][0]
    assert revenue["id"] == "revenue"
    assert (revenue["locator"]["table"], revenue["locator"]["row"], revenue["locator"]["cell"]) == (
        review["dom_table"], review["dom_row"], expected["dom_cell"],
    )
    context = revenue["context_locators"]
    assert byte_offset(original, context["metric_label"]) == review["label_cell_byte"]
    header, = expected["header_cells"]
    cell = context["year_header"]
    assert (cell["table"], cell["row"], cell["cell"], byte_offset(original, cell)) == (
        review["dom_table"], header["row"], header["cell"], header["byte"],
    )
    excerpts = reopen(original, source, answer)
    assert review["statement_title"] in excerpts["revenue"]
    assert header["text"] in excerpts["revenue"].splitlines()
    assert "Abercrombie & Fitch Co." in excerpts["revenue"]
    assert "iso4217:USD" in excerpts["revenue"]
    assert "(Thousands, except per share amounts)" in excerpts["revenue"]
    assert {expected["start"], expected["end"]} <= set(excerpts["revenue"].splitlines())
    assert excerpts["revenue"].splitlines()[-1] == expected["raw_amount"]
    assert "calendar year in which the fiscal year commences" in excerpts["note-2-fiscal-year"]
    assert str(expected["days"] // 7) in excerpts["note-2-fiscal-year"]
    policy_text = {
        "note-2-consolidation": "the Company has consolidated the operating results",
        "note-2-accounting-estimates": "U.S. generally accepted accounting principles",
        "note-2-currency": "the Company’s reporting currency",
        "note-2-revenue": "All revenues are recognized in net sales",
        "note-3-contract-liabilities": "gift card program and loyalty programs",
        "note-17-segment-reporting": "All intercompany revenues are eliminated in consolidation",
    }
    for citation_id, expected_text in policy_text.items():
        assert expected_text in excerpts[citation_id]
    for phrase in ("net of estimated returns", "gift card breakage", "redemption or expiration",
                   "wholesale arrangements", "franchise and license arrangements", "sales and indirect taxes"):
        assert phrase in excerpts["note-2-revenue"]

    replay_source = standalone_revenue_evidence(filing_inventory(original), metadata, year, year + 1)
    replayed = replay_revenue(replay_source, json.loads(json.dumps(record)))
    assert replayed == answer
    assert reopen(original, replay_source, replayed) == excerpts


@pytest.mark.parametrize(("label", "gap"), [
    (b"", "populated statement column is missing its fiscal year label"),
    (b"Fiscal 2023", "fiscal year labels are duplicated"),
], ids=["missing-label", "duplicate-label"])
def test_synthetic_explicit_label_conflict_withholds_lookup(label: bytes, gap: str) -> None:
    original, metadata, _, review = preserved_case("ANF-2021")
    header = review["observations"][-1]["header_cells"][0]["byte"]
    end = original.index(b"</td>", header)
    cell = original[header:end]
    assert cell.count(b"Fiscal 2022") == 1
    changed = original[:header] + cell.replace(b"Fiscal 2022", label) + original[end:]
    source, answer = lookup(changed, metadata, 2022)
    assert answer["reason"] == "unverified"
    assert gap in answer["message"]
    assert not answer["citations"]
    assert "statement_periods" not in source


@pytest.mark.parametrize(("old", "new", "gap"), [
    (b"2024-02-03", b"2024-02-10", "inline XBRL period conflicts with the displayed fiscal year-end"),
    (b"2023-01-29", b"2023-11-05", "Inline XBRL duration conflicts"),
], ids=["inconsistent-year-end", "shortened-inline-period"])
def test_synthetic_inline_conflict_withholds_affected_year(old: bytes, new: bytes, gap: str) -> None:
    original, metadata, _, _ = preserved_case("ANF-2021")
    start = original.index(b'<xbrli:context id="c-4"')
    end = original.index(b"</xbrli:context>", start)
    context = original[start:end]
    assert context.count(old) == 1
    source, answer = lookup(original[:start] + context.replace(old, new) + original[end:], metadata, 2023)
    assert answer["reason"] == "unverified"
    assert gap in answer["message"]
    assert not answer["citations"]
    assert {fact["reporting_period"]["fiscal_year"] for fact in source["facts"]
            if fact["status"] == "verified"} == {2022, 2024}


@pytest.mark.parametrize(("old", "new", "gap", "affected"), [
    (b">Fiscal Year<", b">Other Reporting Details<",
     "fiscal calendar disclosure could not be established", {2022, 2023, 2024}),
    (b"closest to January&#160;31. This typically", b"closest to January&#160;15. This typically",
     "fiscal calendar disclosure could not be established", {2022, 2023, 2024}),
    (b"as was the case in Fiscal 2023.", b"as was the case in Fiscal 2024.",
     "disclosed fiscal calendar conflicts", {2024}),
    (b"when control of the good is transferred", b"when cash is received",
     "applicable policy for Revenue Recognition", {2022, 2023, 2024}),
    (b">REVENUE RECOGNITION</ix:nonNumeric>", b">OTHER DISCLOSURES</ix:nonNumeric>",
     "Missing or ambiguous numbered revenue or segment disclosures", {2022, 2023, 2024}),
    (b"on the basis of the segment that fulfills the order", b"using a basis unspecified here",
     "basis for the disaggregated net sales", {2022, 2023, 2024}),
    (b"All intercompany revenues are eliminated in consolidation",
     b"All intercompany revenues are retained in consolidation",
     "elimination of intercompany revenues", {2022, 2023, 2024}),
    (b"loyalty programs for Fiscal 2024, Fiscal 2023, and Fiscal 2022:",
     b"loyalty programs for Fiscal 2024 and Fiscal 2023:",
     "do not establish coverage for this reporting period", {2022}),
    (b"revenue recognition.</span></div></ix:continuation>",
     b"revenue recognition.</span></div></ix:continuation>"
     b"<div>The contract liabilities disclosure in this note applies only to Fiscal 2024.</div>",
     "do not establish coverage for this reporting period", {2022, 2023}),
    (b"revenue recognition.</span></div></ix:continuation>",
     b"revenue recognition.</span></div></ix:continuation>"
     b"<div>The contract liabilities disclosure in this note applies exclusively to Fiscal 2024.</div>",
     "do not establish coverage for this reporting period", {2022, 2023}),
    (b"revenue recognition.</span></div></ix:continuation>",
     b"revenue recognition.</span></div></ix:continuation>"
     b"<div>Only Fiscal 2024 is covered by the contract liabilities disclosure in this note.</div>",
     "do not establish coverage for this reporting period", {2022, 2023}),
    (b"including sales and indirect taxes, in net sales.", b"including sales and indirect taxes, in net sales. "
     b"The revenue policy described in this section applies only to Fiscal 2024.",
     "do not establish coverage for this reporting period", {2022, 2023}),
    (b"including sales and indirect taxes, in net sales.", b"including sales and indirect taxes, in net sales. "
     b"Consolidated net sales for Fiscal 2023 were reported on a different accounting basis.",
     "qualifies the revenue basis for this fiscal year", {2023}),
], ids=["missing-calendar", "conflicting-calendar-rule", "conflicting-week-disclosure",
        "missing-recognition-basis", "missing-note", "missing-segment-basis", "conflicting-segment-basis",
        "incomplete-note-coverage", "separate-note-coverage-restriction", "exclusive-note-coverage",
        "inverted-note-coverage", "policy-limited-to-one-year", "inapplicable-revenue-basis"])
def test_synthetic_disclosures_withhold_affected_amount(
    old: bytes, new: bytes, gap: str, affected: set[int],
) -> None:
    original, metadata, _, _ = preserved_case("ANF-2021")
    start = original.index(b">SUMMARY OF SIGNIFICANT ACCOUNTING POLICIES</ix:nonNumeric>")
    body = original[start:]
    assert body.count(old) == 1
    changed = original[:start] + body.replace(old, new)
    for year in sorted(affected):
        source, answer = lookup(changed, metadata, year)
        assert answer["reason"] == "unverified"
        assert gap in answer["message"]
        assert not answer["citations"]
        assert {fact["reporting_period"]["fiscal_year"] for fact in source["facts"]
                if fact["status"] == "verified"} == {2022, 2023, 2024} - affected


def test_synthetic_missing_contract_revenue_table_withholds_lookup() -> None:
    original, metadata, _, _ = preserved_case("ANF-2021")
    caption = original.index(b"The following table details recognized revenue associated with")
    start = original.index(b"<table", caption)
    end = original.index(b"</table>", start) + len(b"</table>")
    _, answer = lookup(original[:start] + original[end:], metadata, 2022)
    assert answer["reason"] == "unverified"
    assert "Note 3 does not establish the periods covered by the contract revenue table" in answer["message"]
    assert not answer["citations"]
