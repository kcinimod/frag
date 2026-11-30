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
from frag.growth import disclosure_citations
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
NOTES = {
    TJX: {
        1258413: ("wholly owned", "All intercompany transactions have been eliminated"),
        1261898: ("Net Sales", "estimated returns", "recognized at the point of sale", "product has been shipped"),
        1264246: ("Deferred Gift Card Revenue", "does not fulfill its performance obligation"),
        1275533: ("Revenue recognized from breakage", "fiscal 2025", "fiscal 2024", "fiscal 2023"),
        1277164: ("Sales Return Reserve", "estimating the amount of revenue"),
    },
    ROSS: {
        824765: ("all of which are wholly-owned", "Intercompany transactions and accounts have been eliminated"),
        826087: ("Use of accounting estimates", "Generally Accepted Accounting Principles", "revenue and expenses"),
        905753: ("Revenue recognition.", "point of sale", "net of sales taxes", "estimated future returns"),
        908286: ("Sales of stored value cards are deferred", "Breakage was not material", "2024, 2023, and 2022"),
    },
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
def test_standalone_extractor_replays_exact_revenue_and_reopens_original_evidence(accession: str) -> None:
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
    if accession == TJX:
        assert metadata["company"] == "TJX COMPANIES INC /DE/"
    assert result["stop"] is None
    assert result["unresolved_requirements"] == ["comparison_compatibility"]
    facts = {fact["reporting_period"]["fiscal_year"]: fact for fact in result["observations"]}
    assert len(result["observations"]) == 3 and set(facts) == set(years)
    lines = original.decode("utf-8-sig").split("\n")
    for year, (start, end, weeks) in zip(years, PERIODS, strict=True):
        fact = facts[year]
        assert fact["status"] == "verified"
        assert fact["unresolved_requirements"] == []
        notes = disclosure_citations([fact], {})
        assert {note["locator"]["start"]["character"] for note in notes.values()} == set(NOTES[accession])
        for note in notes.values():
            position = note["locator"]["start"]
            assert position["line"] == 8
            excerpt = citation_text(original, source_hash, note)
            assert all(text in excerpt for text in NOTES[accession][position["character"]])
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
    replay = json.loads((EVIDENCE / "applicable-notes-replay.json").read_bytes())
    assert replay[accession] == {
        "original_sha256": source_hash,
        "result_sha256": sha256(json.dumps(result, sort_keys=True).encode("utf-8")).hexdigest(),
        "verified_years": list(years),
        "remaining_requirements": result["unresolved_requirements"],
    }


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
        assert ("applicable_notes" in fact["unresolved_requirements"]) == (year == 2023)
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


@pytest.mark.parametrize(("accession", "old", "new", "affected", "reason"), (
    (TJX, b"Revenue Recognition", b"Unrelated disclosure", {2023, 2024, 2025}, "Missing"),
    (TJX, b"Revenue Recognition</span></div>",
     b"Revenue Recognition</span></div><p>Revenue Recognition</p>", {2023, 2024, 2025}, "Ambiguous"),
    (TJX, b"All intercompany transactions have been eliminated in consolidation.",
     b"Intercompany transactions have been retained in consolidation.", {2023, 2024, 2025}, "conflicts"),
    (TJX, b"All intercompany transactions have been eliminated in consolidation.",
     b"All intercompany transactions have been eliminated in consolidation. Intercompany sales between consolidated "
     b"subsidiaries are included in reported revenue.", {2023, 2024, 2025}, "conflicting"),
    (ROSS, b"and an allowance for estimated future returns.",
     b"and an allowance for estimated future returns. Revenue includes sales taxes collected.",
     {2022, 2023, 2024}, "conflicting"),
    (ROSS, b"and an allowance for estimated future returns.",
     b"and an allowance for estimated future returns. Sales taxes collected from customers are included in consolidated sales.",
     {2022, 2023, 2024}, "conflicting"),
    (ROSS, b"and an allowance for estimated future returns.",
     b"and an allowance for estimated future returns. Revenue is recognized before deducting estimated returns.",
     {2022, 2023, 2024}, "conflicting"),
    (ROSS, b"Use of accounting estimates.", b"Illustrative accounting basis.", {2022, 2023, 2024}, "Missing"),
    (ROSS, b"requires the Company to make estimates",
     b"does not apply. These statements use the cash basis of accounting. Management makes estimates",
     {2022, 2023, 2024}, "U.S. GAAP"),
    (ROSS, b"until they are redeemed for the purchase of Company merchandise.",
     b"until they are redeemed for the purchase of Company merchandise. Stored value card revenue is recognized "
     b"when the cards are sold.", {2022, 2023, 2024}, "conflicting"),
    (ROSS, b"Breakage was not material to the consolidated financial statements in fiscal 2024, 2023, and 2022.",
     b"Breakage was not material to the consolidated financial statements in fiscal 2024 and 2023.",
     {2022}, "coverage"),
    (ROSS, b"Notes to Consolidated Financial Statements</span>",
     b"Illustrative accounting policies</span>", {2022, 2023, 2024}, "outside"),
    (ROSS, b"and an allowance for estimated future returns.",
     b"and an allowance for estimated future returns. Reported consolidated revenue for fiscal 2023 was misstated.",
     {2023}, "qualifies"),
), ids=("missing", "ambiguous", "contradictory-consolidation", "contradictory-intercompany-sales",
        "contradictory-revenue", "contradictory-tax-treatment", "contradictory-return-treatment", "missing-gaap-basis",
        "contradictory-gaap-basis", "contradictory-card-treatment", "inapplicable-year", "inapplicable-section",
        "qualified-year"))
def test_synthetic_note_evidence_gaps_apply_only_to_affected_observations(
    accession: str, old: bytes, new: bytes, affected: set[int], reason: str,
) -> None:
    original, metadata = preserved_original(accession)
    assert original.count(old) == 1
    changed = original.replace(old, new)
    result = run_rules(filing_inventory(changed), {**metadata, "provenance": {"kind": "synthetic"}})
    facts = {fact["reporting_period"]["fiscal_year"]: fact for fact in result["observations"]}
    assert set(facts) == set(EXPECTED[accession][3])
    assert "comparison_compatibility" in result["unresolved_requirements"]
    assert {year for year, fact in facts.items() if "applicable_notes" in fact["unresolved_requirements"]} == affected
    for year, fact in facts.items():
        assert fact["status"] == "provisional"
        assert ("fiscal_calendar" in fact["locators"] and "statement_issuer" in fact["locators"])
        if year in affected:
            assert reason in fact["applicable_notes_gap"]
            assert not fact["applicable_notes"]
        else:
            assert "applicable_notes_gap" not in fact
            assert fact["applicable_notes"]


def test_standalone_extractor_still_verifies_home_depot() -> None:
    original = gzip.decompress((EVIDENCE.parent / "originals/hd-20250202.htm.gz").read_bytes())
    result = run_rules(filing_inventory(original), {
        "provenance": {"kind": "local_original"}, "form": "10-K", "company": None,
        "filing_date": None, "source_url": None, "accession": None,
    })
    assert result["stop"] is None
    assert [(fact["reporting_period"]["fiscal_year"], fact["status"])
            for fact in result["observations"]] == [(2022, "verified"), (2023, "verified"), (2024, "verified")]
