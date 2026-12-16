"""Exercise current fiscal-year binding with synthetic original statement evidence."""

from dataclasses import replace
import json

import pytest

from frag.annual_periods import interpret_periods
from frag.annual_monetary_claims import _resolve_reference, interpret_money
from frag.citations import citation_text
from frag.collection import _parent_citation
from frag.filing_claims import ClaimCalls, position_reference
from frag.income_html import table_grid
from frag.lookup import _lookup_citations
from frag.revenue_selection import filing_inventory
from frag.store import SourceError

from test_original_cell_periods import MIXED_CAPTION, standalone_statement


@pytest.mark.parametrize(("layout", "mismatch"), [
    ("shared_dates", False), ("shared_dates", True),
    ("fiscal_names", False), ("fiscal_names", True),
])
def test_model_period_reopens_shared_annual_headings(layout: str, mismatch: bool) -> None:
    if layout == "shared_dates":
        date_caption = "June 30, 2024 and 2022" if mismatch else "June 30, 2024 and 2023"
        text = standalone_statement(f"<div>For the Years Ended {date_caption}</div>")
        text = text.replace("<tr><td></td><td></td><td></td></tr>", f"<tr><td>{MIXED_CAPTION}</td></tr>", 1)
        for before, after in [
            ("2024-02-03", "2024-06-30"), ("2023-01-29", "2023-07-01"),
            ("2023-01-28", "2023-06-30"), ("2022-01-30", "2022-07-01"),
            ('contextRef="current">2023', 'contextRef="current">2024'),
        ]:
            text = text.replace(before, after)
        text = text.replace("Fiscal Years Ending", "")
        expected = {2024: "12000000"}
    else:
        prior_year = 2021 if mismatch else 2022
        text = standalone_statement(f"<div>{MIXED_CAPTION}</div>").replace("Fiscal Years Ending", "FISCAL YEAR")
        text = text.replace("<td>2024</td><td>2023</td>", "<td>2023</td><td>2022</td>")
        text += ("<div>The Company's fiscal year is a 52 or 53 week period. "
                 f"All references herein to ‘2023,’ and ‘{prior_year},’ mean the fiscal years ended "
                 "February 3, 2024 and January 28, 2023, respectively.</div>")
        expected = {2023: "12000000", 2022: "9000000"}
    text = text.replace("<td>February 3,</td><td>January 28,</td>", "<td></td><td></td>")
    inventory = filing_inventory(text.encode())
    table, = inventory.document.visible_tables
    heading = next(block for block in inventory.document.blocks if block.text == "Consolidated Statements of Income")
    table = replace(table, heading=heading)
    rows = [row.cells for row in table_grid(table)]

    def nominate(stage, payload):
        if stage != "period-scoped-interval-chains":
            return '{"claims":[]}'
        evidence = json.loads(payload["messages"][1]["content"])
        return json.dumps({"claims": [
            {"target": target, "kind": "annual_period", "sources": chain}
            for target, chain in evidence["columns"].items()
        ]})

    result, _ = interpret_periods(
        inventory, table, rows, rows[4][0], {
            "source_hash": inventory.original_sha256, "source_id": f"sha256:{inventory.original_sha256}",
            "provenance": {"kind": "synthetic"}, "form": "10-K", "filing_date": "2024-08-01", "source_url": None,
        }, nominate, revised_claims=True, scoped_interval_headers=True,
        recover_fiscal_year_names=True, bind_current_fiscal_year=True,
    )
    facts = {fact["reporting_period"]["fiscal_year"]: fact["normalized_amount"] for fact in result["facts"]}
    if mismatch and layout == "fiscal_names":
        assert facts == {2023: "12000000"}
    else:
        assert facts == ({} if mismatch else expected), result["diagnostics"]
    if not mismatch:
        fact = result["facts"][0]
        citation = _parent_citation(fact)
        assert MIXED_CAPTION in citation_text(text.encode(), inventory.original_sha256, citation)
        context = citation["table_locators"]
        citation["table_locators"] = context | {"unit_header": context["statement_heading"]}
        with pytest.raises(SourceError, match="verified locators"):
            citation_text(text.encode(), inventory.original_sha256, citation)


@pytest.mark.parametrize("layout", ["explicit_intervals", "last_weekday"])
@pytest.mark.parametrize("control", ["valid", "wrong_interval", "policy_declined"])
def test_week_based_year_columns_require_original_policy_and_model_agreement(layout: str, control: str) -> None:
    text = standalone_statement(f"<div>{MIXED_CAPTION}</div>")
    text = text.replace("<td>February 3,</td><td>January 28,</td>", "<td></td><td></td>")
    if layout == "explicit_intervals":
        text = text.replace("Fiscal Years Ending", "Fiscal Year")
        text = text.replace("<td>2024</td><td>2023</td>", "<td>2023</td><td>2022</td>")
        start = "January 30, 2023" if control == "wrong_interval" else "January 29, 2023"
        policy = (
            "The Company operates on a 52/53-week fiscal year ending on the Saturday closest to January 31. "
            f'References to "fiscal year 2023" or "fiscal 2023" refer to the period from {start} to '
            'February 3, 2024, which consists of a 53-week year. References to "fiscal year 2022" or '
            '"fiscal 2022" refer to the period from January 30, 2022 to January 28, 2023, which consists of a 52-week year.'
        )
        expected = {2023: "12000000", 2022: "9000000"}
    else:
        text = text.replace("Fiscal Years Ending", "For the Fiscal Years Ended May")
        for before, after in (
            ("2024-02-03", "2024-05-26"), ("2023-01-29", "2023-05-29"),
            ("2023-01-28", "2023-05-28"), ("2022-01-30", "2022-05-30"),
            ('contextRef="current">2023', 'contextRef="current">2024'),
        ):
            text = text.replace(before, after)
        weeks = 53 if control == "wrong_interval" else 52
        policy = (
            "Fiscal Year - The fiscal year of Example Corporation (the Company) ends the last Sunday in May. "
            f"The fiscal years for the consolidated financial statements presented consist of a {weeks}-week "
            "period for fiscal 2024 and 2023."
        )
        expected = {2024: "12000000", 2023: "9000000"}
    text += f"<div>{policy}</div>"
    inventory = filing_inventory(text.encode())
    table, = inventory.document.visible_tables
    rows = [row.cells for row in table_grid(table)]
    stages = []

    def nominate(stage, payload):
        stages.append(stage)
        evidence = json.loads(payload["messages"][1]["content"])
        if stage == "period-scoped-calendar-policy":
            return json.dumps({"claims": list(evidence) if control != "policy_declined" else []})
        if stage == "period-scoped-interval-chains":
            return json.dumps({"claims": [
                {"target": target, "kind": "annual_period", "sources": chain}
                for target, chain in evidence["columns"].items()
            ]})
        return '{"claims":[]}'

    result, _ = interpret_periods(
        inventory, table, rows, rows[4][0], {
            "source_hash": inventory.original_sha256, "source_id": f"sha256:{inventory.original_sha256}",
            "provenance": {"kind": "synthetic"}, "form": "10-K", "filing_date": "2024-08-01", "source_url": None,
        }, nominate, revised_claims=True, scoped_interval_headers=True,
        recover_fiscal_year_names=True, bind_current_fiscal_year=True,
    )
    facts = {fact["reporting_period"]["fiscal_year"]: fact["normalized_amount"] for fact in result["facts"]}
    assert facts == (expected if control == "valid" else {}), result["diagnostics"]
    assert ("period-scoped-calendar-policy" in stages) == (control != "wrong_interval")


@pytest.mark.parametrize("control", [
    "valid", "adjacent_request", "wrong_column", "conflicting_year", "wrong_focus_interval", "wrong_amount",
    "explicit_issuer_names", "omitted_month_day",
])
def test_current_fiscal_year_focus_corroborates_only_the_verified_original_interval(control: str) -> None:
    text = standalone_statement(f"<div>{MIXED_CAPTION}</div>")
    if control == "wrong_column":
        text = text.replace("<td>February 3,</td>", "<td>February 4,</td>")
    if control == "conflicting_year":
        text += "<div>Fiscal 2024 ended on February 3, 2024.</div>"
    if control == "explicit_issuer_names":
        text += ("<div>Our fiscal years ended February 3, 2024 and January 28, 2023, are referred to herein "
                 "as fiscal 2024 and fiscal 2023, respectively.</div>")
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
        if control == "explicit_issuer_names" and stage == "period-names-1":
            evidence = json.loads(payload["messages"][1]["content"])
            source_ref, = [key for key, value in evidence.items() if value["text"].startswith("Our fiscal years ended")]
            return json.dumps({"claims": [source_ref]})
        if stage != "period-scoped-interval-chains":
            return '{"claims":[]}'
        evidence = json.loads(payload["messages"][1]["content"])
        columns = evidence["columns"]
        if control == "omitted_month_day":
            assert all(len(chain) == 3 for chain in columns.values())
            columns = {key: [chain[0], chain[-1]] for key, chain in columns.items()}
        return json.dumps({"claims": [
            {"target": key, "kind": "annual_period", "sources": chain} for key, chain in columns.items()
        ]})

    result, _ = interpret_periods(
        inventory, table, rows, label, source, nominate, scoped_interval_headers=True,
        revised_claims=True, recover_fiscal_year_names=True, bind_current_fiscal_year=True,
        requested_year={"adjacent_request": 2022, "explicit_issuer_names": 2024}.get(control, 2023),
    )
    if control == "explicit_issuer_names":
        assert {fact["reporting_period"]["fiscal_year"]: fact["normalized_amount"] for fact in result["facts"]} == {
            2024: "12000000", 2023: "9000000",
        }
        discrepancy = result["facts"][0]["cover_discrepancy"]
        assert discrepancy["fiscal_year"] == 2024 and discrepancy["cover_fiscal_year"] == 2023
        return
    if control not in {"valid", "adjacent_request", "omitted_month_day"}:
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


def test_money_reference_requires_a_unique_full_caption_quote() -> None:
    quote = "($ in millions, except per share data)"
    short = "(in millions, except per share data)"
    sources = {"1:1": {"text": quote}, "1:2": {"text": quote}}
    assert _resolve_reference(short, quote, ["1:1"], sources) == "1:1"
    assert _resolve_reference(short, short, ["1:1"], sources) is None
    assert _resolve_reference(short, quote, ["1:1", "1:2"], sources) is None
