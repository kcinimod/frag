"""Replay the opened American Eagle Outfitters 10-K through standalone rules."""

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
def test_american_eagle_verified_lookup_reopens_original_evidence_offline(year: int) -> None:
    original, metadata, _, review = preserved_case("AEO-2021")
    assert metadata["accession"] == "0000950170-25-042746"
    expected, = (fact for fact in review["observations"] if fact["fiscal_year"] == year)
    source = standalone_revenue_evidence(filing_inventory(original), metadata, year, year + 1)
    assert source["source_hash"] == "6bce6ab062d0f9613b48199beecb3059a4c8998ffce281998fabb71588afbdb5"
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

    excerpts = reopen(original, source, answer)
    revenue = answer["citations"][0]
    assert revenue["id"] == "revenue"
    assert (revenue["locator"]["table"], revenue["locator"]["row"], revenue["locator"]["cell"]) == (
        review["dom_table"], review["dom_row"], expected["dom_cell"],
    )
    assert byte_offset(original, fact["locators"]["inline_fact"]) == expected["original_byte_offset"]
    context = revenue["context_locators"]
    for key, header in zip(("date_prefix", "year_header"), expected["header_cells"], strict=True):
        cell = context[key]
        assert (cell["table"], cell["row"], cell["cell"], byte_offset(original, cell)) == (
            review["dom_table"], header["row"], header["cell"], header["byte"],
        )
        assert header["text"] in excerpts["revenue"].splitlines()
    assert byte_offset(original, context["metric_label"]) == review["label_cell_byte"]
    assert review["statement_title"] in excerpts["revenue"]
    assert review["row_label"] in excerpts["revenue"]
    assert "Filing fiscal year focus · FY2024" in excerpts["revenue"]
    assert "(In thousands, except per share amounts)" in excerpts["revenue"]
    assert "iso4217:USD" in excerpts["revenue"]
    assert {expected["start"], expected["end"]} <= set(excerpts["revenue"].splitlines())
    assert excerpts["revenue"].splitlines()[-1] == expected["raw_amount"]

    prefix, calendar_year = expected["header_cells"]
    weeks = expected["days"] // 7
    calendar_text = f'Fiscal {year}" refers to the {weeks}-week period ended {prefix["text"]} {calendar_year["text"]}'
    assert calendar_text in excerpts["note-2-fiscal-year"].replace("”", '"')
    note_text = {
        "note-2-consolidation": "All intercompany transactions and balances have been eliminated",
        "note-2-accounting-estimates": "generally accepted in the U.S. of America",
        "note-2-currency": "USD",
        "note-2-sales-returns": "net of estimated and actual sales returns",
        "note-2-credit-cards": "a component of total net revenue",
        "note-2-loyalty": "when the reward is redeemed or when the points expire",
        "note-2-revenue": "Sales tax collected from customers is excluded",
    }
    for citation_id, expected_text in note_text.items():
        assert expected_text in excerpts[citation_id]
    for phrase in ("customer receipt date", "Shipping and handling", "royalty revenue", "services are performed"):
        assert phrase in excerpts["note-2-revenue"]

    replay_source = standalone_revenue_evidence(filing_inventory(original), metadata, year, year + 1)
    replayed = replay_revenue(replay_source, json.loads(json.dumps(record)))
    assert replayed == answer
    assert reopen(original, replay_source, replayed) == excerpts


@pytest.mark.parametrize(("header_index", "old", "new", "gap"), [
    (0, b">February 3,<", b"><", "needs a month/day cell"),
    (1, b">2024<", b"><", "needs a month/day cell"),
    (0, b'colspan="2"', b'colspan="1"', "do not align by column"),
    (1, b">2024<", b">2025<", "split fiscal date headers are incomplete or conflicting"),
], ids=["missing-month-day", "missing-year", "shifted-column", "conflicting-year"])
def test_synthetic_split_headers_withhold_unverified_amount(
    header_index: int, old: bytes, new: bytes, gap: str,
) -> None:
    original, metadata, _, review = preserved_case("AEO-2021")
    observed, = (fact for fact in review["observations"] if fact["fiscal_year"] == 2023)
    start = observed["header_cells"][header_index]["byte"]
    end = original.index(b"</td>", start)
    cell = original[start:end]
    assert cell.count(old) == 1
    source, answer = lookup(original[:start] + cell.replace(old, new) + original[end:], metadata, 2023)
    assert answer["reason"] == "unverified"
    assert gap in answer["message"]
    assert answer["citations"] == []
    assert "statement_periods" not in source


def test_synthetic_inline_scale_conflict_withholds_only_the_affected_amount() -> None:
    original, metadata, _, review = preserved_case("AEO-2021")
    observed, = (fact for fact in review["observations"] if fact["fiscal_year"] == 2023)
    start = observed["original_byte_offset"]
    end = original.index(b">", start)
    tag = original[start:end]
    assert tag.count(b'scale="3"') == 1
    changed = original[:start] + tag.replace(b'scale="3"', b'scale="6"') + original[end:]
    source, answer = lookup(changed, metadata, 2023)
    assert answer["reason"] == "unverified"
    assert "Inline XBRL scale conflicts" in answer["message"]
    assert answer["citations"] == []
    assert {fact["reporting_period"]["fiscal_year"] for fact in source["facts"]
            if fact["status"] == "verified"} == {2022, 2024}


@pytest.mark.parametrize(("old", "new", "gap", "affected"), [
    (b"53-week period ended February 3, 2024.", b"52-week period ended February 3, 2024.",
     "disclosed fiscal calendar conflicts", {2023}),
    (b'Fiscal 2027" refers to the 52-week period that will end', b'Fiscal 2023" refers to the 52-week period that will end',
     "disclosed fiscal calendar conflicts", {2023}),
    (b"Our fiscal year is a 52- or 53-week year", b"Our fiscal year is a calendar year",
     "fiscal calendar disclosure could not be established", {2022, 2023, 2024}),
    (b"The Company recognizes revenue pursuant to ASC 606.", b"The Company reports the following details.",
     "applicable policy for Revenue Recognition", {2022, 2023, 2024}),
    (b"is recognized as the services are performed.", b"is recognized as the services are performed. "
     b"Consolidated revenue for fiscal 2023 was reported on a different accounting basis.",
     "qualifies the revenue basis for this fiscal year", {2023}),
    (b"is recognized as the services are performed.", b"is recognized as the services are performed. "
     b"The revenue recognition policy described in this section applies only to fiscal 2024.",
     "do not establish coverage for this reporting period", {2022, 2023}),
    (b"is recognized as the services are performed.", b"is recognized as the services are performed. "
     b"The revenue recognition policy described in this section is only applicable to fiscal 2024.",
     "do not establish coverage for this reporting period", {2022, 2023}),
    (b"is recognized as the services are performed.", b"is recognized as the services are performed. "
     b"The revenue recognition policy described in this section applies only for fiscal 2024.",
     "do not establish coverage for this reporting period", {2022, 2023}),
    (b"is recognized as the services are performed.", b"is recognized as the services are performed. "
     b"The revenue recognition policy described in this section does not apply to fiscal 2023.",
     "do not establish coverage for this reporting period", {2023}),
], ids=["conflicting-calendar", "conflicting-forecast", "missing-calendar", "missing-recognition-basis",
        "inapplicable-revenue-basis", "policy-limited-to-one-year", "only-applicable-to-one-year",
        "applies-only-for-one-year", "policy-excludes-one-year"])
def test_synthetic_numbered_disclosures_withhold_unverified_amount(
    old: bytes, new: bytes, gap: str, affected: set[int],
) -> None:
    original, metadata, _, _ = preserved_case("AEO-2021")
    start = original.index(b">2.  Summary of Significant Accounting Policies<")
    notes = original[start:]
    assert notes.count(old) == 1
    changed = original[:start] + notes.replace(old, new)
    for year in sorted(affected):
        source, answer = lookup(changed, metadata, year)
        assert answer["reason"] == "unverified"
        assert gap in answer["message"]
        assert answer["citations"] == []
        assert {fact["reporting_period"]["fiscal_year"] for fact in source["facts"]
                if fact["status"] == "verified"} == {2022, 2023, 2024} - affected
