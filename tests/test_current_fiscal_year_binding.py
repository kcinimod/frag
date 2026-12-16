"""Exercise current fiscal-year binding with synthetic original statement evidence."""

import json

import pytest

from frag.annual_periods import interpret_periods
from frag.annual_monetary_claims import interpret_money
from frag.citations import citation_text
from frag.filing_claims import ClaimCalls, position_reference
from frag.income_html import table_grid
from frag.lookup import _lookup_citations
from frag.revenue_selection import filing_inventory

from test_original_cell_periods import MIXED_CAPTION, standalone_statement


@pytest.mark.parametrize("control", [
    "valid", "adjacent_request", "wrong_column", "conflicting_year", "wrong_focus_interval", "wrong_amount",
])
def test_current_fiscal_year_focus_corroborates_only_the_verified_original_interval(control: str) -> None:
    text = standalone_statement(f"<div>{MIXED_CAPTION}</div>")
    if control == "wrong_column":
        text = text.replace("<td>February 3,</td>", "<td>February 4,</td>")
    if control == "conflicting_year":
        text += "<div>Fiscal 2024 ended on February 3, 2024.</div>"
    if control == "wrong_focus_interval":
        start = text.index('<xbrli:context id="current">')
        stop = text.index("</xbrli:context>", start) + len("</xbrli:context>")
        text += text[start:stop].replace('id="current"', 'id="focus"').replace("2023-01-29", "2023-01-30")
        text = text.replace('name="dei:DocumentFiscalYearFocus" contextRef="current"',
                            'name="dei:DocumentFiscalYearFocus" contextRef="focus"')
    if control == "wrong_amount":
        text = text.replace('scale="6">12</ix:nonFraction>', 'scale="6" sign="-">12</ix:nonFraction>')

    original = text.encode()
    inventory = filing_inventory(original)
    digest = inventory.original_sha256
    table, = inventory.document.visible_tables
    rows = [row.cells for row in table_grid(table)]
    label = rows[4][0]
    source = {
        "source_hash": digest, "source_id": f"sha256:{digest}", "provenance": {"kind": "synthetic"},
        "form": "10-K", "filing_date": "2024-03-01", "source_url": None,
    }

    def nominate(stage, payload):
        if stage != "period-scoped-interval-chains":
            return '{"claims":[]}'
        evidence = json.loads(payload["messages"][1]["content"])
        return json.dumps({"claims": [
            {"target": key, "kind": "annual_period", "sources": chain} for key, chain in evidence["columns"].items()
        ]})

    result, _ = interpret_periods(
        inventory, table, rows, label, source, nominate, scoped_interval_headers=True,
        revised_claims=True, recover_fiscal_year_names=True, bind_current_fiscal_year=True,
        requested_year=2022 if control == "adjacent_request" else 2023,
    )
    if control not in {"valid", "adjacent_request"}:
        assert result["facts"] == []
        return

    fact, = result["facts"]
    assert fact["reporting_period"] == {"kind": "annual", "fiscal_year": 2023, "start": "2023-01-29", "end": "2024-02-03"}
    assert fact["locators"]["value"]["row"] == 5
    assert fact["locators"]["value"]["cell"] == 2
    assert fact["normalized_amount"] == "12000000"
    assert fact["status"] == "provisional"
    assert "applicable_notes" in fact["unresolved_requirements"]
    revenue, name = _lookup_citations(fact)
    assert "February 3," in citation_text(original, digest, revenue)
    assert "FY2023" in citation_text(original, digest, name)


@pytest.mark.parametrize("foreign_marker", [False, True])
def test_monetary_review_binds_a_separate_marker_to_its_adjacent_revenue_cell(foreign_marker: bool) -> None:
    original = standalone_statement("").replace(
        '<td colspan="2">Fiscal Years Ending</td>',
        '<td colspan="4">Fiscal Years Ending</td>',
    ).replace(
        "<td>February 3,</td><td>January 28,</td>",
        "<td></td><td>February 3,</td><td></td><td>January 28,</td>",
    ).replace(
        "<td>2024</td><td>2023</td>", "<td></td><td>2024</td><td></td><td>2023</td>",
    ).replace(
        "<tr><td></td><td></td><td></td></tr>", f"<tr><td>{MIXED_CAPTION}</td></tr>",
    ).replace(
        '<td><ix:nonFraction name="us-gaap:Revenues"', '<td>$</td><td><ix:nonFraction name="us-gaap:Revenues"',
    ).encode()
    inventory = filing_inventory(original)
    table, = inventory.document.visible_tables
    rows = [row.cells for row in table_grid(table)]
    label, currency, value, adjacent_currency, _ = rows[4]
    header = rows[2][2]
    target = position_reference(value.cell.locator())
    currency_id = position_reference(currency.cell.locator())
    adjacent_id = position_reference(adjacent_currency.cell.locator())

    def nominate(stage, payload):
        evidence = json.loads(payload["messages"][1]["content"])
        if stage == "money-review":
            return json.dumps({"claims": [target]})
        eligible = evidence["targets"][target]
        assert currency_id in eligible["currency_sources"]
        assert adjacent_id not in eligible["currency_sources"]
        scale_id, = [ref for ref in eligible["scale_sources"] if evidence["sources"][ref]["text"] == MIXED_CAPTION]
        return json.dumps({"claims": [{
            "target": target, "scale_source": scale_id, "scale_text": MIXED_CAPTION, "scale": 1_000_000,
            "currency_source": adjacent_id if foreign_marker else currency_id, "currency_text": "$", "currency": "USD",
        }]})

    claims, _ = interpret_money(inventory.document, table, rows, label, {target: (value, header)}, ClaimCalls(nominate))
    if foreign_marker:
        assert claims == {}
    else:
        assert claims[target].currency_source == currency.locator(table, original_position=True)
