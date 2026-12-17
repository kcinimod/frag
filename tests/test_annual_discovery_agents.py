"""Exercise annual observation discovery against the preserved Forestar 10-K."""

import gzip
import json
from pathlib import Path
from time import monotonic
from typing import Any

import pytest

from frag.annual_discovery_agents import discover_annual_observation
from frag.citations import citation_text
from frag.lookup import _lookup_citations
from frag.revenue_selection import FilingInventory, filing_inventory, run_rules
from frag.trace import QuestionTrace

from test_original_cell_periods import MIXED_CAPTION, standalone_statement

AMOUNT_REF = "8:558974"
YEAR_REF = "8:557107"
SCALE_REF = "8:558214"


@pytest.mark.parametrize("layout", ["shares", "dollars", "wrong_year", "declined"])
def test_percentage_only_revenue_breakdown_can_explain_a_withholding(layout: str) -> None:
    from frag.annual_disclosure_agents import percentage_breakdown
    from frag.citations import disclosure_span_text
    from frag.filing_claims import ClaimCalls

    period = "December 31, 2023" if layout == "wrong_year" else "December 31, 2024"
    units = "$" if layout == "dollars" else "%"
    original = (
        "<html><body><table><tr><td>Primary statement</td></tr></table>"
        "<p>The following table presents the percentage of net sales by product category.</p>"
        f'<table><tr><td></td><td colspan="2">{period}</td></tr>'
        f"<tr><td>Equipment</td><td>70.0</td><td>{units}</td></tr>"
        "<tr><td>Supplies</td><td>30.0</td><td></td></tr>"
        f"<tr><td>Total</td><td>100.0</td><td>{units}</td></tr></table></body></html>"
    ).encode()
    inventory = filing_inventory(original)

    def review(stage: str, payload: dict[str, Any]) -> str:
        assert stage == "notes-percentage-breakdown-2024"
        candidate, = json.loads(payload["messages"][1]["content"])["candidates"]
        return json.dumps({"claims": [] if layout == "declined" else [candidate]})

    citation = percentage_breakdown(inventory, ClaimCalls(review), {
        "reporting_period": {"fiscal_year": 2024, "end": "2024-12-31"},
        "locators": {"value": {"table": 1}},
    })
    if layout == "shares":
        assert citation is not None
        excerpt = disclosure_span_text(inventory.lines, citation["locator"])
        assert all(value in excerpt for value in ("percentage of net sales", "Equipment", "70.0", "100.0"))
    else:
        assert citation is None


@pytest.fixture
def forestar() -> tuple[FilingInventory, dict[str, Any]]:
    original = gzip.decompress((Path(__file__).parent / "fixtures/for-20250930.htm.gz").read_bytes())
    inventory = filing_inventory(original)
    source = {
        "source_hash": inventory.original_sha256, "source_id": f"sha256:{inventory.original_sha256}",
        "provenance": {"kind": "local_original"}, "company": "Forestar Group Inc.", "form": "10-K",
        "filing_date": None, "source_url": None,
    }
    observations = run_rules(inventory, source)["observations"]
    return inventory, source | {"facts": observations}


def _selection(payload: dict[str, Any]) -> dict[str, Any]:
    evidence = json.loads(payload["messages"][1]["content"])
    value_ref, = evidence["candidates"]
    return {"value_ref": value_ref, "references": evidence["candidates"][value_ref]["references"]}


def test_annual_agents_select_the_same_original_observation(
    forestar: tuple[FilingInventory, dict[str, Any]],
) -> None:
    inventory, source = forestar
    fact = next(fact for fact in source["facts"] if fact["reporting_period"]["fiscal_year"] == 2025)
    events: list[dict[str, Any]] = []
    trace = QuestionTrace(events.append, monotonic, question="Forestar FY2025 revenue?", scope="collection", mode="completed")
    calls = []

    def model(stage: str, payload: dict[str, Any]) -> str:
        calls.append(stage)
        claim = _selection(payload)
        assert claim["value_ref"] == AMOUNT_REF
        return json.dumps({"claims": [claim]})

    selected = discover_annual_observation(inventory, source, 2025, model, trace=trace)
    assert selected is not None
    assert selected is fact
    assert fact["raw_amount"] == "1,662.4"
    assert fact["normalized_amount"] == "1662400000.0"
    assert fact["currency"] == "USD"
    assert fact["reporting_period"] == {
        "kind": "annual", "fiscal_year": 2025, "start": "2024-10-01", "end": "2025-09-30",
    }
    assert calls == ["ask-discover-statement-2025", "ask-discover-period-2025", "ask-discover-monetary-2025"]
    finished = {event["stage"]["kind"]: event["stage"] for event in events if event["type"] == "stage-finish"}
    for role, ref in (("statement", AMOUNT_REF), ("period", YEAR_REF), ("monetary", SCALE_REF)):
        node = finished[f"discovery_agent_{role}"]
        assert node["output"]["status"] == "supported"
        assert ref in node["evidence_refs"]


@pytest.mark.parametrize(("role", "field", "prior_field"), [
    ("statement", "value", "value"),
    ("period", "year_header", "year_header"),
    ("monetary", "currency_symbol", "currency_symbol"),
])
def test_annual_agents_reject_another_fiscal_columns_original_reference(
    forestar: tuple[FilingInventory, dict[str, Any]], role: str, field: str, prior_field: str,
) -> None:
    inventory, source = forestar
    prior = next(fact for fact in source["facts"] if fact["reporting_period"]["fiscal_year"] == 2024)
    other = prior["locators"][prior_field]
    calls = []

    def model(stage: str, payload: dict[str, Any]) -> str:
        calls.append(stage)
        claim = _selection(payload)
        if stage == f"ask-discover-{role}-2025":
            claim["references"][field] = f'{other["line"]}:{other["character"]}'
        return json.dumps({"claims": [claim]})

    assert discover_annual_observation(inventory, source, 2025, model) is None
    assert calls[-1] == f"ask-discover-{role}-2025"


def test_annual_agents_stop_when_original_observation_cannot_be_established(
    forestar: tuple[FilingInventory, dict[str, Any]],
) -> None:
    inventory, source = forestar
    calls = []

    def model(stage: str, _: dict[str, Any]) -> str:
        calls.append(stage)
        return '{"claims":[]}'

    assert discover_annual_observation(inventory, source | {"facts": []}, 2025, model) is None
    assert calls
    assert all(stage.startswith("statement-") for stage in calls)



@pytest.mark.parametrize("parser_guess", [False, True])
def test_unverified_parser_observation_uses_original_statement_interpretation(
    forestar: tuple[FilingInventory, dict[str, Any]], parser_guess: bool,
) -> None:
    inventory, source = forestar

    def model(stage: str, payload: dict[str, Any]) -> str:
        claims: list[Any] = []
        if stage == "statement-20":
            claims = [{"kind": "consolidated_annual_revenue", "row": "table-20/row-5",
                       "title": "CONSOLIDATED STATEMENTS OF OPERATIONS", "label": "Revenues"}]
        elif stage == "statement-review-20":
            claims = [{"heading_id": "table-20/heading-4", "revenue_row_id": "table-20/row-5",
                       "earnings_row_id": "table-20/row-14"}]
        elif stage == "period-scoped-interval-chains":
            claims = [{"target": amount, "kind": "annual_period", "sources": ["8:556661", year]}
                      for amount, year in ((AMOUNT_REF, YEAR_REF), ("8:559738", "8:557406"), ("8:560502", "8:557734"))]
        elif stage == "money-captions":
            claims = [{"target": AMOUNT_REF, "scale_source": SCALE_REF, "scale_text": "(In millions, except per share amounts)",
                       "currency_source": "8:558752", "currency_text": "$", "scale": 1_000_000, "currency": "USD"}]
        elif stage == "money-review":
            claims = [AMOUNT_REF]
        elif stage.startswith("ask-discover-"):
            claims = [_selection(payload)]
        return json.dumps({"claims": claims})

    facts = [fact | {"unresolved_requirements": ["statement_issuer_verification", "applicable_notes"]}
             for fact in source["facts"]] if parser_guess else []
    selected = discover_annual_observation(inventory, source | {"facts": facts}, 2025, model)
    assert selected is not None
    assert selected["normalized_amount"] == "1662400000.0"
    assert selected["locators"]["value"]["character"] == 558974
    assert selected["status"] == "provisional"
    assert selected["unresolved_requirements"] == ["applicable_notes"]


@pytest.mark.parametrize("control", [
    "valid", "conflicting_name", "non_calendar", "cover_name", "cover_duration", "wrong_issuer",
    "swapped_columns", "missing_column", "review_declined",
])
def test_annual_discovery_infers_a_comparative_year_from_agreeing_original_columns(control: str) -> None:
    text = standalone_statement("").replace("<td></td><td></td><td></td>", f"<td>{MIXED_CAPTION}</td><td></td><td></td>")
    for before, after in (
        ("Fiscal Years Ending", "Years Ended"),
        ("February 3,", "December 31,"), ("January 28,", "December 31,"),
        ("2024-02-03", "2024-12-31"), ("2023-01-29", "2024-01-01"),
        ("2023-01-28", "2023-12-31"), ("2022-01-30", "2023-01-01"),
        ('contextRef="current">2023', 'contextRef="current">2024'),
    ):
        text = text.replace(before, after)
    earnings = '<ix:nonFraction name="us-gaap:{}" contextRef="{}" unitRef="usd">{}</ix:nonFraction>'
    text = text.replace(
        "<tr><td>Net income</td><td>3</td><td>2</td></tr>",
        "".join(f"<tr><td>{label}</td><td>{earnings.format(concept, 'current', '3')}</td>"
                f"<td>{earnings.format(concept, 'prior', '2')}</td></tr>"
                for label, concept in (("Operating income", "OperatingIncomeLoss"), ("Net income", "NetIncomeLoss"))),
    )
    if control == "conflicting_name":
        text += "<div>Fiscal 2022 ended December 31, 2023.</div>"
    elif control == "non_calendar":
        text = text.replace("2023-01-01", "2023-01-02")
    elif control == "cover_name":
        text = text.replace('contextRef="current">2024', 'contextRef="current">2023')
    elif control == "cover_duration":
        start = text.index('<xbrli:context id="current">')
        stop = text.index("</xbrli:context>", start) + len("</xbrli:context>")
        text += text[start:stop].replace('id="current"', 'id="cover"').replace("2024-01-01", "2024-01-02")
        text = text.replace('name="dei:DocumentFiscalYearFocus" contextRef="current"',
                            'name="dei:DocumentFiscalYearFocus" contextRef="cover"')
    elif control == "wrong_issuer":
        start = text.index('<xbrli:context id="prior">')
        text = text[:start] + text[start:].replace("0000000123", "0000000456", 1)

    original = text.encode()
    inventory = filing_inventory(original)
    digest = inventory.original_sha256
    source: dict[str, Any] = {
        "source_hash": digest, "source_id": f"sha256:{digest}", "facts": [],
        "provenance": {"kind": "synthetic"}, "form": "10-K", "filing_date": "2025-02-01", "source_url": None,
    }
    stages = []

    def model(stage: str, payload: dict[str, Any]) -> str:
        stages.append(stage)
        evidence = json.loads(payload["messages"][1]["content"])
        claims: list[Any] = []
        if stage == "statement-1":
            row, = evidence["eligible_rows"]
            claims = [{"kind": "consolidated_annual_revenue", "row": row,
                       "title": "Consolidated Statements of Income", "label": "Total revenue"}]
        elif stage == "statement-review-1":
            heading, = [key for key, value in evidence["headings"].items() if value == evidence["proposed_title"]]
            earnings_row, = [key for key, cells in evidence["rows"].items() if cells[0] == "Net income"]
            claims = [{"heading_id": heading, "revenue_row_id": evidence["proposed_row"], "earnings_row_id": earnings_row}]
        elif stage == "period-scoped-interval-chains":
            columns = list(evidence["columns"].items())
            if control == "swapped_columns":
                (current, current_chain), (prior, _) = columns
                columns = [(current, current_chain), (prior, current_chain)]
            elif control == "missing_column":
                columns = columns[1:]
            claims = [{"target": target, "kind": "annual_period", "sources": chain} for target, chain in columns]
        elif stage == "money-captions":
            for target, candidate in evidence["targets"].items():
                caption, = [ref for ref in candidate["scale_sources"] if evidence["sources"][ref]["text"] == MIXED_CAPTION]
                claims.append({"target": target, "scale_source": caption, "scale_text": MIXED_CAPTION,
                               "scale": 1_000_000, "currency_source": caption, "currency_text": MIXED_CAPTION,
                               "currency": "USD"})
        elif stage == "money-review":
            claims = list(evidence["targets"])
        elif stage.startswith("ask-discover-"):
            claims = [_selection(payload)]
            if stage == "ask-discover-period-2023":
                assert any(key.startswith("fiscal_name_") for key in claims[0]["references"])
                if control == "review_declined":
                    claims = []
        return json.dumps({"claims": claims})

    selected = discover_annual_observation(inventory, source, 2023, model)
    if control == "cover_name":
        assert selected is not None
        assert selected["reporting_period"]["end"] == "2024-12-31"
        assert not selected.get("fiscal_year_inferred")
        return
    if control != "valid":
        assert selected is None
        if control == "review_declined":
            assert stages[-1] == "ask-discover-period-2023"
        return

    assert selected is not None, stages
    assert selected["fiscal_year_inferred"] is True
    assert selected["reporting_period"] == {
        "kind": "annual", "fiscal_year": 2023, "start": "2023-01-01", "end": "2023-12-31",
    }
    assert selected["normalized_amount"] == "9000000"
    assert selected["status"] == "provisional"
    assert selected["unresolved_requirements"] == ["applicable_notes", "original_filing"]
    assert stages[-3:] == ["ask-discover-statement-2023", "ask-discover-period-2023", "ask-discover-monetary-2023"]
    excerpts = [citation_text(original, digest, citation) for citation in _lookup_citations(selected)]
    assert "December 31," in excerpts[0] and "2023-01-01" in excerpts[0]
    assert any("FY2024" in excerpt for excerpt in excerpts[1:])
