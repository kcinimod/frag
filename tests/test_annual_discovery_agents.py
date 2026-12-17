"""Exercise annual observation discovery against the preserved Forestar 10-K."""

import gzip
import json
from pathlib import Path
from time import monotonic
from typing import Any

import pytest

from frag.annual_discovery_agents import discover_annual_observation
from frag.revenue_selection import FilingInventory, filing_inventory, run_rules
from frag.trace import QuestionTrace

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
