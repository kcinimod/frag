"""Reopen Jacobs issuer labels through the annual revenue lookup."""

import gzip
import importlib
from io import BytesIO
import json
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import pytest

from frag import annual_statement_claims
from frag.annual_note_claims import NoteDiscoveryCache
from frag.citations import citation_text
from frag.collection import ask_collection
from frag.filing_claims import replay_claim_call
from frag.store import SourceMetadata, SourceStore
from test_model_periods import EVALUATION, PHASE, alter_original_heading, evaluation_case, replay_interval_repair


BASELINE = "interval-and-name-repair/captures.zip"
RECORDS = EVALUATION / "jacobs-issuer-naming-review/focused-lookups.json.gz"
OBSERVATIONS = (
    (2025, "2024-09-28", "2025-09-26", "12,029,783", 1433683),
    (2024, "2023-09-30", "2024-09-27", "11,500,941", 1434588),
    (2023, "2022-10-01", "2023-09-29", "10,851,420", 1435493),
)


@pytest.mark.parametrize("incomplete", [True, False], ids=["incomplete-json", "stock-plan"])
def test_active_ask_raises_only_the_fiscal_year_nomination_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, incomplete: bool,
) -> None:
    archive, baseline = evaluation_case("J-2025", captures_path=BASELINE)
    with ZipFile(BytesIO(archive)) as original_input:
        filing, = json.loads(original_input.read("manifest.json"))["sources"]
        original = original_input.read(filing["path"])
    statement_calls = baseline["search"]["calls"]
    period_calls = baseline["period_interpretation"]["calls"]
    recorded: dict[str, Any] = {}
    interpret_statement = annual_statement_claims.interpret_statement

    def capture(*args: Any, **options: Any) -> dict[str, Any]:
        # Use the archived statement review to reach the naming checks in isolation.
        options["semantic_statement_review"] = False
        result = interpret_statement(*args, **options)
        recorded.update(result)
        return result

    def model(stage: str, request: dict[str, Any]) -> str:
        if stage.startswith("statement-"):
            return replay_claim_call(statement_calls, stage, request)
        if stage == "period-comparative-revenue-names":
            return '{"claims":[]}'
        if stage.startswith("period-names-"):
            assert period_calls[stage]["request"] == request | {"max_tokens": 200}
            assert request["max_tokens"] == 256
            if stage == "period-names-3":
                if incomplete:
                    return '{"claims":['
                excerpts = json.loads(request["messages"][1]["content"])
                plan = next(key for key, item in excerpts.items() if "stock" in item["text"].lower())
                return json.dumps({"claims": [plan]})
            return replay_claim_call(period_calls, stage, period_calls[stage]["request"])
        return replay_claim_call(period_calls, stage, request)

    monkeypatch.setattr(annual_statement_claims, "interpret_statement", capture)
    store = SourceStore(tmp_path / "store", recognition_model=model)
    source = store.ingest_bytes(original, provenance="local_original", metadata=SourceMetadata(
        company=filing["issuer"], accession=filing["accession"], form="10-K",
    ))
    intent_reply = '{"operation":"lookup","issuer":"Jacobs","years":[2025],"equal_length":false,"clarification":null}'
    answer = ask_collection(store, "What was Jacobs revenue in FY2025?",
                            intent_model=lambda _: intent_reply, acquire=lambda *_: source)
    assert answer["status"] == "evidence_unavailable"
    assert "period_interpretation" in recorded, recorded.get("diagnostics")
    period = recorded["period_interpretation"]
    nomination = period["calls"]["period-names-3"]
    assert nomination["status"] == ("invalid_reply" if incomplete else "received")
    assert period["calls"]["period-comparative-revenue-names"]["request"]["max_tokens"] == 200
    assert all("fiscal_year" not in item for item in period["dated_observations"])
    if not incomplete:
        claimed, = json.loads(nomination["reply"])["claims"]
        line, character = map(int, claimed.split(":")[:2])
        assert any(item["source"]["start"] == {"line": line, "character": character}
                   and "does not explicitly assign" in item["reason"] for item in period["rejected_naming_nominations"])


def replay_jacobs_lookup(
    monkeypatch: pytest.MonkeyPatch, year: int, *, accept_comparisons: bool = True,
    mismatched_revenue: bool = False,
) -> dict[str, Any]:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    question = f"J-{year}"
    archive, baseline = evaluation_case(question, captures_path=BASELINE)
    if mismatched_revenue:
        archive = alter_original_heading(archive, 894665, "$12.03 billion", "$12.04 billion")
    _, monetary = evaluation_case("J-2025", captures_path="post-134-evidence-recovery/captures.zip")

    def reply(_: str, stage: str, request: dict[str, Any]) -> str:
        if stage == "period-comparative-revenue-names":
            choices = json.loads(request["messages"][1]["content"])
            return json.dumps({"claims": list(choices) if accept_comparisons else []})
        if stage.startswith("money-"):
            assert accept_comparisons and not mismatched_revenue
            return str(runner.replay_case(monetary, stage, request))
        if stage.startswith("notes-"):
            assert accept_comparisons and not mismatched_revenue
            return '{"claims":[]}'
        return str(runner.replay_case(baseline, stage, request))

    result = runner.run(
        archive, reply, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        note_discovery_cache=NoteDiscoveryCache(), planner_alias="frag-qwen25-15b-q4km",
        validate_primary_statement=True, match_fiscal_calendar_evidence=True, ground_period_absence=True,
        semantic_statement_review=False,
        scoped_interval_headers=True, match_tagged_fiscal_year_names=True,
    )[question]
    assert isinstance(result, dict)
    return result


@pytest.mark.parametrize("year", [2023, 2024, 2025])
def test_jacobs_issuer_comparison_binds_names_to_the_exact_revenue_intervals(
    monkeypatch: pytest.MonkeyPatch, year: int,
) -> None:
    result = replay_jacobs_lookup(monkeypatch, year)
    period = result["period_interpretation"]
    answer = result["lookup"]["answer"]
    assert answer["status"] == "evidence_unavailable"
    assert "applicable filing disclosures need verification" in answer["message"]
    assert "money-captions" in period["calls"]
    assert "money-review" in period["calls"]
    assert any(stage.startswith(f"notes-review-{year}-") for stage in result["notes_interpretation"]["calls"])
    archive, baseline = evaluation_case(f"J-{year}", captures_path=BASELINE)
    with ZipFile(BytesIO(archive)) as original_input:
        source, = json.loads(original_input.read("manifest.json"))["sources"]
        original = original_input.read(source["path"])
    for index, (item, expected) in enumerate(zip(period["dated_observations"], OBSERVATIONS, strict=True), 1):
        assert (item["fiscal_year"], item["start"], item["end"], item["raw_amount"], item["value"]["character"]) == expected
        assert item["fiscal_year_claims"][0]["fiscal_year"] == expected[0]
        citation = baseline["lookup"]["answer"]["citations"][index - 1]
        assert citation["context_locators"]["fiscal_calendar_1"] in item["calendar_sources"]
        assert citation["locator"] == item["value"]
        excerpt = citation_text(original, baseline["original_sha256"], citation)
        assert excerpt == baseline["citation_excerpts"][f"dated-revenue-{index}"]
        assert "Friday closest to September 30" in excerpt
        assert "basis of the number of workdays" in excerpt
        assert expected[2] in excerpt and expected[3] in excerpt
    naming = [value for key, value in result["citation_excerpts"].items() if key.startswith("fiscal-year-name-")]
    heading = "Fiscal 2025 Compared to Fiscal 2024" if year == 2025 else "Fiscal 2024 Compared to Fiscal 2023"
    assert any(heading in excerpt for excerpt in naming)
    assert all("which were divested" not in excerpt for excerpt in naming)
    retained = json.loads(gzip.decompress(RECORDS.read_bytes()))[f"J-{year}"]
    for key in ("search", "period_interpretation", "statement_periods", "original_sha256"):
        assert result[key] == retained[key]
    assert result["lookup"]["original_cell"] == retained["lookup"]["original_cell"]
    assert result["lookup"]["fact"]["fiscal_year_sources"] == retained["lookup"]["fact"]["fiscal_year_sources"]


def test_jacobs_spinco_date_alone_cannot_open_monetary_review(monkeypatch: pytest.MonkeyPatch) -> None:
    result = replay_jacobs_lookup(monkeypatch, 2025, accept_comparisons=False)
    period = result["period_interpretation"]
    rejected = period["rejected_naming_nominations"]
    spinco = next(item for item in rejected if item["source"]["start"] == {"line": 8, "character": 901169})
    archive, _ = evaluation_case("J-2025", captures_path=BASELINE)
    with ZipFile(BytesIO(archive)) as original_input:
        source, = json.loads(original_input.read("manifest.json"))["sources"]
        original = original_input.read(source["path"])
    excerpt = citation_text(original, result["original_sha256"],
                            {"title": "SpinCo disposal passage", "locator": spinco["source"]})
    assert "divested on September 27, 2024" in excerpt
    assert "financial results in fiscal year 2025" in excerpt
    assert not any(stage.startswith(("money-", "notes-")) for stage in period["calls"])
    assert "issuer fiscal-year name remains unresolved" in result["lookup"]["answer"]["message"]
    assert result == json.loads(gzip.decompress(RECORDS.read_bytes()))["spinco-only"]


def test_jacobs_rejects_a_comparison_that_does_not_match_consolidated_revenue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = replay_jacobs_lookup(monkeypatch, 2025, mismatched_revenue=True)
    period = result["period_interpretation"]
    assert [item.get("fiscal_year") for item in period["dated_observations"]] == [None, 2024, 2023]
    assert "issuer fiscal-year name remains unresolved" in result["lookup"]["answer"]["message"]
    assert not any(stage.startswith(("money-", "notes-")) for stage in period["calls"])
    assert result == json.loads(gzip.decompress(RECORDS.read_bytes()))["mismatched-revenue"]


@pytest.mark.parametrize("control", ["direct_name", "conflicting_name"])
def test_jacobs_retains_synthetic_naming_control_records(monkeypatch: pytest.MonkeyPatch, control: str) -> None:
    result, stages = replay_interval_repair(monkeypatch, "J-2025", control)
    assert ("money-captions" in stages) == (control == "direct_name")
    current, comparison, _ = result["period_interpretation"]["dated_observations"]
    assert comparison["fiscal_year_claims"] == []
    if control == "direct_name":
        assert current["fiscal_year"] == 2025
        assert "Fiscal year 2025 ended on September 26, 2025" in result["citation_excerpts"]["fiscal-year-name-1"]
    else:
        assert "fiscal_year" not in current
        assert "Direct filing sources disagree" in current["gap"]
    assert result == json.loads(gzip.decompress(RECORDS.read_bytes()))[control]
