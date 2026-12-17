"""Regress bounded Ask breakdown discovery against preserved original filings."""

import gzip
import json
from pathlib import Path
from typing import Any

import pytest

from frag.annual_note_claims import (
    ConsolidationPassages, _component_reconciliation, _geography_product_totals_reconcile, _observation_tables,
    _partition_row_breakdown,
    _retail_partition_reconciles, _rounded_breakdown, _segment_subtotal_reconciles,
    _segment_elimination_reconciles,
    _statement_contract_partition, _statement_reconciliation,
    _targeted_discovery, _targeted_review,
)
from frag.filing_claims import ClaimCalls
from frag.income_html import table_grid
from frag.revenue_selection import FilingInventory, filing_inventory
from test_avnet_revenue_breakdown import original_from_archive
from test_issuer_naming_review import BASELINE
from test_model_periods import evaluation_case


def _fact(inventory: FilingInventory, table_number: int, year: int, end: str, raw: str) -> dict[str, Any]:
    table = next(table for table in inventory.document.visible_tables if table.number == table_number)
    rows = table_grid(table, inventory=True)
    amount, = [cell for row in rows for cell in row.cells if cell.cell.inline_facts
               and cell.cell.inline_facts[0].text == raw]
    header = next(cell for row in rows[:amount.row - 1] for cell in row.cells
                  if str(year) in cell.cell.text and set(amount.columns) <= set(cell.columns))
    return {
        "fact_id": "original-annual-total", "company": "Issuer", "scope": "consolidated", "currency": "USD",
        "raw_amount": raw, "scale": 1000, "normalized_amount": raw.replace(",", "") + "000",
        "reporting_period": {"fiscal_year": year, "end": end},
        "inline_xbrl": {"context_id": amount.cell.inline_facts[0].attrs["contextref"],
                        "concept": amount.cell.inline_facts[0].attrs["name"]},
        "locators": {"value": amount.locator(table, original_position=True),
                     "year_header": header.locator(table, original_position=True)},
    }


def _nominate_and_review(
    inventory: FilingInventory, fact: dict[str, Any], reference: str, *, rounded: bool = False,
) -> dict[str, Any]:
    def model(stage: str, request: dict[str, Any]) -> str:
        evidence = json.loads(request["messages"][1]["content"])
        if stage.startswith("notes-discover-revenue_breakdown"):
            assert [passage["reference"] for passage in evidence["passages"]] == [reference]
            claims: list[Any] = [reference]
        elif stage.startswith("notes-discover-"):
            claims = []
        else:
            claims = [{"candidate": key, "status": "supported", "reason": "Original revenue rows."}
                      for key in evidence["candidates"]]
        return json.dumps({"claims": claims})

    calls = ClaimCalls(model)
    statement = fact["locators"]["value"]["table"]
    discovery = _targeted_discovery(inventory, statement)
    receipts: dict[str, Any] = {}
    decisions, gaps, exact = _targeted_review(
        inventory, calls, fact, discovery, original_consolidation=ConsolidationPassages.from_original(inventory, statement),
        agent_receipts=receipts, allow_rounded_breakdown=rounded,
    )
    assert receipts["revenue_breakdown"]["references"] == [reference]
    assert all("revenue breakdown" not in gap for gap in gaps)
    if rounded:
        assert not exact
        result = _rounded_breakdown(inventory, calls, fact, discovery, decisions, nominated={reference})
        assert result is not None
        return result
    assert exact
    return next(decision for decision in decisions if decision["total"] == reference)


def test_heico_nomination_favors_the_complete_geographic_reconciliation() -> None:
    archive, _ = evaluation_case("HEI-2025", captures_path="remaining-evidence/captures.zip")
    inventory = filing_inventory(original_from_archive(archive))
    fact = _fact(inventory, 26, 2025, "2025-10-31", "4,485,044")
    decision = _nominate_and_review(inventory, fact, "8:2360251")
    assert {"8:2352989", "8:2356463", "8:2358363"} <= set(decision["sources"])


def test_avnet_nomination_uses_the_original_regional_rounding() -> None:
    archive, _ = evaluation_case("AVT-2025", captures_path=BASELINE)
    inventory = filing_inventory(original_from_archive(archive))
    fact = _fact(inventory, 43, 2025, "2025-06-28", "22,200,754")
    decision = _nominate_and_review(inventory, fact, "72:172592", rounded=True)
    assert decision["rounded_reconciliation"] == {
        "breakdown_sum": "22200800000", "difference": "46000", "published_precision": "100000",
        "statement_precision": "1000", "mixed_precision": False, "component_axis": "srt:StatementGeographicalAxis",
    }


@pytest.mark.parametrize("scope_status", ["supported", "unresolved", "inapplicable"])
def test_bdx_rounded_scope_review_has_statement_basis_and_checked_rounding(scope_status: str) -> None:
    archive, _ = evaluation_case("BDX-2025", captures_path=BASELINE)
    inventory = filing_inventory(original_from_archive(archive))
    fact = _fact(inventory, 39, 2025, "2025-09-30", "21,840") | {
        "normalized_amount": "21840000000", "scale": 1000000,
    }
    reference = "8:1939331"

    def model(stage: str, request: dict[str, Any]) -> str:
        assert stage == f"notes-review-2025-rounded-{reference}"
        messages = request["messages"]
        assert "The original annual column" in messages[0]["content"]
        evidence = json.loads(messages[1]["content"])
        assert list(evidence["candidates"]) == [reference]
        comparison = evidence["statement_comparison"]
        assert comparison["statement_amount"] == "21840000000"
        assert comparison["currency"] == "USD"
        assert {"Revenues", "Net Income from Continuing Operations", "Loss from Discontinued Operations, Net of Tax"} <= {
            *comparison["statement_scope_labels"].values(),
        }
        assert comparison["verified_published_rounding"] == {
            "breakdown_sum": "21839000000", "difference": "1000000", "published_precision": "1000000",
            "statement_precision": "1000000", "mixed_precision": False,
            "component_axis": "srt:StatementGeographicalAxis",
        }
        return json.dumps({"claims": [{"candidate": reference, "status": scope_status, "reason": "Scope check."}]})

    calls = ClaimCalls(model)
    decision = _rounded_breakdown(inventory, calls, fact, _targeted_discovery(inventory, 39), [], nominated={reference})
    assert list(calls.records) == [f"notes-review-2025-rounded-{reference}"]
    assert (decision is not None) == (scope_status == "supported")
    if decision is not None:
        assert {"8:1928407", "8:1931379", "8:1933636", "8:1935514", "8:1937385", reference} <= {
            *decision["sources"],
        }


def test_chemed_horizontal_segments_use_the_original_components_and_subtotal() -> None:
    fixture = Path(__file__).parent / "fixtures/che-20241231x10k.htm.gz"
    inventory = filing_inventory(gzip.decompress(fixture.read_bytes()))
    fact = _fact(inventory, 18, 2024, "2024-12-31", "2,431,287")
    cells = _targeted_discovery(inventory, 18).tables[36]
    candidate = _partition_row_breakdown(inventory, fact, cells)
    assert candidate is not None
    assert {"VITAS", "Roto-Rooter", "1,530,978", "900,309", "2,431,287"} <= {
        source.text for source in candidate.sources.values()
    }
    incomplete = {ref: source for ref, source in cells.items() if source.text != "900,309"}
    assert _partition_row_breakdown(inventory, fact, incomplete) is None


@pytest.mark.parametrize("corroborated", [True, False])
def test_statement_components_require_note_corroboration_for_every_stream(corroborated: bool) -> None:
    archive, _ = evaluation_case("WING-2024", captures_path="remaining-evidence/captures.zip")
    original = original_from_archive(archive)
    # Synthetic disclosure wording appended to an unchanged original statement.
    streams = "Royalty revenue, franchise fees and other; and Company-owned restaurant sales"
    if corroborated:
        streams += "; and Advertising fees"
    note = f"Disaggregation of revenue. {streams} are disclosed in the consolidated statements of operations."
    closing = original.lower().rindex(b"</body>")
    variant = original[:closing] + f"<p>{note}</p>".encode() + original[closing:]
    inventory = filing_inventory(variant)
    fact = _fact(inventory, 55, 2024, "2024-12-28", "625,807") | {"metric_label": "Total revenue"}
    disaggregation = {ref: source for ref, source in ConsolidationPassages.from_original(inventory, 55).narrative
                      if source.text == note}
    assert len(disaggregation) == 1
    candidate = _statement_reconciliation(inventory, fact, disaggregation=disaggregation)
    assert (candidate is not None) == corroborated
    if candidate is not None:
        assert disaggregation.keys() <= candidate.sources.keys()
        assert {"288,354", "217,630", "119,823"} <= {source.text for source in candidate.sources.values()}


def _money_cell(amount: int, context: str, *, concept: str = "Revenues") -> str:
    return (f'<td><ix:nonfraction name="us-gaap:{concept}" unitref="usd" contextref="{context}" '
            f'scale="3" decimals="-3">{amount}</ix:nonfraction></td>')


def _synthetic_breakdown(
    note_table: str, dimensions: dict[str, tuple[tuple[str, str], ...]], *, intro: str = "", statement: str = "",
    context_overrides: dict[str, tuple[str, str]] | None = None,
    invalid_namespace: str | None = None,
) -> FilingInventory:
    contexts = []
    for context, members in {"consolidated": (), **dimensions}.items():
        members_html = "".join(f'<xbrldi:explicitMember dimension="{axis}">{member}</xbrldi:explicitMember>'
                               for axis, member in members)
        segment = f"<xbrli:segment>{members_html}</xbrli:segment>" if members else ""
        issuer, start = (context_overrides or {}).get(context, ("1", "2025-01-01"))
        contexts.append(f"""<xbrli:context id="{context}">
          <xbrli:entity><xbrli:identifier scheme="http://www.sec.gov/CIK">{issuer}</xbrli:identifier>{segment}</xbrli:entity>
          <xbrli:period><xbrli:startDate>{start}</xbrli:startDate><xbrli:endDate>2025-12-31</xbrli:endDate></xbrli:period>
        </xbrli:context>""")
    statement = statement or f"""<tr><td></td><td>December 31, 2025</td></tr>
      <tr><td>Total revenue</td>{_money_cell(30, 'consolidated')}</tr>"""
    namespaces = {
        "ix": "http://www.xbrl.org/2013/inlineXBRL",
        "xbrli": "http://www.xbrl.org/2003/instance",
        "xbrldi": "http://xbrl.org/2006/xbrldi",
    }
    if invalid_namespace:
        namespaces[invalid_namespace] = "https://example.test/invalid"
    bindings = " ".join(f'xmlns:{prefix}="{uri}"' for prefix, uri in namespaces.items())
    return filing_inventory(f"""<!doctype html><html xmlns:us-gaap="http://fasb.org/us-gaap/2025"
      xmlns:srt="http://fasb.org/srt/2025" {bindings}
      xmlns:example="https://example.test/2025" xmlns:alias="https://example.test/2025"
      xmlns:iso4217="http://www.xbrl.org/2003/iso4217"><body>
      <p>Synthetic test document</p>
      {''.join(contexts)}
      <xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>
      <table>{statement}</table>
      <p>Notes to Consolidated Financial Statements</p>
      <p>Disaggregation of Revenue</p>
      <p>{intro}</p>
      <table>{note_table}</table>
    </body></html>""".encode())


@pytest.mark.parametrize("service_amount", [10, 9])
def test_statement_product_class_requires_an_exact_independently_reported_service_row(service_amount: int) -> None:
    from frag.annual_note_claims import _statement_product_class

    axis = "srt:ProductOrServiceAxis"
    inventory = _synthetic_breakdown("", {
        "product": ((axis, "us-gaap:ProductMember"),), "service": ((axis, "us-gaap:ServiceMember"),),
    }, statement=f"""
      <tr><td></td><td>December 31, 2025</td></tr>
      <tr><td>Product</td>{_money_cell(20, 'product')}</tr>
      <tr><td>Service</td>{_money_cell(10, 'service')}</tr>
      <tr><td>Total revenue</td>{_money_cell(30, 'consolidated')}</tr>
    """)
    streams = {
        "example:EquipmentMember": {"label": "Equipment", "normalized_amount": "15000"},
        "example:OtherMember": {"label": "Other", "normalized_amount": "5000"},
        "us-gaap:ServiceMember": {"label": "Services", "normalized_amount": str(1000 * service_amount)},
    }
    fact = _fact(inventory, 1, 2025, "2025-12-31", "30") | {"metric_label": "Total revenue"}
    result = _statement_product_class(inventory, fact, streams)
    if service_amount == 10:
        assert result is not None
        assert result.members == ("example:EquipmentMember", "example:OtherMember")
        assert {source.text for source in result.sources.values()} == {"Product", "20"}
    else:
        assert result is None


@pytest.mark.parametrize(("caption", "other_member", "verified"), [
    ("(thousands)", "example:SouthMember", True),
    ("(millions)", "example:SouthMember", False),
    ("Different measure", "example:SouthMember", False),
    ("(thousands)", "example:NorthMember", False),
])
def test_geographic_row_inherits_headings_across_unit_caption_and_period(
    caption: str, other_member: str, verified: bool,
) -> None:
    axis = "srt:StatementGeographicalAxis"
    inventory = _synthetic_breakdown(f"""
      <tr><td></td><td>North</td><td>South</td><td>Total</td></tr>
      <tr><td></td><td colspan="3">{caption}</td></tr>
      <tr><td>Fiscal 2025</td><td></td><td></td><td></td></tr>
      <tr><td>Net sales</td>{_money_cell(10, 'north')}{_money_cell(20, 'south')}{_money_cell(30, 'consolidated')}</tr>
    """, {"north": ((axis, "example:NorthMember"),), "south": ((axis, other_member),)})
    fact = _fact(inventory, 1, 2025, "2025-12-31", "30")
    candidate = _partition_row_breakdown(inventory, fact, _targeted_discovery(inventory, 1).tables[2])
    assert (candidate is not None) == verified
    if candidate is not None:
        assert {"North", "South", "Total", "(thousands)", "Fiscal 2025"} <= {
            source.text for source in candidate.sources.values()
        }


@pytest.mark.parametrize(("marker", "second_child", "other_member", "verified"), [
    ("Reconciliation:", 5, "us-gaap:MaterialReconcilingItemsMember", True),
    ("Other:", 5, "us-gaap:MaterialReconcilingItemsMember", False),
    ("Reconciliation:", 4, "us-gaap:MaterialReconcilingItemsMember", False),
    ("Reconciliation:", 5, "us-gaap:OperatingSegmentsMember", False),
])
def test_segment_reconciliation_counts_validated_subtotal_once(
    marker: str, second_child: int, other_member: str, verified: bool,
) -> None:
    consolidation_axis = "srt:ConsolidationItemsAxis"
    segment = ((consolidation_axis, "us-gaap:OperatingSegmentsMember"),
               ("us-gaap:StatementBusinessSegmentsAxis", "example:DomesticMember"))
    product_axis = "srt:ProductOrServiceAxis"
    inventory = _synthetic_breakdown(f"""
      <tr><td>Domestic segment</td><td>2025</td></tr>
      <tr><td>Product revenue</td>{_money_cell(15, 'product')}</tr>
      <tr><td>Service revenue</td>{_money_cell(second_child, 'service')}</tr>
      <tr><td>Domestic segment total revenue</td>{_money_cell(20, 'segment')}</tr>
      <tr><td>{marker}</td><td></td></tr>
      <tr><td>All other revenue</td>{_money_cell(10, 'other')}</tr>
      <tr><td>Total consolidated revenue</td>{_money_cell(30, 'consolidated')}</tr>
    """, {"product": segment + ((product_axis, "example:ProductMember"),),
          "service": segment + ((product_axis, "example:ServiceMember"),),
          "segment": segment, "other": ((consolidation_axis, other_member),)})
    fact = _fact(inventory, 1, 2025, "2025-12-31", "30")
    cells = _targeted_discovery(inventory, 1).tables[2]
    candidate, = _observation_tables(inventory, fact, cells)
    assert _segment_subtotal_reconciles(inventory, fact, candidate) is verified


@pytest.mark.parametrize("change", [
    None, "untagged", "no sign", "positive display", "wrong display", "wrong member", "extra axis",
    "same member", "aliased member", "missing member", "wrong dates", "wrong issuer",
    "wrong currency", "wrong scale", "wrong precision", "wrong concept", "wrong subtotal", "wrong total",
    "blank segment", "overlapping columns", "ix", "xbrli", "xbrldi",
])
def test_signed_elimination_requires_exact_original_segment_reconciliation(change: str | None) -> None:
    consolidation = "srt:ConsolidationItemsAxis"
    business_segment = "us-gaap:StatementBusinessSegmentsAxis"
    operating = ((consolidation, "us-gaap:OperatingSegmentsMember"),)
    adjustment_member = (
        "us-gaap:MaterialReconcilingItemsMember" if change == "wrong member"
        else "us-gaap:IntersegmentEliminationMember"
    )
    adjustment_context: tuple[tuple[str, str], ...] = ((consolidation, adjustment_member),)
    if change == "extra axis":
        adjustment_context += ((business_segment, "example:FirstMember"),)
    second_member = {
        "same member": "example:FirstMember", "aliased member": "alias:FirstMember", "missing member": "",
    }.get(change or "", "example:SecondMember")
    sign = "" if change == "no sign" else ' sign="-"'
    tagged = (
        f'<ix:nonfraction name="us-gaap:Revenues" contextref="elimination" unitref="usd" '
        f'scale="3" decimals="-3"{sign}>2</ix:nonfraction>'
    )
    display = tagged if change == "positive display" else f"({tagged}{'3' if change == 'wrong display' else ''})"
    if change == "untagged":
        display = "(2)"
    extra_segment = "<tr><td>Third segment</td><td></td></tr>" if change == "blank segment" else ""
    adjustment_cell = '<td colspan="2">' if change == "overlapping columns" else "<td>"
    for field, old, new in (
        ("wrong scale", 'scale="3"', 'scale="6"'),
        ("wrong precision", 'decimals="-3"', 'decimals="-6"'),
        ("wrong currency", 'unitref="usd"', 'unitref="eur"'),
        ("wrong concept", 'us-gaap:Revenues', 'us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax'),
    ):
        if field == change:
            display = display.replace(old, new)
    inventory = _synthetic_breakdown(f"""
      <tr><td>($ in thousands)</td><td>2025</td></tr>
      <tr><td>First segment</td>{_money_cell(20, 'first')}</tr>
      <tr><td>Second segment</td>{_money_cell(12, 'second')}</tr>
      {extra_segment}
      <tr><td>Total segment revenue</td>{_money_cell(33 if change == 'wrong subtotal' else 32, 'operating')}</tr>
      <tr><td>Intersegment eliminations</td>{adjustment_cell}{display}</td></tr>
      <tr><td>Total revenue</td>{_money_cell(29 if change == 'wrong total' else 30, 'consolidated')}</tr>
    """, {"operating": operating, "first": operating + ((business_segment, "example:FirstMember"),),
          "second": operating + (((business_segment, second_member),) if second_member else ()),
          "elimination": adjustment_context}, context_overrides={
              "elimination": ("2" if change == "wrong issuer" else "1",
                              "2024-01-01" if change == "wrong dates" else "2025-01-01"),
          }, invalid_namespace=change if change in {"ix", "xbrli", "xbrldi"} else None)
    fact = _fact(inventory, 1, 2025, "2025-12-31", "30")
    cells = _targeted_discovery(inventory, 1).tables[2]
    candidates = list(_observation_tables(inventory, fact, cells))
    if change == "wrong total":
        assert not candidates
        return
    candidate, = candidates
    assert _segment_elimination_reconciles(inventory, fact, candidate) is (change is None)
    assert _component_reconciliation(inventory, fact, candidate) is None
    if change is None:
        assert candidate.total is not None
        decision = _nominate_and_review(inventory, fact, candidate.total)
        assert {ref for ref, source in candidate.sources.items()
                if source.text in {"20", "12", "32", "(2)", "30"}} <= set(decision["sources"])


@pytest.mark.parametrize(("heading", "product_margin_context", "earlier_amount", "verified"), [
    ("Total", "product", 8, True),
    ("Pro forma", "product", 8, False),
    ("Total", "domestic_product", 8, False),
    ("Total", "service", 8, False),
    ("Total", "product", 9, False),
])
def test_product_margins_require_one_axis_and_a_reconciling_earlier_cross_tab(
    heading: str, product_margin_context: str, earlier_amount: int, verified: bool,
) -> None:
    geography = "us-gaap:GeographicDistributionAxis"
    kind = "srt:ProductOrServiceAxis"
    domestic = ((geography, "us-gaap:GeographicDistributionDomesticMember"),)
    foreign = ((geography, "us-gaap:GeographicDistributionForeignMember"),)
    product = ((kind, "us-gaap:ProductMember"),)
    service = ((kind, "us-gaap:ServiceMember"),)
    inventory = _synthetic_breakdown(f"""
      <tr><td>Domestic</td><td>2025</td></tr>
      <tr><td>Products</td>{_money_cell(earlier_amount, 'domestic_product')}</tr>
      <tr><td>Services</td>{_money_cell(2, 'domestic_service')}</tr>
      <tr><td>Total domestic revenue</td>{_money_cell(10, 'domestic')}</tr>
      <tr><td>Foreign</td><td></td></tr>
      <tr><td>Products</td>{_money_cell(12, 'foreign_product')}</tr>
      <tr><td>Services</td>{_money_cell(8, 'foreign_service')}</tr>
      <tr><td>Total foreign revenue</td>{_money_cell(20, 'foreign')}</tr>
      <tr><td>{heading}</td><td></td></tr>
      <tr><td>Products</td>{_money_cell(20, product_margin_context)}</tr>
      <tr><td>Services</td>{_money_cell(10, 'service')}</tr>
      <tr><td>Total revenue</td>{_money_cell(30, 'consolidated')}</tr>
    """, {
        "domestic": domestic, "foreign": foreign, "product": product, "service": service,
        "domestic_product": domestic + product, "domestic_service": domestic + service,
        "foreign_product": foreign + product, "foreign_service": foreign + service,
    }, intro="The following table presents revenue disaggregated by geography and product type.")
    fact = _fact(inventory, 1, 2025, "2025-12-31", "30")
    cells = _targeted_discovery(inventory, 1).tables[2]
    candidate, = _observation_tables(inventory, fact, cells)
    assert _geography_product_totals_reconcile(inventory, fact, candidate) is verified


@pytest.mark.parametrize("control", ["original_shape", "missing_mirror", "wrong_amount", "wrong_period",
                                     "segment_heading", "nonrevenue_primary"])
def test_statement_contract_and_noncontract_revenue_require_independent_note_mirrors(control: str) -> None:
    contract = "RevenueFromContractWithCustomerExcludingAssessedTax"
    noncontract = "RevenueNotFromContractWithCustomer"
    primary_concept = "CostOfRevenue" if control == "nonrevenue_primary" else noncontract
    statement = f"""
      <tr><td></td><td>December 31, 2025</td></tr>
      <tr><td>Net sales</td>{_money_cell(28, 'consolidated', concept=contract)}</tr>
      <tr><td>Other revenue</td>{_money_cell(2, 'consolidated', concept=primary_concept)}</tr>
      <tr><td>Total revenue</td>{_money_cell(30, 'consolidated')}</tr>
    """
    heading = "Segment" if control == "segment_heading" else "Total"
    period = "December 31, 2024" if control == "wrong_period" else "December 31, 2025"
    other = _money_cell(3 if control == "wrong_amount" else 2, 'consolidated', concept=noncontract)
    mirror = "" if control == "missing_mirror" else f"<tr><td>Other revenue</td>{other}</tr>"
    inventory = _synthetic_breakdown(f"""
      <tr><td></td><td>{heading}</td></tr>
      <tr><td>Year Ended {period}</td><td></td></tr>
      <tr><td>Net sales</td>{_money_cell(28, 'consolidated', concept=contract)}</tr>
      <tr><td>Cost of sales</td>{_money_cell(9, 'consolidated', concept='CostOfRevenue')}</tr>
      {mirror}
    """, {}, statement=statement)
    fact = _fact(inventory, 1, 2025, "2025-12-31", "30") | {"metric_label": "Total revenue"}
    candidate = _statement_contract_partition(inventory, fact, _targeted_discovery(inventory, 1))
    assert (candidate is not None) == (control == "original_shape")
    if candidate is not None:
        assert len([source for source in candidate.sources.values() if source.text == "28"]) == 2
        assert len([source for source in candidate.sources.values() if source.text == "2"]) == 2
        assert all(source.text != "Cost of sales" for source in candidate.sources.values())
        assert {concept: (stream["label"], stream["normalized_amount"])
                for concept, stream in candidate.streams.items()} == {
            f"us-gaap:{contract.casefold()}": ("Net sales", "28000"),
            f"us-gaap:{noncontract.casefold()}": ("Other revenue", "2000"),
        }


@pytest.mark.parametrize("control", ["original_shape", "narrow_lead_in", "arbitrary_scope", "duplicate_member",
                                     "extra_component_scope", "wrong_total"])
def test_retail_group_breakdown_requires_unqualified_lead_in_and_shared_standard_scope(control: str) -> None:
    contract = "RevenueFromContractWithCustomerExcludingAssessedTax"
    axis = "us-gaap:ContractWithCustomerSalesChannelAxis"
    shared = (("srt:ProductOrServiceAxis", "us-gaap:RetailMember"),)
    if control == "arbitrary_scope":
        shared = (("us-gaap:StatementBusinessSegmentsAxis", "example:OneSegmentMember"),)
    second_member = "example:CoffeeMember" if control == "duplicate_member" else "example:TeaMember"
    note_dimensions = {"retail": shared, "coffee": shared + ((axis, "example:CoffeeMember"),),
                       "tea": shared + ((axis, second_member),)}
    if control == "extra_component_scope":
        note_dimensions["tea"] += (("srt:StatementGeographicalAxis", "example:SomewhereMember"),)
    note_total = 29 if control == "wrong_total" else 30
    product_scope = " of one segment" if control == "narrow_lead_in" else ""
    inventory = _synthetic_breakdown(f"""
      <tr><td></td><td>Fiscal Year</td></tr>
      <tr><td></td><td>2025</td></tr>
      <tr><td>Coffee</td>{_money_cell(10, 'coffee', concept=contract)}</tr>
      <tr><td>Tea</td>{_money_cell(20, 'tea', concept=contract)}</tr>
      <tr><td>Total</td>{_money_cell(note_total, 'retail', concept=contract)}</tr>
    """, note_dimensions, intro=(f"The following table shows disaggregated revenue by groups of products{product_scope}: "
                                   "Coffee and Tea."), statement=f"""
      <tr><td></td><td>December 31, 2025</td></tr>
      <tr><td>Net sales</td>{_money_cell(30, 'consolidated', concept=contract)}</tr>
    """)
    fact = _fact(inventory, 1, 2025, "2025-12-31", "30")
    cells = _targeted_discovery(inventory, 1).tables[2]
    assert list(_observation_tables(inventory, fact, cells)) == []
    candidates = _observation_tables(inventory, fact, cells, retail_scope=True)
    assert any(_retail_partition_reconciles(inventory, fact, candidate) for candidate in candidates) == (
        control == "original_shape"
    )
