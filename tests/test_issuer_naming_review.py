"""Replay the AbbVie and CDW issuer naming review through annual revenue lookup."""

import gzip
import importlib
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import pytest

from frag.annual_note_claims import NoteDiscoveryCache
from frag.citations import citation_text
from test_model_periods import EVALUATION, evaluation_case


BASELINE = "interval-and-name-repair/captures.zip"
ISSUE_152 = "remaining-evidence/captures.zip"
CONTROL_RECORDS = EVALUATION / "abbvie-cdw-naming-review/synthetic-controls.json.gz"
EXPECTED_CELLS = {
    "ABBV": (94, 3, (3, "56,334"), (7, "54,318"), (11, "58,054")),
    "CDW": (31, 4, (3, "20,998.7"), (7, "21,376.0"), (11, "23,748.7")),
}
VALUE_CHARACTERS = {"ABBV": (1520785, 1521657, 1522530), "CDW": (1009094, 1009999, 1010904)}
REVIEWED_PASSAGES = {
    "ABBV": ((474226, "fiscal year ended December 31, 2024"),
             (884169, "fiscal year ended December 31, 2023")),
    "CDW": ((242923, "fiscal year ended December 31, 2024"),
            (1266376, "fiscal year ended December 31."),
            (1340029, "2024 annual reporting period")),
}
NAMING_CONTROLS = {
    "explicit": ("Fiscal year 2024 ended on December 31, 2024.", None),
    "conflicting": (
        "Fiscal year 2024 ended on December 31, 2024. Fiscal year 2025 ended on December 31, 2024.",
        "Direct filing sources disagree on the fiscal-year name",
    ),
    "wrong_interval": (
        "The fiscal year ended December 31, 2024. Fiscal year 2024 ended on December 30, 2024.",
        "December 31 close without defining a fiscal-year name",
    ),
}


@pytest.mark.parametrize("ticker", ["ABBV", "CDW"])
def test_original_fiscal_year_passages_reopen(ticker: str) -> None:
    archive, _ = evaluation_case(f"{ticker}-2024", captures_path=BASELINE)
    with ZipFile(BytesIO(archive)) as inputs:
        source, = json.loads(inputs.read("manifest.json"))["sources"]
        original = inputs.read(source["path"])
    for character, wording in REVIEWED_PASSAGES[ticker]:
        excerpt = citation_text(original, sha256(original).hexdigest(), {
            "title": "Issuer fiscal-year review", "original_element": True,
            "locator": {"line": 8, "character": character},
        })
        assert wording in excerpt


def append_synthetic_naming_passage(archive: bytes, passage: str) -> bytes:
    """Append a labeled synthetic control while preserving original cell positions."""
    buffer = BytesIO()
    with ZipFile(BytesIO(archive)) as saved, ZipFile(buffer, "w") as variant:
        manifest = json.loads(saved.read("manifest.json"))
        source, = manifest["sources"]
        original = saved.read(source["path"])
        before, closing, after = original.rpartition(b"</body>")
        assert closing
        changed = before + f"<div>{passage}</div>".encode() + closing + after
        source["synthetic_derivative_of_sha256"] = source["file_sha256"]["original.htm"]
        source["file_sha256"]["original.htm"] = sha256(changed).hexdigest()
        variant.writestr("manifest.json", json.dumps(manifest))
        variant.writestr(source["path"], changed)
    return buffer.getvalue()


def replay_review(
    monkeypatch: pytest.MonkeyPatch, case_id: str, passage: str = "", *, captures_path: str = BASELINE,
    infer_fiscal_year_names: bool = False, skip_naming_replies: bool = False,
) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive, saved = evaluation_case(case_id, captures_path=captures_path)
    if passage:
        archive = append_synthetic_naming_passage(archive, passage)
    stages = []

    def reply(_: str, stage: str, request: dict[str, Any]) -> str:
        stages.append(stage)
        if skip_naming_replies and stage.startswith(("period-names-", "period-naming-evidence-",
                                                     "period-calendar-", "period-comparative-revenue-names")):
            return '{"claims":[]}'
        if passage and stage.startswith("period-names-"):
            excerpts = json.loads(request["messages"][1]["content"])
            nominations = [ref for ref, excerpt in excerpts.items() if excerpt["text"] in passage]
            return json.dumps({"claims": nominations})
        if passage and stage.startswith("period-confirm-"):
            year = json.loads(request["messages"][1]["content"])["specified_fiscal_year"]
            return json.dumps({"claims": [{"role": "period_end", "name": f"Fiscal year {year}"}]})
        if (passage or infer_fiscal_year_names) and stage.startswith(("money-", "notes-")):
            return '{"claims":[]}'
        return str(runner.replay_case(saved, stage, request))

    result = runner.run(
        archive, reply, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        note_discovery_cache=NoteDiscoveryCache(), planner_alias="frag-qwen25-15b-q4km",
        validate_primary_statement=True, match_fiscal_calendar_evidence=True, ground_period_absence=True,
        semantic_statement_review=False,
        scoped_interval_headers=True, match_tagged_fiscal_year_names=True,
        **({"infer_fiscal_year_names": True} if infer_fiscal_year_names else {}),
    )[case_id]
    return result, saved, stages


ISSUE_161 = "post-152-followup/captures.zip"


@pytest.mark.parametrize("ticker", ["ABBV", "CDW", "ALGN", "XYL"])
@pytest.mark.parametrize("year", [2022, 2023, 2024])
def test_inferred_label_is_disclosed_before_monetary_verification(
    monkeypatch: pytest.MonkeyPatch, ticker: str, year: int,
) -> None:
    result, _, stages = replay_review(
        monkeypatch, f"{ticker}-{year}", captures_path=ISSUE_161, infer_fiscal_year_names=True,
    )

    answer = result["lookup"]["answer"]
    assert answer["status"] == "evidence_unavailable"
    assert answer["fiscal_year_inference"] == f"FY{year} inferred from the filing’s annual reporting dates."
    assert any(stage.startswith("money-") for stage in stages)
    assert any(f"Fiscal-year inference evidence for FY{year}" == item["title"] for item in answer["citations"])
    assert all(isinstance(excerpt, str) for excerpt in result["citation_excerpts"].values())


@pytest.mark.parametrize("ticker", ["ABBV", "CDW"])
def test_inferred_statement_inventory_discloses_each_label(monkeypatch: pytest.MonkeyPatch, ticker: str) -> None:
    result, _, stages = replay_review(
        monkeypatch, f"{ticker}-2021", captures_path=ISSUE_161, infer_fiscal_year_names=True,
    )
    answer = result["lookup"]["answer"]
    assert answer["reason"] == "absent"
    assert answer["fiscal_year_inference"] == "FY2022, FY2023, FY2024 inferred from the filing’s annual reporting dates."
    assert result["statement_periods"]["inferred_fiscal_years"] == [2022, 2023, 2024]
    assert not any(stage.startswith("money-") for stage in stages)
    assert all(isinstance(excerpt, str) for excerpt in result["citation_excerpts"].values())


@pytest.mark.parametrize(("passage", "expected"), [
    ("Fiscal year 2024 ended on December 31, 2024.", 2024),
    ("Fiscal year 2024 ended on December 31, 2024. Fiscal year 2025 ended on December 31, 2024.", None),
])
def test_issuer_assignment_takes_priority_over_inference(
    monkeypatch: pytest.MonkeyPatch, passage: str, expected: int | None,
) -> None:
    result, _, _ = replay_review(
        monkeypatch, "CDW-2024", passage, captures_path=ISSUE_161, infer_fiscal_year_names=True,
    )
    answer = result["lookup"]["answer"]
    current = next(item for item in answer["dated_observations"] if item["end"] == "2024-12-31")
    assert current.get("fiscal_year") == expected
    assert "fiscal_year_inference" not in answer
    assert "fiscal_year_inferred" not in current


def test_noncalendar_year_retains_issuer_naming(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result, _, _ = replay_review(
        monkeypatch, "J-2025", captures_path=ISSUE_161, infer_fiscal_year_names=True,
    )
    answer = result["lookup"]["answer"]
    assert "fiscal_year_inference" not in answer
    current = next(item for item in answer["dated_observations"] if item["end"] == "2025-09-26")
    assert current["fiscal_year"] == 2025


def test_noncalendar_closing_date_alone_does_not_establish_a_label(monkeypatch: pytest.MonkeyPatch) -> None:
    result, _, _ = replay_review(
        monkeypatch, "J-2025", captures_path=ISSUE_161, infer_fiscal_year_names=True, skip_naming_replies=True,
    )
    answer = result["lookup"]["answer"]
    current = next(item for item in answer["dated_observations"] if item["end"] == "2025-09-26")
    assert current["start"] == "2024-09-28"
    assert "fiscal_year" not in current
    assert "fiscal_year_inference" not in answer


@pytest.mark.parametrize("ticker", ["ABBV", "CDW"])
@pytest.mark.parametrize("year", [2022, 2023, 2024])
@pytest.mark.parametrize("captures_path", [BASELINE, ISSUE_152], ids=["issue141", "issue152"])
def test_lookup_preserves_dated_cells_when_issuer_names_are_unavailable(
    monkeypatch: pytest.MonkeyPatch, ticker: str, year: int, captures_path: str,
) -> None:
    result, saved, stages = replay_review(monkeypatch, f"{ticker}-{year}", captures_path=captures_path)
    assert result == saved
    assert all(isinstance(excerpt, str) for excerpt in result["citation_excerpts"].values())
    answer = result["lookup"]["answer"]
    assert answer["reason"] == "unverified"
    assert "did not establish a unique fiscal-year name" in answer["message"]
    table, row, *cells = EXPECTED_CELLS[ticker]
    observations = answer["dated_observations"]
    assert len(observations) == 3
    for index, (observation, (cell, amount), character) in enumerate(
        zip(observations, cells, VALUE_CHARACTERS[ticker], strict=True), 1,
    ):
        interval_year = 2025 - index
        assert (observation["start"], observation["end"]) == (f"{interval_year}-01-01", f"{interval_year}-12-31")
        assert (observation["value"]["table"], observation["value"]["row"], observation["value"]["cell"]) == (table, row, cell)
        assert (observation["value"]["line"], observation["value"]["character"]) == (8, character)
        assert "fiscal_year" not in observation
        assert amount in result["citation_excerpts"][f"dated-revenue-{index}"]
    if ticker == "CDW":
        assert "December 31 close without defining a fiscal-year name" in answer["message"]
    assert not any(stage.startswith(("money-", "notes-")) for stage in stages)


@pytest.mark.parametrize("control", NAMING_CONTROLS)
def test_lookup_requires_a_unique_name_for_the_exact_interval(
    monkeypatch: pytest.MonkeyPatch, control: str,
) -> None:
    passage, gap = NAMING_CONTROLS[control]
    result, _, stages = replay_review(monkeypatch, "CDW-2024", passage)
    saved = json.loads(gzip.decompress(CONTROL_RECORDS.read_bytes()))
    assert result == saved[control]
    answer = result["lookup"]["answer"]
    current = result["period_interpretation"]["dated_observations"][0]
    assert current["raw_amount"] == "20,998.7"
    assert current["end"] == "2024-12-31"
    assert answer["reason"] == "unverified"
    if gap is None:
        assert current["fiscal_year"] == 2024
        assert any(passage in excerpt for key, excerpt in result["citation_excerpts"].items()
                   if key.startswith("fiscal-year-name-") and isinstance(excerpt, str))
        assert any(stage.startswith("money-") for stage in stages)
    else:
        assert "fiscal_year" not in current
        assert gap in current["gap"]
        assert not any(stage.startswith(("money-", "notes-")) for stage in stages)
