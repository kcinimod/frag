"""Offline standalone extraction against the reviewed #66 originals."""

from datetime import date
import gzip
from hashlib import sha256
import json
from pathlib import Path
import socket
from typing import Any
from zipfile import ZipFile

import pytest

from frag.citations import citation_text, revenue_cell_citation
from frag.income_html import original_span
from frag.revenue_selection import filing_inventory, run_rules
from test_shared_year_revenue import byte_position

EVIDENCE = Path(__file__).resolve().parents[1] / "artifacts/phase06/expanded-extraction"
TJX = "0000109198-25-000010"
ROSS = "0000745732-25-000010"
EXPECTED = {
    TJX: (
        "267a195a79d63c6dbe3763ef245baf6d0d5f0bbf825281ef4bd00dbe99c020eb", 1259802,
        "last day of January", (2023, 2024, 2025),
    ),
    ROSS: (
        "cfb868481664f09e22d9dedffc133a7f9b70f51f7feee806755b9f7f4a5795c3", 824765,
        "January 31", (2022, 2023, 2024),
    ),
}
PERIODS = (
    ("2022-01-30", "2023-01-28", 52),
    ("2023-01-29", "2024-02-03", 53),
    ("2024-02-04", "2025-02-01", 52),
)
ISSUERS = {
    TJX: (204108, "The TJX Companies, Inc.", 999673, "THE TJX COMPANIES, INC."),
    ROSS: (67859, "Ross Stores, Inc.", 1280119, "consolidated balance sheets of Ross Stores, Inc."),
}


@pytest.fixture(autouse=True)
def block_sockets(monkeypatch: pytest.MonkeyPatch) -> None:
    def denied(*args: Any, **kwargs: Any) -> Any:
        pytest.fail("Offline standalone extraction opened a socket")

    monkeypatch.setattr(socket, "socket", denied)


def preserved_original(accession: str) -> tuple[bytes, dict[str, Any]]:
    with ZipFile(EVIDENCE / "development-inputs.zip") as archive:
        manifest = json.loads(archive.read("manifest.json"))
        source, = (entry for entry in manifest["sources"] if entry["accession"] == accession)
        original = archive.read(source["path"])
    assert sha256(original).hexdigest() == EXPECTED[accession][0]
    metadata = {field: source[field] for field in ("accession", "form", "filing_date", "source_url")}
    return original, {**metadata, "company": source["issuer"], "provenance": {"kind": "local_original"}}


@pytest.mark.parametrize("accession", EXPECTED)
def test_standalone_extractor_reopens_issuer_and_fiscal_calendar_evidence(accession: str) -> None:
    original, metadata = preserved_original(accession)
    result = run_rules(filing_inventory(original), metadata)

    audit_bytes = (EVIDENCE / "baseline-audit.json").read_bytes()
    assert sha256(audit_bytes).hexdigest() == "17e351a84557fd335ab8f4d6a62ccc482b55bae0d4414e71ea319bfd599c136b"
    audit = json.loads(audit_bytes)
    review, = (case for case in audit["cases"] if case["accession"] == accession)
    references = {entry["observation"]["fiscal_year"]: entry
                  for entry in review["reviewed_input"]["observations"]}
    source_hash, character, rule, years = EXPECTED[accession]
    cover_character, cover_text, issuer_character, issuer_text = ISSUERS[accession]
    gaps = ["applicable_notes"]
    if accession == TJX:
        assert metadata["company"] == "TJX COMPANIES INC /DE/"
    assert result["stop"] == "verification_gap"
    assert result["unresolved_requirements"] == [*gaps, "comparison_compatibility"]
    facts = {fact["reporting_period"]["fiscal_year"]: fact for fact in result["observations"]}
    assert len(result["observations"]) == 3 and set(facts) == set(years)
    lines = original.decode("utf-8-sig").split("\n")
    for year, (start, end, weeks) in zip(years, PERIODS, strict=True):
        fact = facts[year]
        assert fact["status"] == "provisional"
        assert fact["unresolved_requirements"] == gaps
        assert fact["reporting_period"] == {"kind": "annual", "fiscal_year": year, "start": start, "end": end}
        reference = references[year]
        for field in ("raw_amount", "normalized_amount", "currency", "scale", "scope"):
            assert fact[field] == reference["observation"][field]
        assert byte_position(original.split(b"\n"), fact["locators"]["value"]) == reference["cell_byte_offset"]
        assert (date.fromisoformat(end) - date.fromisoformat(start)).days + 1 == 7 * weeks
        calendar = fact["locators"]["fiscal_calendar"]
        assert calendar["start"] == {"line": 8, "character": character}
        excerpt = original_span(lines, calendar["start"], calendar["end_exclusive"])
        assert rule in excerpt and "Saturday" in excerpt and f"{weeks}-week" in excerpt
        assert fact["locators"]["cover_registrant"] == {"line": 8, "character": cover_character}
        assert fact["locators"]["statement_issuer"] == {"line": 8, "character": issuer_character}
        citation = citation_text(original, source_hash, revenue_cell_citation(fact, "revenue"))
        assert cover_text in citation.splitlines() and issuer_text in citation
        if accession == TJX:
            assert fact["locators"]["cover_incorporation"] == {"line": 8, "character": 205045}
            assert "Delaware" in citation.splitlines()
        else:
            assert ("related consolidated statements of earnings" in citation
                    and "fiscal years ended February 1, 2025, February 3, 2024, and January 28, 2023" in citation)


@pytest.mark.parametrize("company", ["Another Retailer, Inc. /DE/", "TJX COMPANIES INC /NY/"])
def test_synthetic_uncorroborated_supplied_company_keeps_conflict(company: str) -> None:
    original, metadata = preserved_original(TJX)
    result = run_rules(filing_inventory(original), {
        **metadata, "company": company, "provenance": {"kind": "synthetic"},
    })
    assert len(result["observations"]) == 3
    assert "supplied_company_conflict" in result["unresolved_requirements"]
    for fact in result["observations"]:
        assert fact["status"] == "provisional"
        assert "supplied_company_conflict" in fact["unresolved_requirements"]
        assert "statement_issuer_verification" not in fact["unresolved_requirements"]
        assert "cover_incorporation" not in fact["locators"]


@pytest.mark.parametrize(("accession", "old", "new"), (
    (TJX, b"THE TJX COMPANIES, INC.</span>", b"Financial highlights</span>"),
    (TJX, b"THE TJX COMPANIES, INC.</span>",
     b"Another Retailer, LLC</span></div><div><span>THE TJX COMPANIES, INC.</span>"),
    (TJX, b"THE TJX COMPANIES, INC.</span>", b"Another Retailer, Inc.</span>"),
    (TJX, b"THE TJX COMPANIES, INC.</span></div>",
     b"THE TJX COMPANIES, INC.</span></div><table><tr><td>Other company</td></tr></table>"),
    (ROSS, b"We have audited the accompanying consolidated balance sheets of Ross Stores, Inc.",
     b"We reviewed the consolidated balance sheets of Ross Stores, Inc."),
    (ROSS, b"We have audited the accompanying consolidated balance sheets of Ross Stores, Inc.",
     b"We have audited the accompanying consolidated balance sheets of Another Retailer, Inc."),
    (ROSS, b"and January&#160;28, 2023, and the related notes (collectively referred to as",
     b"and January&#160;27, 2023, and the related notes (collectively referred to as"),
    (ROSS, b'<tr><td style="width:1.0%"/><td style="width:46.122%"/>',
     b'<caption>Another Retailer, Inc.</caption><tr><td style="width:1.0%"/><td style="width:46.122%"/>'),
    (ROSS, b"Earnings</span></div><div><table",
     b"Earnings</span></div><div>Another Retailer, Inc.</div><div><table"),
    (ROSS, b"REPORT OF INDEPENDENT REGISTERED PUBLIC ACCOUNTING FIRM</span>",
     b"Illustrative audit language</span>"),
), ids=("missing-heading", "ambiguous-heading", "contradictory-heading", "detached-heading",
        "missing-audit-evidence", "contradictory-audit-evidence", "unrelated-audit-period",
        "contradictory-table-caption", "contradictory-subtitle", "audit-language-outside-report"))
def test_synthetic_statement_issuer_gap_keeps_observations_provisional(
    accession: str, old: bytes, new: bytes,
) -> None:
    original, metadata = preserved_original(accession)
    assert old in original
    changed = original.replace(old, new)
    result = run_rules(filing_inventory(changed), {**metadata, "provenance": {"kind": "synthetic"}})
    assert len(result["observations"]) == 3
    assert "statement_issuer_verification" in result["unresolved_requirements"]
    for fact in result["observations"]:
        assert fact["status"] == "provisional"
        assert "statement_issuer_verification" in fact["unresolved_requirements"]
        assert "statement_issuer" not in fact["locators"]


def test_synthetic_conflicting_inline_entity_keeps_both_issuer_gaps_for_its_year() -> None:
    original, metadata = preserved_original(TJX)
    entity = (
        b'<xbrli:context id="c-13"><xbrli:entity>'
        b'<xbrli:identifier scheme="http://www.sec.gov/CIK">0000109198'
    )
    assert original.count(entity) == 1
    changed = original.replace(entity, entity.replace(b"0000109198", b"0000745732"))
    result = run_rules(filing_inventory(changed), {**metadata, "provenance": {"kind": "synthetic"}})
    facts = {fact["reporting_period"]["fiscal_year"]: fact for fact in result["observations"]}
    assert set(facts) == {2023, 2024, 2025}
    for year, fact in facts.items():
        assert fact["status"] == "provisional"
        assert ("statement_issuer_verification" in fact["unresolved_requirements"]) == (year == 2023)
        assert ("supplied_company_conflict" in fact["unresolved_requirements"]) == (year == 2023)
        assert ("cover_incorporation" in fact["locators"]) == (year != 2023)


@pytest.mark.parametrize(("accession", "old", "new", "unresolved_years"), (
    (ROSS, b"Saturday nearest to January 31", b"Saturday near January 31", {2022, 2023, 2024}),
    (ROSS, b"Saturday nearest to January 31",
     b"Friday nearest to January 31. Our fiscal year ends on the Saturday nearest to January 31", {2022, 2023, 2024}),
    (ROSS, b"Fiscal 2023 was a 53-week year.", b"Fiscal 2023 was a 52-week year.", {2023}),
    (ROSS, b"Fiscal 2023 was a 53-week year.",
     b"Fiscal 2023 was a 53-week year. Fiscal 2023 was a 52-week year.", {2022, 2023, 2024}),
    (ROSS, b"are referred to as fiscal 2024, fiscal 2023, and fiscal 2022",
     b"are referred to as fiscal 2024, fiscal 2022, and fiscal 2023", {2022, 2023}),
    (ROSS, b'<xbrli:startDate>2023-01-29</xbrli:startDate><xbrli:endDate>2024-02-03',
     b'<xbrli:startDate>2023-02-05</xbrli:startDate><xbrli:endDate>2024-02-03', {2023}),
    (TJX, b">(53 weeks)</span></td>", b">(52 weeks)</span></td>", {2024}),
), ids=("missing-rule", "competing-rule", "disclosed-duration", "ambiguous-duration", "disclosed-label",
        "inline-start", "displayed-duration"))
def test_synthetic_calendar_conflict_keeps_affected_observations_provisional(
    accession: str, old: bytes, new: bytes, unresolved_years: set[int],
) -> None:
    # Each mutation is synthetic test evidence.
    original, metadata = preserved_original(accession)
    assert old in original
    changed = original.replace(old, new)
    result = run_rules(filing_inventory(changed), {**metadata, "provenance": {"kind": "synthetic"}})
    facts = {fact["reporting_period"]["fiscal_year"]: fact for fact in result["observations"]}
    assert set(facts) == set(EXPECTED[accession][3])
    assert {year for year, fact in facts.items()
            if "fiscal_calendar_verification" in fact["unresolved_requirements"]} == unresolved_years
    assert {year for year, fact in facts.items() if "fiscal_calendar" not in fact["locators"]} == unresolved_years
    assert all(facts[year]["status"] == "provisional" for year in unresolved_years)
    assert "fiscal_calendar_verification" in result["unresolved_requirements"]


def test_synthetic_inline_conflict_with_missing_calendar_retains_provisional_facts() -> None:
    original, metadata = preserved_original(ROSS)
    changed = original.replace(b"Saturday nearest to January 31", b"Saturday near January 31")
    changed = changed.replace(
        b'<xbrli:startDate>2023-01-29</xbrli:startDate><xbrli:endDate>2024-02-03',
        b'<xbrli:startDate>2023-02-05</xbrli:startDate><xbrli:endDate>2024-02-03',
    )
    result = run_rules(filing_inventory(changed), {**metadata, "provenance": {"kind": "synthetic"}})
    facts = {fact["reporting_period"]["fiscal_year"]: fact for fact in result["observations"]}
    assert set(facts) == {2022, 2023, 2024}
    assert facts[2023]["reporting_period"]["start"] is None
    assert "inline_xbrl_verification" in facts[2023]["unresolved_requirements"]
    assert all(fact["status"] == "provisional" and "fiscal_calendar_verification" in fact["unresolved_requirements"]
               for fact in facts.values())


def test_standalone_extractor_still_verifies_home_depot() -> None:
    original = gzip.decompress((EVIDENCE.parent / "originals/hd-20250202.htm.gz").read_bytes())
    result = run_rules(filing_inventory(original), {
        "provenance": {"kind": "local_original"}, "form": "10-K", "company": None,
        "filing_date": None, "source_url": None, "accession": None,
    })
    assert result["stop"] is None
    assert [(fact["reporting_period"]["fiscal_year"], fact["status"])
            for fact in result["observations"]] == [(2022, "verified"), (2023, "verified"), (2024, "verified")]
