"""Reopen the original HEICO monetary evidence through the annual revenue lookup."""

import gzip
import importlib
import json
from pathlib import Path
from typing import Any

import pytest

from frag.filing_claims import project_annual_lookup_replay
from frag.annual_note_claims import NoteDiscoveryCache
from frag.local_model import ModelUnavailable
from test_model_periods import EVALUATION, alter_original_heading, evaluation_case


BASELINE = "interval-and-name-repair/captures.zip"
FOCUSED_RECORDS = EVALUATION / "heico-monetary-review/cases.json.gz"
CAPTION = "(in thousands, except per share data)"
EXPECTED = {
    2023: (847068, 8, "2,968,105", "2968105000"),
    2024: (846503, 5, "3,857,669", "3857669000"),
    2025: (845939, 2, "4,485,044", "4485044000"),
}
SYNTHETIC_SOURCE_EDITS = {
    "ambiguous_currency": (842817, ">Index</a>", ">    $</a>"),
    "missing_currency": (846160, '$<ix:nonFraction unitRef="usd"', ' <ix:nonFraction unitRef="usd"'),
    "missing_scale": (843230, CAPTION, "(see statement captions)".ljust(len(CAPTION))),
    "conflicting_currency": (13039, '<xbrli:unit id="usd"><xbrli:measure>iso4217:USD',
                             '<xbrli:unit id="usd"><xbrli:measure>iso4217:CAD'),
    "conflicting_scale": (846275, 'scale="3" id="f-139"', 'scale="6" id="f-139"'),
}
CAPTION_GAP = "No valid monetary caption identifies the currency and scale for the revenue cell."
SCOPE_GAP = "The original monetary caption is unresolved, conflicting, or outside the revenue cell's scope."


@pytest.fixture(scope="module")
def focused_records() -> dict[str, Any]:
    records: dict[str, Any] = json.loads(gzip.decompress(FOCUSED_RECORDS.read_bytes()))
    return records


def replay_heico(
    monkeypatch: pytest.MonkeyPatch, year: int, control: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    case = f"HEI-{year}"
    archive, saved = evaluation_case(case, captures_path=BASELINE)
    edit = SYNTHETIC_SOURCE_EDITS.get(control or "")
    if edit:
        archive = alter_original_heading(archive, *edit)

    def reply(_: str, stage: str, request: dict[str, Any]) -> str:
        if stage == "money-review":
            evidence = json.loads(request["messages"][1]["content"])
            expected = {f"8:{character}": amount for character, _, amount, _ in EXPECTED.values()}
            accepted = []
            for claim in evidence["proposed"]:
                target = claim["target"]
                assert claim["currency_source"] == target
                assert claim["currency_text"] == f"${expected[target]}"
                assert claim["scale_source"] == "8:843230"
                assert claim["scale_text"] == CAPTION
                accepted.append(target)
            return json.dumps({"claims": accepted})
        if stage.startswith("notes-"):
            raise ModelUnavailable("No HEICO applicable-note replies were available in #141.")
        # Synthetic source edits preserve every locator. Reuse the recorded
        # selections and citations even when a request shows the edited text.
        if edit:
            ledger = saved["period_interpretation"] if stage.startswith(("period-", "money-")) else saved["search"]
            request = ledger["calls"][stage]["request"]
        if stage == "money-captions" and control == "wrong_column":
            retained = json.loads(runner.replay_case(saved, stage, request))
            claim, = (item for item in retained["claims"] if item["target"] == "8:845939")
            claim.update(currency_source="8:846503", currency_text="$3,857,669")
            return json.dumps(retained)
        return str(runner.replay_case(saved, stage, request))

    result = runner.run(
        archive, reply, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        note_discovery_cache=NoteDiscoveryCache(), planner_alias="frag-qwen25-15b-q4km",
        validate_primary_statement=True, match_fiscal_calendar_evidence=True, ground_period_absence=True,
        semantic_statement_review=False,
        scoped_interval_headers=True, match_tagged_fiscal_year_names=True,
    )[case]
    return result, saved


@pytest.mark.parametrize("year", EXPECTED)
def test_heico_recovers_monetary_locators_from_the_retained_reply(
    monkeypatch: pytest.MonkeyPatch, year: int, focused_records: dict[str, Any],
) -> None:
    result, baseline = replay_heico(monkeypatch, year)
    saved_replay = focused_records[f"HEI-{year}"]
    assert project_annual_lookup_replay(result, saved_replay) == saved_replay
    fact = result["lookup"]["fact"]
    assert fact is not None
    character, physical_cell, raw_amount, normalized = EXPECTED[year]
    locators = fact["locators"]
    assert fact["reporting_period"] == {
        "kind": "annual", "fiscal_year": year, "start": f"{year - 1}-11-01", "end": f"{year}-10-31",
    }
    assert fact["raw_amount"] == raw_amount
    assert fact["normalized_amount"] == normalized
    assert fact["currency"] == "USD"
    assert fact["scale"] == 1000
    assert locators["value"]["character"] == character
    assert (locators["value"]["table"], locators["value"]["row"], locators["value"]["cell"]) == (26, 5, physical_cell)
    assert locators["currency_symbol"] == locators["value"]
    assert locators["unit_header"] == {"line": 8, "character": 843230}
    excerpt = result["lookup"]["original_cell"]["excerpt"]
    assert all(text in excerpt.splitlines() for text in (CAPTION, f"${raw_amount}", "iso4217:USD"))
    assert all(isinstance(excerpt, str) for excerpt in result["citation_excerpts"].values())
    assert result["period_interpretation"]["calls"]["money-captions"] == (
        baseline["period_interpretation"]["calls"]["money-captions"]
    )
    assert result["lookup"]["answer"]["reason"] == "unverified"
    assert fact["unresolved_requirements"] == ["applicable_notes"]
    assert result["notes_interpretation"]["calls"]
    assert "could not review the original disclosures" in fact["applicable_notes_gap"]


@pytest.mark.parametrize(("control", "gap"), [
    ("ambiguous_currency", CAPTION_GAP),
    ("wrong_column", SCOPE_GAP),
    ("missing_currency", SCOPE_GAP),
    ("missing_scale", CAPTION_GAP),
    ("conflicting_currency", "inline XBRL unit and visible statement currency could not be reconciled"),
    ("conflicting_scale", "Inline XBRL scale conflicts with the visible statement scale"),
])
def test_heico_retains_dated_cell_when_monetary_evidence_fails(
    monkeypatch: pytest.MonkeyPatch, control: str, gap: str, focused_records: dict[str, Any],
) -> None:
    result, _ = replay_heico(monkeypatch, 2025, control)
    assert result == focused_records[control]
    assert result["notes_interpretation"] is None
    assert result["lookup"]["fact"] is None
    answer = result["lookup"]["answer"]
    assert answer["reason"] == "unverified"
    dated, = (item for item in result["period_interpretation"]["dated_observations"] if item["fiscal_year"] == 2025)
    assert (dated["start"], dated["end"]) == ("2024-11-01", "2025-10-31")
    assert dated["value"]["character"] == 845939
    assert gap in dated["gap"]
    assert "4,485,044" in result["citation_excerpts"]["dated-revenue-1"]
