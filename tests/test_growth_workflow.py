"""Exercise verified growth through the local CLI and browser API."""

import gzip
from decimal import localcontext
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
from test_source_workflow import success
from test_verification_workflow import ARCHIVE
from werkzeug.test import Client

from frag.growth import calculate_growth, reviewed_annual_comparison
from frag.revenue_notes import reported_acquisition_comparison
from frag.revenue_selection import filing_inventory
from frag.store import SourceStore
from frag.web import create_app


def test_recovered_comparison_requires_two_reviewed_observations_on_one_statement(tmp_path: Path) -> None:
    original = gzip.decompress(ARCHIVE.read_bytes())
    store = SourceStore(tmp_path / "store")
    source = store.ingest_bytes(original, provenance="local_original")
    prior, current = source["facts"]
    reviewed = {prior["fact_id"], current["fact_id"]}
    comparison = reviewed_annual_comparison(original, source["facts"], reviewed)
    assert comparison is not None and comparison["status"] == "compatible"
    assert calculate_growth(source | {"comparison": comparison}, 2022, 2023)["percent"]["value"] == "6.88"
    assert reviewed_annual_comparison(original, source["facts"], {current["fact_id"]}) is None
    assert reviewed_annual_comparison(
        original, [prior | {"parent_table_id": "different-statement"}, current], reviewed,
    ) is None
    assert reviewed_annual_comparison(
        original, [prior | {"comparison_notes_unverified": True}, current], reviewed,
    ) is None
    assert reviewed_annual_comparison(original + b"\n", source["facts"], reviewed) is None


@pytest.mark.parametrize(("years", "amounts", "expected"), [
    ([2023, 2024], (5_206_760_000, 7_027_476_000), ["reported_acquisition_contribution"]),
    ([2022, 2024], (5_206_760_000, 7_027_476_000), []),
    ([2023, 2024], (5_109_760_000, 7_027_476_000), []),
])
def test_acquisition_discussion_reopens_only_for_the_matching_reported_pair(
    years: list[int], amounts: tuple[int, int], expected: list[str],
) -> None:
    original = b"""<html><body>
<h1>ITEM 7. Management's Discussion and Analysis of Financial Condition and Results of Operations</h1>
<p>Revenue increased $1.82 billion, or 35.0%, to $7.03 billion in 2024 compared to 2023.
The increase included a 12.1% increase related to the Example acquisitions.</p>
<h1>ITEM 7A. Market Risk</h1></body></html>"""
    inventory = filing_inventory(original)
    matches = reported_acquisition_comparison(
        inventory.document, inventory.lines, years, (Fraction(amounts[0]), Fraction(amounts[1])),
    )
    assert [entry["id"] for entry in matches] == expected


def test_retained_microsoft_growth_through_offline_cli(tmp_path: Path) -> None:
    filing = tmp_path / "filing.html"
    filing.write_bytes(gzip.decompress(ARCHIVE.read_bytes()))
    store = str(tmp_path / "store")
    source = success("ingest", str(filing), "--store", store, "--provenance", "local_original")
    filing.unlink()

    result = success("growth", source["source_id"], "2022", "2023", "--store", store)

    assert result["status"] == "calculated"
    assert result["percent"] == {"unit": "percent", "value": "6.88"}
    assert [operand["fact_id"] for operand in result["operands"]] == [
        fact["fact_id"] for fact in source["facts"]
    ]
    assert [operand["role"] for operand in result["operands"]] == ["prior", "current"]
    assert result["trace"][0]["result"] == "13645000000"
    assert result["source_hash"] == source["source_hash"]

    missing = success("growth", source["source_id"], "2021", "2023", "--store", store)
    assert missing["percent"] is None
    issue, = missing["issues"]
    assert (issue["code"], issue["role"], issue["fiscal_year"]) == ("unverified", "prior", 2021)
    assert "FY2021 revenue evidence gap" in issue["detail"]
    assert "The statement shows this year" in issue["detail"]
    assert missing["operands"][0]["fact_id"] == source["facts"][1]["fact_id"]
    assert missing["operands"][0]["status"] == "verified"


def test_microsoft_2022_headers_support_absence_without_a_reviewed_reference(tmp_path: Path) -> None:
    original = ARCHIVE.parents[2] / "phase03/originals/msft-10k_20220630.htm.gz"
    filing = tmp_path / "microsoft-2022.html"
    filing.write_bytes(gzip.decompress(original.read_bytes()))
    store = str(tmp_path / "store")
    source = success("ingest", str(filing), "--store", store, "--provenance", "local_original",
                     "--accession", "0001564590-22-026876")
    for year, reason in ((2019, "absent"), (2020, "unverified")):
        outcome = success("ask", source["source_id"], f"What was revenue in FY{year}?", "--store", store)
        assert outcome["reason"] == reason
        if reason == "absent":
            assert "The statement shows FY2020, FY2021, FY2022." in outcome["message"]
            assert outcome["citations"][0]["id"] == "statement-periods"
        else:
            assert "The statement shows this year" in outcome["message"]


def test_browser_growth_api_resolves_only_published_citations(tmp_path: Path) -> None:
    store = SourceStore(tmp_path / "store")
    source = store.ingest_bytes(gzip.decompress(ARCHIVE.read_bytes()), provenance="local_original")
    client: Client = create_app(store, tmp_path).test_client()
    base = f'/api/sources/{source["source_id"]}/growth'
    query = "?prior=2022&current=2023"

    response = client.get(base + query)
    assert response.status_code == 200
    result = response.get_json()
    assert result == success("growth", source["source_id"], "2022", "2023", "--store", str(store.root))

    prior = client.get(base + "/citations/prior" + query)
    assert prior.mimetype == "text/plain"
    assert "iso4217:USD" in prior.text
    assert prior.text.endswith("Total revenue\n2022\n(In millions, except per share amounts)\n198,270\n")
    assert "HTML line 4403, character 5" in prior.text
    current = client.get(base + "/citations/current" + query)
    assert "iso4217:USD" in current.text
    assert current.text.endswith("\n211,915\n")
    assert "HTML line 4399, character 5" in current.text
    note = client.get(base + "/citations/note-8" + query)
    assert "NOTE 8" in note.text
    assert "On March 4, 2022" in note.text
    assert "<div" not in note.text
    assert "HTML line 13913, character 1" in note.text
    assert client.get(base + "/citations/unknown" + query).status_code == 404
    assert client.get(base + "?prior=2023&current=2022").status_code == 400


def synthetic_verified_source() -> dict[str, Any]:
    """Supply verified statuses at the calculator boundary for synthetic evidence only."""
    source_id = "synthetic:calculator-evidence"
    facts = [
        {
            "source_id": source_id, "fact_id": f"synthetic:{year}",
            "metric": "reported_consolidated_revenue", "metric_label": "Total revenue",
            "reporting_period": {"kind": "annual", "fiscal_year": year},
            "status": "verified", "comparative": year == 2022,
            "currency": "USD", "scale": 1_000_000, "normalized_amount": amount,
            "locators": {"value": {"line": 1, "character": 1},
                         "metric_label": {}, "year_header": {}, "unit_header": {}},
            "applicable_notes": [],
        }
        for year, amount in ((2022, "0"), (2023, "12000000"))
    ]
    return {"source_id": source_id, "facts": facts, "comparison": {"status": "compatible"}}


def test_synthetic_verified_zero_baseline_yields_only_absolute_change() -> None:
    result = calculate_growth(synthetic_verified_source(), 2022, 2023)
    assert result["status"] == "undefined_zero_baseline"
    assert result["percent"] is None
    assert result["absolute_change"] == {"currency": "USD", "value": "12000000"}
    assert [step["operation"] for step in result["trace"]] == ["subtract"]


def test_synthetic_growth_is_independent_of_callers_decimal_context() -> None:
    source = synthetic_verified_source()
    source["facts"][0]["normalized_amount"] = "10000000"
    with localcontext() as context:
        context.prec = 3
        context.Emax = 5
        result = calculate_growth(source, 2022, 2023)
    assert result["percent"] == {"unit": "percent", "value": "20.00"}


@pytest.mark.parametrize("reason", ["missing", "unverified", "incompatible"])
def test_synthetic_unavailable_growth_preserves_verified_current_revenue(reason: str) -> None:
    source = synthetic_verified_source()
    if reason == "missing":
        source["facts"].pop(0)
    elif reason == "unverified":
        source["facts"][0]["status"] = "provisional"
    else:
        source["comparison"]["status"] = "unresolved"
        source["comparison"]["unresolved_requirements"] = ["segment_recast"]

    result = calculate_growth(source, 2022, 2023)

    assert result["status"] == "unavailable"
    assert result["percent"] is None and result["absolute_change"] is None
    assert [issue["code"] for issue in result["issues"]] == ["incompatible" if reason == "incompatible" else "unverified"]
    if reason == "incompatible":
        assert "segment recast" in result["issues"][0]["detail"]
    assert result["operands"][-1]["fact_id"] == "synthetic:2023"
    assert result["operands"][-1]["status"] == "verified"
