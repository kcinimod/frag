"""Original evidence controls using labeled synthetic annual reports."""

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from frag.annual_note_claims import interpret_notes
from frag.annual_note_claims import NoteSource
from frag.annual_disclosure_scope import _note_context
from frag.citations import citation_text
from frag.filing_claims import position_reference
from frag.income_html import table_grid
from frag.revenue_selection import filing_inventory
from frag.store import SourceStore


BRIDGE = ("Note 4 explains that the river division is shown apart from revenue on the Consolidated Statements "
          "of Operations for all periods presented.")
EXCLUDED = "The river division held-for-sale results are presented separately. Its revenue was 21."
CONTRADICTED = "The restatement corrects FY2025 consolidated reported revenues to 99 for the same reporting basis."
UNRELATED = "Note 4 contains an equipment disposal date for the river division."


@pytest.mark.parametrize("mode", ["qualified", "same_scope", "same_scope_unresolved", "missing", "wrong_period", "unrelated"])
def test_gate_requires_matched_original_statement_and_scope_sources(mode: str) -> None:
    same_scope = mode.startswith("same_scope")
    disclosure = CONTRADICTED if same_scope else EXCLUDED
    original = f"""<html><body>
    <p>Consolidated Statements of Operations</p>
    <table><tr><td></td><td>December 31, 2025</td><td>December 31, 2024</td></tr>
    <tr><td>Revenue</td><td>85</td><td>81</td></tr>
    <tr><td>Income from ongoing operations</td><td>35</td><td>30</td></tr>
    <tr><td>Income from disposed operations</td><td>12</td><td>10</td></tr></table>
    <p>1. Reporting policies</p><p>{BRIDGE}</p><p>{UNRELATED}</p>
    <p>4. River division</p><p>{disclosure}</p><p>Other transactions are discussed below.</p>
    </body></html>""".encode()
    inventory = filing_inventory(original)
    table, = inventory.document.visible_tables
    header, revenue, *_ = table_grid(table)
    original_heading = next(block for block in inventory.document.blocks
                            if block.text == "Consolidated Statements of Operations")
    fact = {
        "fact_id": "synthetic-revenue-2025", "company": {"name": "Synthetic issuer"},
        "reporting_period": {"fiscal_year": 2025, "start": "2025-01-01", "end": "2025-12-31"},
        "scope": "consolidated", "currency": "USD", "normalized_amount": "85", "metric_label": "Revenue",
        "scale": 1, "status": "provisional", "unresolved_requirements": ["applicable_notes"],
        "locators": {"statement_heading": original_heading.locator(), "value": revenue.cells[1].locator(table),
                     "metric_label": revenue.cells[0].locator(table), "year_header": header.cells[1].locator(table)},
    }
    scope_calls = []

    def review(stage: str, payload: dict[str, Any]) -> str:
        evidence = json.loads(payload["messages"][1]["content"])
        if stage.startswith("notes-scope-"):
            scope_calls.append(stage)
            statement, context = (evidence[key] for key in ("statement", "scope_context"))
            ref, = evidence["candidate"]["sources"]
            assert evidence["candidate"]["sources"][ref]["text"] == disclosure
            assert statement["sources"][statement["amount"]]["text"] == "85"
            assert statement["sources"][statement["period"]]["text"] == "December 31, 2025"
            scope_ref, = (key for key, source in context.items() if source["text"] == BRIDGE)
            prior_period = position_reference(header.cells[2].cell.locator())
            unrelated = next(block for block in inventory.document.blocks if block.text == UNRELATED)
            return json.dumps({"claims": [{
                "relationship": "same_scope_conflict" if same_scope else "explains_exclusion",
                "reason": "Original FY2025 reported revenue is contradicted." if same_scope
                else "The statement separately presents results of the excluded river division.",
                "fiscal_year": 2025, "statement_amount": statement["amount"],
                "statement_period": prior_period if mode == "wrong_period" else statement["period"],
                "disclosure": ref,
                "scope_evidence": {"missing": None, "unrelated": position_reference(unrelated.locator())}.get(mode, scope_ref),
            }]})
        status = "unresolved" if mode == "same_scope_unresolved" else "conflicting"
        return json.dumps({"claims": [{"candidate": key, "status": status,
                                      "reason": "The disclosure appears to disagree with the selected amount."}
                                     for key in evidence["candidates"]]})

    result, receipt = interpret_notes(inventory, {"facts": [fact]}, review, 2025, adjudicate_disclosure_scope=True)
    year = result["facts"][0]
    assert len(scope_calls) == 1
    assert receipt["scope_version"] == "annual-disclosure-scope-v2"
    expected_status = "invalid_reply" if mode in {"missing", "wrong_period", "unrelated"} else "received"
    assert receipt["calls"][scope_calls[0]]["status"] == expected_status
    outcome = receipt["outcomes"][year["fact_id"]]
    decision, = outcome["decisions"]
    if mode == "qualified":
        assert decision["status"] == "supported"
        assert decision["scope"] == "explains_exclusion"
        assert all("appears to disagree" not in gap for gap in outcome["gaps"])
        excerpts = [citation_text(original, inventory.original_sha256, note) for note in year["applicable_notes"]]
        assert any(BRIDGE in item for item in excerpts)
        assert any(EXCLUDED in item for item in excerpts)
    else:
        assert decision["status"] == "conflicting"
        if mode == "same_scope_unresolved":
            assert decision["scope"] == "same_scope_conflict"
            assert "Original FY2025 reported revenue is contradicted." in outcome["gaps"]
        else:
            assert any("appears to disagree" in gap for gap in outcome["gaps"])
    assert year["status"] == "provisional"
    assert any("revenue recognition" in gap for gap in outcome["gaps"])


def test_discontinued_scope_links_to_the_named_business_across_sections() -> None:
    classification = "We determined that the River business met the held for sale and discontinued operations accounting criteria."
    actual = ("The results of River are presented as discontinued operations in the accompanying "
              "Consolidated Statements of Operations for all periods presented.")
    original = {
        ref: NoteSource(text, {"start": {"line": int(ref.split(":")[0]), "character": 1}})
        for ref, text in {
            "4:1": "Note 1. Reporting policies",
            "5:1": actual,
            "6:1": actual.replace("River", "Harbor"),
            "7:1": actual.replace("all periods presented", "fiscal 2022"),
            "8:1": "Note 2. Controls",
            "9:1": classification,
        }.items()
    }
    context, scope_refs = _note_context(
        original, {"9:1": original["9:1"]}, {"locators": {"value": {"line": 3, "character": 1}}},
        "Consolidated Statements of Operations",
    )
    assert scope_refs == ["5:1"]
    assert context["5:1"].text == actual


def test_scope_preview_retries_eligible_prior_observations_and_keeps_verified_facts(tmp_path: Path) -> None:
    store = SourceStore(tmp_path, recognition_model=lambda *_: pytest.fail("Unexpected model call."))
    source_id = "synthetic-source"
    previous, _, _, current = store._recognition_lookup_keys(source_id)

    def prepared(year: int, status: str, requirements: list[str]) -> str:
        return json.dumps({"facts": [{"reporting_period": {"fiscal_year": year}, "status": status,
                                      "unresolved_requirements": requirements}]})

    with sqlite3.connect(tmp_path / "recognition-coverage.sqlite3") as connection:
        connection.execute("CREATE TABLE recognition_lookups (source_key TEXT, fiscal_year INTEGER, "
                           "quality INTEGER NOT NULL, result TEXT)")
        connection.executemany("INSERT INTO recognition_lookups VALUES (?, ?, ?, ?)", [
            (previous, 2022, 1, prepared(2022, "provisional", ["statement_currency"])),
            (previous, 2023, 1, prepared(2023, "provisional", ["applicable_notes"])),
            (previous, 2024, 2, prepared(2024, "verified", [])),
            (current, 2024, 1, prepared(2024, "provisional", ["applicable_notes"])),
            (current, 2025, 1, prepared(2025, "provisional", ["applicable_notes"])),
        ])
    connection.close()
    loaded = store._prepared_recognition(source_id)
    assert loaded is not None
    assert loaded["recognition_retryable_years"] == [2023]
    assert {fact["reporting_period"]["fiscal_year"]: fact["status"] for fact in loaded["facts"]} == {
        2022: "provisional", 2023: "provisional", 2024: "verified", 2025: "provisional",
    }
