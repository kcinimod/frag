"""Exercise original annual period claims at the normal model-assisted lookup seam."""

import gzip
import importlib
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import pytest

from frag.annual_note_claims import NoteDiscoveryCache
from frag.filing_claims import position_reference, replay_claim_call
from frag.local_model import InvalidModelResponse, ModelUnavailable
from frag.income_html import original_span, table_grid
from frag.lookup import lookup_citation
from frag.revenue_selection import Selection, extract_selection, filing_inventory
from frag.store import SourceError

PHASE = Path(__file__).resolve().parents[1] / "artifacts/phase06"
INPUTS = PHASE / "model-periods/inputs.zip"
INPUTS_SHA = "97857029f28dfb02c95d55c1c5bbe09064575ed7e61f8e3043a2db326d99996d"
RETAINED = PHASE / "model-periods/live-run.json.gz"
EVALUATION = PHASE / "annual-lookup-evaluation"


def evaluation_case(
    case_id: str, *, revised: bool = False, captures_path: str | None = None,
) -> tuple[bytes, dict[str, Any]]:
    captures_path = captures_path or ("claims-regression/candidate-captures.zip" if revised else "captures.zip")
    with ZipFile(EVALUATION / captures_path) as captures:
        record = json.loads(gzip.decompress(captures.read(f"candidate/{case_id}.json.gz")))["case"]
    output = BytesIO()
    with ZipFile(EVALUATION / "custody.zip") as custody, \
            ZipFile(BytesIO(custody.read("runner/inputs.zip"))) as originals, ZipFile(output, "w") as selected:
        manifest = json.loads(originals.read("manifest.json"))
        question, = (item for item in manifest["questions"] if item["case_id"] == case_id)
        source, = (item for item in manifest["sources"] if item["accession"] == question["accession"])
        selected.writestr("manifest.json", json.dumps({"sources": [source], "questions": [question]}))
        selected.writestr(source["path"], originals.read(source["path"]))
    return output.getvalue(), record


def alter_original_heading(archive: bytes, start: int, printed: str, replacement: str, *, line: int = 8) -> bytes:
    """Make a same-length synthetic change to the original HTML and keep citation coordinates."""
    assert len(printed) == len(replacement)
    mutated = BytesIO()
    with ZipFile(BytesIO(archive)) as source, ZipFile(mutated, "w") as output:
        manifest = json.loads(source.read("manifest.json"))
        filing, = manifest["sources"]
        lines = source.read(filing["path"]).decode().split("\n")
        first, heading = lines[line - 1][:start], lines[line - 1][start:]
        assert printed in heading[:310]
        lines[line - 1] = first + heading.replace(printed, replacement, 1)
        variant = "\n".join(lines).encode()
        filing["synthetic_derivative_of_sha256"] = filing["file_sha256"]["original.htm"]
        filing["file_sha256"]["original.htm"] = sha256(variant).hexdigest()
        output.writestr("manifest.json", json.dumps(manifest))
        output.writestr(filing["path"], variant)
    return mutated.getvalue()


ISSUE_141_BASELINE = "post-134-evidence-recovery/captures.zip"


def replay_interval_repair(
    monkeypatch: pytest.MonkeyPatch, case_id: str, control: str = "",
) -> tuple[dict[str, Any], list[str]]:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive, before = evaluation_case(case_id, captures_path=ISSUE_141_BASELINE)
    _, earlier = evaluation_case(case_id, captures_path="combined-gap-recovery/captures.zip")
    if control in {"missing_heading", "conflicting_heading"}:
        replacement = "Other Notes September&#160;30" if control == "missing_heading" else "Years Ended September&#160;29"
        archive = alter_original_heading(archive, 1154645, "Years Ended September&#160;30", replacement)
    if control == "conflicting_start":
        archive = alter_original_heading(archive, 4494, "2024-10-01", "2024-10-02")
    authored = {
        "direct_name": "Fiscal year 2025 ended on September 26, 2025.",
        "conflicting_name": "Fiscal year 2025 ended on September 26, 2025. Fiscal year 2026 ended on September 26, 2025.",
        "ordered_names": (
            "Fiscal years 2024 and 2025 were years ending on September 27, 2024 and September 26, 2025, respectively."
        ),
    }.get(control)
    if authored:
        changed = BytesIO()
        with ZipFile(BytesIO(archive)) as saved, ZipFile(changed, "w") as output:
            manifest = json.loads(saved.read("manifest.json"))
            source, = manifest["sources"]
            original = saved.read(source["path"])
            assert b"</body>" in original
            original = original.replace(b"</body>", f"<div>{authored}</div></body>".encode(), 1)
            source["synthetic_derivative_of_sha256"] = source["file_sha256"]["original.htm"]
            source["file_sha256"]["original.htm"] = sha256(original).hexdigest()
            output.writestr("manifest.json", json.dumps(manifest))
            output.writestr(source["path"], original)
        archive = changed.getvalue()
    stages: list[str] = []

    def reply(_: str, stage: str, request: dict[str, Any]) -> str:
        stages.append(stage)
        if control == "retained_answer" and stage.startswith(("money-", "notes-")):
            return str(runner.replay_case(before, stage, request))
        if control == "retained_notes" and stage.startswith("money-"):
            return str(runner.replay_case(earlier, stage, request))
        if control == "retained_notes" and stage.startswith("notes-review-") and stage.endswith("-1"):
            evidence = json.loads(request["messages"][1]["content"])
            assert evidence["observation"]["reporting_period"] == earlier["lookup"]["fact"]["reporting_period"]
        if stage.startswith("notes-"):
            return '{"claims":[]}'
        if stage.startswith("money-"):
            return '{"claims":[]}'
        if authored and stage.startswith("period-names-"):
            excerpts = json.loads(request["messages"][1]["content"])
            return json.dumps({"claims": [key for key, excerpt in excerpts.items() if excerpt["text"] in authored]})
        if authored and stage.startswith("period-confirm-"):
            evidence = json.loads(request["messages"][1]["content"])
            year = evidence["specified_fiscal_year"]
            return json.dumps({"claims": [{"role": "period_end", "name": f"Fiscal year {year}"}]})
        ledger = before["search"] if stage.startswith("statement-") else before["period_interpretation"]
        if stage not in ledger["calls"]:
            return '{"claims":[]}'
        saved = ledger["calls"][stage]["request"]
        # The retained scoped reply omitted the caption. Reuse that reply to
        # exercise whether the original governing source can complete it.
        if not control and stage.startswith("statement-"):
            return str(runner.replay_case(before, stage, request))
        replayed = str(runner.replay_case(before, stage, saved))
        if stage == "period-scoped-interval-chains" and control == "wrong_column":
            claims = json.loads(replayed)["claims"]
            claims[0]["sources"] = ["8:1154646", "8:1156068"]
            return json.dumps({"claims": claims})
        return replayed

    result = runner.run(
        archive, reply, model_statements=True, model_money=True, model_notes=True,
        validate_primary_statement=True, recover_fiscal_year_names=True, ground_period_absence=True,
        semantic_statement_review=False,
        scoped_interval_headers=True, match_fiscal_calendar_evidence=True, match_tagged_fiscal_year_names=True,
        note_discovery_cache=NoteDiscoveryCache(), planner_alias="frag-qwen25-15b-q4km",
    )[case_id]
    actual = result["period_interpretation"]["dated_observations"]
    for history in (earlier, before):
        expected = history["period_interpretation"]["dated_observations"]
        assert [row["value"] for row in actual] == [row["value"] for row in expected]
    return result, stages


@pytest.mark.parametrize("year", [2023, 2024, 2025])
def test_becton_dickinson_lookup_reopens_the_shared_heading_and_each_year(
    monkeypatch: pytest.MonkeyPatch, year: int,
) -> None:
    result, stages = replay_interval_repair(monkeypatch, f"BDX-{year}")
    assert "money-captions" in stages
    for index, (item, fiscal_year, position) in enumerate(zip(
        result["period_interpretation"]["dated_observations"],
        [2025, 2024, 2023], ["8:1155822", "8:1156068", "8:1156314"], strict=True,
    ), 1):
        assert (item["start"], item["end"], item["fiscal_year"]) == (
            f"{fiscal_year - 1}-10-01", f"{fiscal_year}-09-30", fiscal_year,
        )
        assert [position_reference(ref) for ref in item["annual_sources"]] == ["8:1154646", position]
        excerpt = result["citation_excerpts"][f"dated-revenue-{index}"]
        assert "Years Ended September 30" in excerpt
        assert f"\n{fiscal_year}\n" in excerpt


@pytest.mark.parametrize(("control", "reason"), [
    ("missing_heading", "governing annual duration"),
    ("wrong_column", "another physical column"),
    ("conflicting_heading", "tagged end date"),
    ("conflicting_start", "tagged start"),
])
def test_becton_dickinson_lookup_preserves_the_dated_cell_after_rejecting_headings(
    monkeypatch: pytest.MonkeyPatch, control: str, reason: str,
) -> None:
    result, stages = replay_interval_repair(monkeypatch, "BDX-2025", control)
    first = result["lookup"]["answer"]["dated_observations"][0]
    assert first["raw_amount"] == "21,840"
    assert first["end"] == "2025-09-30"
    assert first["annual_sources"] == []
    assert reason in first["gap"]
    assert not any(stage.startswith(("money-", "notes-")) for stage in stages)


@pytest.mark.parametrize("year", [2023, 2024, 2025])
def test_becton_dickinson_lookup_reaches_the_retained_disclosure_outcome(
    monkeypatch: pytest.MonkeyPatch, year: int,
) -> None:
    case_id = f"BDX-{year}"
    _, earlier = evaluation_case(case_id, captures_path="combined-gap-recovery/captures.zip")
    result, stages = replay_interval_repair(monkeypatch, case_id, "retained_notes")
    assert any(stage.startswith("notes-review-") for stage in stages)
    assert result["lookup"]["answer"]["status"] == earlier["lookup"]["answer"]["status"] == "evidence_unavailable"
    assert "applicable filing disclosures" in result["lookup"]["answer"]["message"]
    assert result["lookup"]["original_cell"] == earlier["lookup"]["original_cell"]


@pytest.mark.parametrize("year", [2023, 2024, 2025])
def test_jacobs_lookup_reopens_calendar_and_stops_before_money_for_unresolved_names(
    monkeypatch: pytest.MonkeyPatch, year: int,
) -> None:
    result, stages = replay_interval_repair(monkeypatch, f"J-{year}")
    answer = result["lookup"]["answer"]
    assert answer["status"] == "evidence_unavailable"
    assert not any(stage.startswith(("money-", "notes-")) for stage in stages)
    for index, (item, interval) in enumerate(zip(answer["dated_observations"], [
        ("2024-09-28", "2025-09-26"), ("2023-09-30", "2024-09-27"), ("2022-10-01", "2023-09-29"),
    ], strict=True), 1):
        assert (item["start"], item["end"]) == interval
        assert item["annual_sources"]
        assert item["fiscal_year_claims"] == []
        assert "issuer" in item["gap"] and "name" in item["gap"]
        excerpt = result["citation_excerpts"][f"dated-revenue-{index}"]
        assert "Friday closest to September 30" in excerpt
        assert "which were divested" not in excerpt


@pytest.mark.parametrize("control", ["direct_name", "ordered_names", "conflicting_name"])
def test_jacobs_lookup_requires_a_unique_issuer_name_for_the_requested_interval(
    monkeypatch: pytest.MonkeyPatch, control: str,
) -> None:
    result, stages = replay_interval_repair(monkeypatch, "J-2025", control)
    answer = result["lookup"]["answer"]
    first = answer["dated_observations"][0]
    assert first["end"] == "2025-09-26"
    comparison = answer["dated_observations"][1]
    if control == "ordered_names":
        assert comparison["fiscal_year"] == 2024
        assert first["fiscal_year"] == 2025
        assert "respectively" in result["citation_excerpts"]["fiscal-year-name-1"]
        assert "money-captions" in stages
    elif control == "direct_name":
        assert comparison["fiscal_year_claims"] == []
        assert first["fiscal_year"] == 2025
        assert [claim["fiscal_year"] for claim in first["fiscal_year_claims"]] == [2025]
        assert "Fiscal year 2025 ended on September 26, 2025" in result["citation_excerpts"]["fiscal-year-name-1"]
        assert "money-captions" in stages
    else:
        assert comparison["fiscal_year_claims"] == []
        assert "fiscal_year" not in first
        assert "Direct filing sources disagree" in first["gap"]
        assert not any(stage.startswith(("money-", "notes-")) for stage in stages)


@pytest.mark.parametrize(("year", "amount"), [(2022, "564119000"), (2023, "728700000")])
def test_cava_lookup_keeps_the_comparative_name_from_a_coordinated_date_list(
    monkeypatch: pytest.MonkeyPatch, year: int, amount: str,
) -> None:
    result, stages = replay_interval_repair(monkeypatch, f"CAVA-{year}", "retained_answer")
    answer = result["lookup"]["answer"]
    assert answer["status"] == "answered"
    assert result["lookup"]["fact"]["normalized_amount"] == amount
    assert "money-captions" in stages
    assert any(
        "December 25, 2022" in text and f"fiscal {year}" in text
        for key, text in result["citation_excerpts"].items() if key.startswith("fiscal-year-name-")
    )


def test_targeted_annual_lookup_reuses_discovery_but_reviews_each_observation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    case_ids = ("SFM-2024", "SFM-2023")
    output = BytesIO()
    with ZipFile(EVALUATION / "custody.zip") as custody, \
            ZipFile(BytesIO(custody.read("runner/inputs.zip"))) as originals, ZipFile(output, "w") as selected:
        manifest = json.loads(originals.read("manifest.json"))
        questions = [item for item in manifest["questions"] if item["case_id"] in case_ids]
        source, = (item for item in manifest["sources"] if item["accession"] == questions[0]["accession"])
        selected.writestr("manifest.json", json.dumps({"sources": [source], "questions": questions}))
        selected.writestr(source["path"], originals.read(source["path"]))
    with ZipFile(EVALUATION / "fiscal-period-regression/captures.zip") as captures:
        baselines = {
            case_id: json.loads(gzip.decompress(captures.read(f"candidate/{case_id}.json.gz")))["case"]
            for case_id in case_ids
        }
    reviewed = set()

    def reply(case_id: str, stage: str, request: dict[str, Any]) -> str:
        if stage.startswith("notes-review-"):
            observation = json.loads(request["messages"][1]["content"])["observation"]
            assert observation["reporting_period"]["fiscal_year"] == int(case_id[-4:])
            reviewed.add(case_id)
            raise InvalidModelResponse("The local model ran out of output tokens.")
        return str(runner.replay_case(baselines[case_id], stage, request))

    cases = runner.run(
        output.getvalue(), reply, model_statements=True, model_money=True, model_notes=True,
        interval_header_chains=True, recover_fiscal_year_names=True, note_discovery_cache=NoteDiscoveryCache(),
    )
    assert reviewed == set(case_ids)
    for case_id, reused in zip(case_ids, (False, True), strict=True):
        case = cases[case_id]
        answer = case["lookup"]["answer"]
        assert answer["status"] == "evidence_unavailable"
        assert "could not review the original disclosures" in answer["message"]
        assert case["notes_interpretation"]["discovery"]["reused"] is reused
        assert case["lookup"]["original_cell"] == baselines[case_id]["lookup"]["original_cell"]


@pytest.mark.parametrize(("case_id", "passages"), [
    ("CAVA-2024", ("recognizes in-restaurant and digital revenue", "CPG revenue associated with dips")),
    ("WING-2023", ("disaggregation of revenue from contracts with customers", "186,455", "207,077")),
])
def test_annual_lookup_cites_original_revenue_disclosures(
    monkeypatch: pytest.MonkeyPatch, case_id: str, passages: tuple[str, ...],
) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive, baseline = evaluation_case(case_id, captures_path="combined-gap-recovery/captures.zip")

    def reply(_: str, stage: str, request: dict[str, Any]) -> str:
        if not stage.startswith("notes-"):
            return str(runner.replay_case(baseline, stage, request))
        candidates = json.loads(request["messages"][1]["content"])["candidates"]
        claims = []
        for key, candidate in candidates.items():
            topic = candidate["topic"]
            claims.append({"candidate": key, "status": "inapplicable" if topic == "revenue_qualification"
                           else "supported", "reason": "Original policy or table reviewed."})
        return json.dumps({"claims": claims})

    case = runner.run(
        archive, reply, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        note_discovery_cache=NoteDiscoveryCache(), planner_alias="frag-qwen25-15b-q4km",
        validate_primary_statement=True, match_fiscal_calendar_evidence=True, ground_period_absence=True,
        semantic_statement_review=False,
    )[case_id]
    excerpts = " ".join(value for key, value in case["citation_excerpts"].items() if key.startswith("disclosure-"))
    assert all(passage in excerpts for passage in passages)
    assert case["lookup"]["original_cell"] == baseline["lookup"]["original_cell"]
    answer = case["lookup"]["answer"]
    assert answer["status"] == "answered"


@pytest.mark.parametrize(("case_id", "heading", "dates"), [
    ("SFM-2024", "8:791813", ["8:792072", "8:792380", "8:792688"]),
    ("WING-2024", "8:710590", ["8:711039", "8:711365", "8:711691"]),
    ("BDX-2025", "8:1154646", ["8:1155822", "8:1156068", "8:1156314"]),
])
def test_candidate_lookup_reopens_original_annual_header_chains(
    monkeypatch: pytest.MonkeyPatch, case_id: str, heading: str, dates: list[str],
) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive, before = evaluation_case(case_id, revised=True)
    original = before["period_interpretation"]["dated_observations"]
    targets = [position_reference(item["value"]) for item in original]

    def reply(_case: str, stage: str, request: dict[str, Any]) -> str:
        if stage == "money-captions":
            return '{"claims":[]}'
        if stage != "period-interval-chains":
            return str(runner.replay_case(before, stage, request))
        chains = json.loads(request["messages"][1]["content"])["header_chains"]
        claims_schema = request["response_format"]["schema"]["properties"]["claims"]
        source_ids = claims_schema["items"]["properties"]["sources"]["items"]["enum"]
        assert {heading, *dates} <= set(source_ids)
        for target, date in zip(targets, dates, strict=True):
            sources = [source["id"] for source in chains[target]]
            assert sources.index(heading) < sources.index(date)
            assert set(sources).intersection(dates) == {date}
        return json.dumps({"claims": [
            {"target": target, "kind": "annual_period", "sources": [heading, date]}
            for target, date in zip(targets, dates, strict=True)
        ]})

    result = runner.run(archive, reply, model_statements=True, model_money=True, model_notes=True,
                        interval_header_chains=True)[case_id]
    assert result["selection"] == before["selection"]
    observations = result["period_interpretation"]["dated_observations"]
    for index, (item, previous, date) in enumerate(zip(observations, original, dates, strict=True), 1):
        assert all(item[key] == previous[key] for key in ("value", "start", "end"))
        assert [position_reference(source) for source in item["annual_sources"]] == [heading, date]
        excerpt = result["citation_excerpts"][f"dated-revenue-{index}"]
        assert ("Years Ended September 30" if case_id.startswith("BDX") else "Year Ended") in excerpt
        assert item["end"][:4] in excerpt
    assert result["lookup"]["answer"]["status"] == "evidence_unavailable"


@pytest.mark.parametrize(("case_id", "header", "dates"), [
    ("ABBV-2024", "8:1519310", ["8:1519573", "8:1519816", "8:1520059"]),
    ("ALGN-2024", "8:997868", ["8:998410", "8:998766", "8:999122"]),
    ("J-2025", "8:1431324", ["8:1432424", "8:1432689", "8:1432954"]),
    ("XYL-2024", "8:1670326", ["8:1670542", "8:1670780", "8:1671018"]),
])
def test_scoped_interval_lookup_binds_the_original_annual_caption(
    monkeypatch: pytest.MonkeyPatch, case_id: str, header: str, dates: list[str],
) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive, before = evaluation_case(case_id, captures_path="combined-gap-recovery/captures.zip")
    original = before["period_interpretation"]["dated_observations"]

    def reply(_: str, stage: str, request: dict[str, Any]) -> str:
        if stage == "period-scoped-interval-chains":
            evidence = json.loads(request["messages"][1]["content"])
            if case_id.startswith("XYL"):
                assert evidence["statement"]["id"] == "8:1669424"
                assert evidence["statement"]["text"] == "CONSOLIDATED INCOME STATEMENTS"
            if case_id.startswith("ALGN"):
                assert "PricewaterhouseCoopers" not in request["messages"][1]["content"]
            return json.dumps({"claims": [
                {"target": target, "kind": "annual_period", "sources": [header, date]}
                for target, date in zip(evidence["columns"], dates, strict=True)
            ]})
        return str(runner.replay_case(before, stage, request))

    result = runner.run(
        archive, reply, model_statements=True, validate_primary_statement=True, scoped_interval_headers=True,
        semantic_statement_review=False,
    )[case_id]
    assert result["selection"] == before["selection"]
    observations = result["period_interpretation"]["dated_observations"]
    for item, previous, day in zip(observations, original, dates, strict=True):
        assert all(item[key] == previous[key] for key in ("value", "start", "end", "inline_context"))
        assert [position_reference(ref) for ref in item["annual_sources"]] == [header, day]


@pytest.mark.parametrize(("control", "gap"), [
    ("wrong_column", "another physical column"),
    ("conflicting_date", "do not establish the tagged end date"),
    ("outside_scope", "outside the selected statement scope"),
    ("context_budget", "exceeded the reserved context budget"),
])
def test_scoped_interval_lookup_retains_original_cells_when_evidence_is_unresolved(
    monkeypatch: pytest.MonkeyPatch, control: str, gap: str,
) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive, before = evaluation_case("ALGN-2024", captures_path="combined-gap-recovery/captures.zip")
    if control == "conflicting_date":
        archive = alter_original_heading(archive, 998409, "2024", "2025")

    def reply(_: str, stage: str, request: dict[str, Any]) -> str:
        if stage == "period-scoped-interval-chains":
            if control == "context_budget":
                with ZipFile(EVALUATION / "combined-gap-recovery/captures.zip") as captures:
                    record = json.loads(gzip.decompress(captures.read("candidate/ALGN-2024.json.gz")))
                index = record["stages"].index("period-interval-chains")
                raise InvalidModelResponse(record["calls"][index]["reply"]["error"])
            sources = {
                "wrong_column": ["8:997868", "8:998766"],
                "conflicting_date": ["8:997868", "8:998410"],
                "outside_scope": ["8:980072", "8:998410"],
            }
            return json.dumps({"claims": [
                {"target": "8:999959", "kind": "annual_period", "sources": sources[control]},
            ]})
        if control == "conflicting_date":
            ledger = before["search"] if stage.startswith("statement-") else before["period_interpretation"]
            if stage in ledger["calls"]:
                request = ledger["calls"][stage]["request"]
        return str(runner.replay_case(before, stage, request))

    result = runner.run(
        archive, reply, model_statements=True, validate_primary_statement=True, scoped_interval_headers=True,
        semantic_statement_review=False,
    )["ALGN-2024"]
    first = result["period_interpretation"]["dated_observations"][0]
    assert first["value"] == before["period_interpretation"]["dated_observations"][0]["value"]
    assert first["end"] == "2024-12-31"
    assert first["annual_sources"] == []
    assert gap in first["gap"]
    assert result["lookup"]["answer"]["status"] == "evidence_unavailable"
    assert "3,999,012" in result["citation_excerpts"]["dated-revenue-1"]


def test_scoped_interval_lookup_rejects_an_omitted_conflicting_year(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive, before = evaluation_case("SFM-2024", captures_path="combined-gap-recovery/captures.zip")
    empty_cell = '<td style="width:14.051%"/>'
    archive = alter_original_heading(archive, 791415, empty_cell, "<td>2025</td>".ljust(len(empty_cell)))

    def reply(_: str, stage: str, request: dict[str, Any]) -> str:
        if stage == "period-scoped-interval-chains":
            return json.dumps({"claims": [
                {"target": "8:793412", "kind": "annual_period", "sources": ["8:791813", "8:792072"]},
            ]})
        ledger = before["search"] if stage.startswith("statement-") else before["period_interpretation"]
        return str(runner.replay_case(before, stage, ledger["calls"][stage]["request"]))

    result = runner.run(
        archive, reply, model_statements=True, validate_primary_statement=True, scoped_interval_headers=True,
        semantic_statement_review=False,
    )["SFM-2024"]
    first = result["period_interpretation"]["dated_observations"][0]
    assert first["end"] == "2024-12-29"
    assert first["annual_sources"] == []
    assert "physical column contains conflicting end dates" in first["gap"]


@pytest.mark.parametrize(("control", "gap"), [
    ("neighbor", "another physical column"),
    ("wrong_date", "do not establish the tagged end date"),
    ("missing_heading", "omits the shared header"),
    ("unrelated_caption", "omits the shared header"),
    ("backward", "not cited in reading order"),
])
def test_candidate_lookup_retains_dated_cell_after_rejecting_annual_header_chain(
    monkeypatch: pytest.MonkeyPatch, control: str, gap: str,
) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive, before = evaluation_case("SFM-2024", revised=True)
    if control == "wrong_date":
        archive = alter_original_heading(archive, 792071, "December 29, 2024", "December 28, 2024")

    def reply(_case: str, stage: str, request: dict[str, Any]) -> str:
        if stage == "period-interval-chains":
            sources = {
                "neighbor": ["8:791813", "8:792380"], "wrong_date": ["8:791813", "8:792072"],
                "missing_heading": ["8:792072"], "backward": ["8:792072", "8:791813"],
                "unrelated_caption": ["8:790786", "8:792072"],
            }
            return json.dumps({"claims": [
                {"target": "8:793412", "kind": "annual_period", "sources": sources[control]},
            ]})
        if control == "wrong_date" and stage in {"statement-31", "statement-review-31", "period-headers"}:
            ledger = "search" if stage.startswith("statement-") else "period_interpretation"
            return str(before[ledger]["calls"][stage]["reply"])
        return str(runner.replay_case(before, stage, request))

    result = runner.run(archive, reply, model_statements=True, model_money=True, model_notes=True,
                        interval_header_chains=True)["SFM-2024"]
    first = result["period_interpretation"]["dated_observations"][0]
    assert first["value"] == before["period_interpretation"]["dated_observations"][0]["value"]
    assert first["end"] == "2024-12-29"
    assert first["annual_sources"] == []
    assert gap in first["gap"]
    assert result["lookup"]["answer"]["status"] == "evidence_unavailable"
    assert result["lookup"]["fact"] is None
    assert "7,719,290" in result["citation_excerpts"]["dated-revenue-1"]


def test_candidate_lookup_rejects_annual_header_chain_with_unqualified_weekly_duration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive, before = evaluation_case("BDX-2025", revised=True)
    archive = alter_original_heading(archive, 1154645, "Years Ended September", "Weeks Ended September")

    def reply(_case: str, stage: str, request: dict[str, Any]) -> str:
        if stage == "period-interval-chains":
            assert "Weeks Ended September 30" in request["messages"][1]["content"]
            return json.dumps({"claims": [
                {"target": "8:1157028", "kind": "annual_period", "sources": ["8:1154646", "8:1155822"]},
            ]})
        if stage == "money-captions":
            return '{"claims":[]}'
        if stage.startswith("statement-"):
            return str(before["search"]["calls"][stage]["reply"])
        return str(runner.replay_case(before, stage, request))

    result = runner.run(archive, reply, model_statements=True, model_money=True, model_notes=True,
                        interval_header_chains=True)["BDX-2025"]
    first = result["period_interpretation"]["dated_observations"][0]
    assert first["value"] == before["period_interpretation"]["dated_observations"][0]["value"]
    assert first["annual_sources"] == []
    assert "does not establish an annual duration" in first["gap"]
    assert result["lookup"]["answer"]["status"] == "evidence_unavailable"


def test_candidate_lookup_keeps_validated_annual_header_chain_without_new_nomination(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive, before = evaluation_case("AVT-2025", revised=True)

    def reply(_case: str, stage: str, request: dict[str, Any]) -> str:
        if stage == "period-interval-chains":
            return '{"claims":[]}'
        return str(runner.replay_case(before, stage, request))

    result = runner.run(archive, reply, model_statements=True, model_money=True, model_notes=True,
                        interval_header_chains=True)["AVT-2025"]
    observations = result["period_interpretation"]["dated_observations"]
    assert result["selection"] == before["selection"]
    assert len(observations) == 3
    for item, previous in zip(observations, before["period_interpretation"]["dated_observations"], strict=True):
        assert len(item["annual_sources"]) == 3
        assert item["annual_sources"] == previous["annual_sources"]
    assert result["lookup"]["answer"]["status"] == "evidence_unavailable"


def test_candidate_lookup_recovers_avnet_names_from_original_accounting_policy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive, before = evaluation_case("AVT-2025", revised=True)

    def reply(_case: str, stage: str, request: dict[str, Any]) -> str:
        if stage == "period-naming-evidence-1":
            candidates = json.loads(request["messages"][1]["content"])
            assert "Saturday closest to June 30th" in candidates["48:3109"]["text"]
            return '{"claims":["48:3109"]}'
        if stage in {"period-external-headers", "money-captions"}:
            return '{"claims":[]}'
        return str(runner.replay_case(before, stage, request))

    result = runner.run(archive, reply, model_statements=True, model_money=True, model_notes=True,
                        recover_fiscal_year_names=True)["AVT-2025"]
    assert result["selection"] == before["selection"]
    periods = result["period_interpretation"]
    observations = periods["dated_observations"]
    assert [(item["start"], item["end"], item["fiscal_year"]) for item in observations] == [
        ("2024-06-30", "2025-06-28", 2025),
        ("2023-07-02", "2024-06-29", 2024),
        ("2022-07-03", "2023-07-01", 2023),
    ]
    for item, previous in zip(observations, before["period_interpretation"]["dated_observations"], strict=True):
        assert item["annual_sources"] == previous["annual_sources"]
        assert item["value"] == previous["value"]
        claim, = item["fiscal_year_claims"]
        assert claim["fiscal_year"] == item["fiscal_year"]
        locator, = claim["sources"]
        assert position_reference(locator["start"]) == "48:3109"
    rejected = [item["nomination"]["sources"] for item in periods["rejected_naming_nominations"]
                if item["stage"] == "period-headers"]
    assert rejected == [["44:10511"], ["44:11041"], ["44:11572"]]
    assert "Saturday closest to June 30th" in result["citation_excerpts"]["fiscal-year-name-1"]
    assert result["lookup"]["answer"]["status"] == "evidence_unavailable"


@pytest.mark.parametrize("incompatible_weeks", [False, True])
def test_candidate_lookup_names_wingstop_intervals_from_original_fiscal_calendar(
    monkeypatch: pytest.MonkeyPatch, incompatible_weeks: bool,
) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive, before = evaluation_case("WING-2024", captures_path="fiscal-period-regression/captures.zip")
    if incompatible_weeks:
        archive = alter_original_heading(archive, 939498, "52, 52, and 53 weeks", "52, 52, and 52 weeks")

    def reply(_case: str, stage: str, request: dict[str, Any]) -> str:
        if stage.startswith("notes-") or (
            stage.startswith("money-") and stage not in before["period_interpretation"]["calls"]
        ):
            raise ModelUnavailable("No retained reply.")
        return str(runner.replay_case(before, stage, request))

    result = runner.run(
        archive, reply, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        match_fiscal_calendar_evidence=True,
    )["WING-2024"]
    periods = result["period_interpretation"]
    observations = periods["dated_observations"]
    for row, prior in zip(observations, before["period_interpretation"]["dated_observations"], strict=True):
        assert (row["value"], row["annual_sources"]) == (prior["value"], prior["annual_sources"])
    if incompatible_weeks:
        assert all("fiscal_year" not in row and row["gap"] for row in observations)
        assert any(
            item["stage"] == "period-week-ending-policy" and "lengths do not agree" in item["reason"]
            for item in periods["rejected_naming_nominations"]
        )
    else:
        assert [(row["start"], row["end"], row["fiscal_year"]) for row in observations] == [
            ("2023-12-31", "2024-12-28", 2024),
            ("2023-01-01", "2023-12-30", 2023),
            ("2021-12-26", "2022-12-31", 2022),
        ]
        assert any(
            "Fiscal years 2024, 2023, and 2022 included 52, 52, and 53 weeks" in excerpt
            for excerpt in result["citation_excerpts"].values()
        )
    assert result["lookup"]["answer"]["status"] == "evidence_unavailable"


@pytest.mark.parametrize("mixed_periods", [False, True])
def test_candidate_lookup_reopens_becton_dickinson_names_with_matching_company_contexts(
    monkeypatch: pytest.MonkeyPatch, mixed_periods: bool,
) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive, before = evaluation_case("BDX-2025", captures_path="fiscal-period-regression/captures.zip")
    if mixed_periods:
        archive = alter_original_heading(archive, 1754351, 'contextRef="c-168"', 'contextRef="c-171"')

    def reply(_case: str, stage: str, request: dict[str, Any]) -> str:
        if stage.startswith("notes-") or (
            stage.startswith("money-") and stage not in before["period_interpretation"]["calls"]
        ):
            raise ModelUnavailable("No retained reply.")
        return str(runner.replay_case(before, stage, request))

    result = runner.run(
        archive, reply, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        match_fiscal_calendar_evidence=True,
    )["BDX-2025"]
    periods = result["period_interpretation"]
    observations = periods["dated_observations"]
    assert [(row["end"], row.get("fiscal_year")) for row in observations] == [
        ("2025-09-30", None if mixed_periods else 2025), ("2024-09-30", 2024), ("2023-09-30", 2023),
    ]
    for row, prior in zip(observations, before["period_interpretation"]["dated_observations"], strict=True):
        assert (row["value"], row["annual_sources"]) == (prior["value"], prior["annual_sources"])
        if "fiscal_year" in row:
            claim, = row["fiscal_year_claims"]
            assert len(claim["sources"]) == 2
    if mixed_periods:
        assert any(
            item["stage"] == "period-named-table" and "mixed or unresolved reporting periods" in item["reason"]
            for item in periods["rejected_naming_nominations"]
        )
    else:
        assert any("Fiscal Year 2025" in excerpt and key.startswith("fiscal-year-name-")
                   for key, excerpt in result["citation_excerpts"].items())
    assert result["lookup"]["answer"]["status"] == "evidence_unavailable"


@pytest.mark.parametrize("interrupted_prose", [False, True])
def test_candidate_lookup_reopens_heico_names_from_original_tagged_prose(
    monkeypatch: pytest.MonkeyPatch, interrupted_prose: bool,
) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    case_id = "HEI-2025"
    archive, before = evaluation_case(case_id, captures_path="combined-gap-recovery/captures.zip")
    if interrupted_prose:
        # Synthetic source: an intervening table must not connect names to amounts.
        variant = BytesIO()
        with ZipFile(BytesIO(archive)) as inputs, ZipFile(variant, "w") as output:
            manifest = json.loads(inputs.read("manifest.json"))
            filing, = manifest["sources"]
            original = inputs.read(filing["path"]).decode()
            paragraph = original_span(original.split("\n"), {"line": 8, "character": 2109852},
                                      {"line": 8, "character": 2111160})
            fragment = paragraph.replace("2025, 2024 and 2023", "2024, 2025 and 2023", 1)
            label_end = fragment.index("totaled $") + len("totaled $")
            fragment = fragment[:label_end] + "<table><tr><td>Unrelated table</td></tr></table>" + fragment[label_end:]
            changed = original.replace("</body>", fragment + "</body>", 1).encode()
            filing["file_sha256"]["original.htm"] = sha256(changed).hexdigest()
            output.writestr("manifest.json", json.dumps(manifest))
            output.writestr(filing["path"], changed)
        archive = variant.getvalue()

    def reply(_: str, stage: str, request: dict[str, Any]) -> str:
        if interrupted_prose and stage.startswith("statement-"):
            return str(before["search"]["calls"][stage]["reply"])
        if stage.startswith("notes-") or (
            stage.startswith("money-") and stage not in before["period_interpretation"]["calls"]
        ):
            raise ModelUnavailable("No retained downstream reply.")
        return str(runner.replay_case(before, stage, request))

    result = runner.run(
        archive, reply, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        validate_primary_statement=True, match_fiscal_calendar_evidence=True, ground_period_absence=True,
        semantic_statement_review=False,
        match_tagged_fiscal_year_names=True,
    )[case_id]
    observations = result["period_interpretation"]["dated_observations"]
    assert [(row["start"], row["end"], row["fiscal_year"]) for row in observations] == [
        ("2024-11-01", "2025-10-31", 2025),
        ("2023-11-01", "2024-10-31", 2024),
        ("2022-11-01", "2023-10-31", 2023),
    ]
    for row, prior in zip(observations, before["period_interpretation"]["dated_observations"], strict=True):
        assert (row["value"], row["annual_sources"]) == (prior["value"], prior["annual_sources"])
    assert any("fiscal 2025, 2024 and 2023 totaled $20.4 million, $17.6 million and $15.3 million, respectively"
               in excerpt
               for excerpt in result["citation_excerpts"].values())
    assert result["lookup"]["answer"]["status"] == "evidence_unavailable"


@pytest.mark.parametrize("control", ["cover_only", "wrong_weekday", "conflicting_name"])
def test_candidate_lookup_withholds_avnet_name_without_unique_issuer_evidence(
    monkeypatch: pytest.MonkeyPatch, control: str,
) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive, before = evaluation_case("AVT-2025", revised=True)
    if control != "cover_only":
        variant = BytesIO()
        with ZipFile(BytesIO(archive)) as original, ZipFile(variant, "w") as changed:
            manifest = json.loads(original.read("manifest.json"))
            source, = manifest["sources"]
            filing = original.read(source["path"])
            if control == "wrong_weekday":
                modified = filing.replace(b"Saturday closest to June", b"Thursday closest to June")
            else:
                modified = filing.replace(b"</body>", (
                    b"<div>Fiscal 2024 ended June 28, 2025, under the 2022 reporting convention.</div></body>"
                ), 1)
            assert modified != filing
            source["file_sha256"]["original.htm"] = sha256(modified).hexdigest()
            changed.writestr("manifest.json", json.dumps(manifest))
            changed.writestr(source["path"], modified)
        archive = variant.getvalue()

    def reply(_case: str, stage: str, request: dict[str, Any]) -> str:
        if stage.startswith("period-naming-evidence-"):
            candidates = json.loads(request["messages"][1]["content"])
            if control == "wrong_weekday":
                assert "48:3109" not in candidates
            return '{"claims":["48:3109"]}' if control == "conflicting_name" else '{"claims":[]}'
        if stage.startswith("period-names-") and control == "conflicting_name":
            candidates = json.loads(request["messages"][1]["content"])
            return json.dumps({"claims": [
                key for key, entry in candidates.items() if entry["text"].startswith("Fiscal 2024 ended June")
                and entry["pairs"] == [["2025-06-28", 2024]]
            ]})
        if stage.startswith("period-confirm-") and control == "conflicting_name":
            return '{"claims":[{"role":"period_end","name":"Fiscal 2024"}]}'
        if stage in {"period-external-headers", "money-captions"}:
            return '{"claims":[]}'
        return str(runner.replay_case(before, stage, request))

    result = runner.run(archive, reply, model_statements=True, model_money=True, model_notes=True,
                        recover_fiscal_year_names=True)["AVT-2025"]
    first = result["period_interpretation"]["dated_observations"][0]
    assert first["value"] == before["period_interpretation"]["dated_observations"][0]["value"]
    assert first["end"] == "2025-06-28"
    assert "fiscal_year" not in first
    if control == "conflicting_name":
        assert "disagree" in first["gap"]
        assert [claim["fiscal_year"] for claim in first["fiscal_year_claims"]] == [2024, 2025]
    else:
        assert "No directly cited issuer name or matching fiscal calendar" in first["gap"]
        assert first["fiscal_year_claims"] == []
    assert result["lookup"]["answer"]["status"] == "evidence_unavailable"
    assert result["lookup"]["fact"] is None


@pytest.mark.parametrize(("case_id", "selected", "unavailable"), [
    ("BDX-2025", True, False), ("ABBV-2024", False, False), ("BDX-2025", False, True),
])
def test_model_statement_distinguishes_rejected_nominations_from_competing_statements(
    monkeypatch: pytest.MonkeyPatch, case_id: str, selected: bool, unavailable: bool,
) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive, record = evaluation_case(case_id)

    def reply(_case: str, stage: str, request: dict[str, Any]) -> str:
        if unavailable and stage == "statement-53":
            raise TimeoutError("The disclosure table could not be reviewed.")
        if stage.startswith("statement-"):
            return replay_claim_call(record["search"]["calls"], stage, request)
        return '{"claims":[]}'

    result = runner.run(archive, reply, model_statements=True)[case_id]
    if selected:
        assert result["selection"] == {"table_id": "table-39", "row_id": "table-39/row-3"}
        assert "table-53" in result["search"]["rejected_nominations"]
        assert len(result["period_interpretation"]["dated_observations"]) == 3
    else:
        assert result["selection"] is None
        assert result["lookup"]["answer"]["status"] == "evidence_unavailable"
        if unavailable:
            assert result["search"]["calls"]["statement-53"]["status"] == "TimeoutError"


def test_primary_statement_validation_recovers_annual_row_over_geographic_table(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive, record = evaluation_case("ABBV-2024", captures_path="fiscal-period-regression/captures.zip")

    def reply(_case: str, stage: str, request: dict[str, Any]) -> str:
        if stage.startswith("statement-"):
            return replay_claim_call(record["search"]["calls"], stage, request)
        raise TimeoutError("Synthetic downstream verification gap.")

    result = runner.run(
        archive, reply, model_statements=True, model_money=True, model_notes=True, validate_primary_statement=True,
        semantic_statement_review=False,
    )["ABBV-2024"]
    assert result["selection"] == {"table_id": "table-94", "row_id": "table-94/row-3"}
    assert "table-220" in result["search"]["rejected_nominations"]
    assert result["lookup"]["answer"]["status"] == "evidence_unavailable"


@pytest.mark.parametrize(("control", "gap"), [
    ("competing", "Competing annual consolidated revenue rows"),
    ("competing_with_timeout", "Competing annual consolidated revenue rows"),
    ("component", "not the unique consolidated revenue total"),
    ("component_with_untagged_total", "not the unique consolidated revenue total"),
    ("component_with_unfamiliar_total", "not the unique consolidated revenue total"),
    ("interim", "identifies a disclosure or a nonannual scope"),
    ("segment", "identifies a disclosure or a nonannual scope"),
    ("supplemental", "does not show annual consolidated operating results and earnings"),
])
def test_primary_statement_validation_withholds_uncertain_rows(
    monkeypatch: pytest.MonkeyPatch, control: str, gap: str,
) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    # Synthetic filing and deliberately overconfident model replies.
    title = {
        "interim": "Unaudited Quarterly Consolidated Statements of Income",
        "segment": "Reportable Segment Results",
    }.get(control, "Consolidated Statements of Income")
    component_label = "Net sales" if control == "component_with_unfamiliar_total" else "Subscription revenue"
    original = """<ix:header>
      <ix:nonnumeric name="dei:DocumentType">10-K</ix:nonnumeric>
      <ix:nonnumeric name="dei:DocumentPeriodEndDate">2024-12-31</ix:nonnumeric>
      <ix:nonnumeric name="dei:EntityCentralIndexKey">0001234567</ix:nonnumeric>
      <xbrli:context id="annual"><xbrli:entity>
      <xbrli:identifier scheme="http://www.sec.gov/CIK">0001234567</xbrli:identifier>
      </xbrli:entity><xbrli:period><xbrli:startdate>2024-01-01</xbrli:startdate>
      <xbrli:enddate>2024-12-31</xbrli:enddate></xbrli:period></xbrli:context>
      </ix:header>"""
    row = '<tr><td>{}</td><td><ix:nonfraction name="us-gaap:{}" contextref="annual">{}</ix:nonfraction></td></tr>'
    table = f"<table><caption>{title}</caption><tr><td>Year Ended December 31, 2024</td></tr>"
    if control.startswith("component"):
        table += row.format(component_label, "Revenues", "80")
    if control == "component_with_untagged_total":
        table += "<tr><td>Revenue</td><td>100</td></tr>"
    elif control == "component_with_unfamiliar_total":
        table += row.format("Group takings", "Revenues", "100")
    else:
        table += row.format("Total revenue", "Revenues", "100")
    if control != "supplemental":
        table += row.format("Operating income", "OperatingIncomeLoss", "20")
    table += row.format("Net income", "NetIncomeLoss", "15")
    table += "</table>"
    table_count = {"competing": 2, "competing_with_timeout": 3}.get(control, 1)
    original_bytes = (original + table * table_count).encode()
    archive, _ = evaluation_case("ABBV-2024")
    with ZipFile(BytesIO(archive)) as saved:
        manifest = json.loads(saved.read("manifest.json"))
    source, = manifest["sources"]
    source["file_sha256"]["original.htm"] = sha256(original_bytes).hexdigest()
    output = BytesIO()
    with ZipFile(output, "w") as synthetic:
        synthetic.writestr("manifest.json", json.dumps(manifest))
        synthetic.writestr(source["path"], original_bytes)

    def reply(_case: str, stage: str, request: dict[str, Any]) -> str:
        if control == "competing_with_timeout" and stage == "statement-3":
            raise TimeoutError("Synthetic statement timeout.")
        if stage.startswith("statement-review-"):
            review = json.loads(request["messages"][1]["content"])
            return json.dumps({"claims": [{
                "heading_id": next(iter(review["headings"])),
                "revenue_row_id": review["proposed_row"],
                "earnings_row_id": next(reversed(review["rows"])),
            }]})
        assert stage.startswith("statement-")
        table_id = json.loads(request["messages"][1]["content"])["table"]
        return json.dumps({"claims": [{
            "kind": "consolidated_annual_revenue", "row": f"{table_id}/row-2", "title": title,
            "label": component_label if control.startswith("component") else "Total revenue",
        }]})

    case = runner.run(output.getvalue(), reply, model_statements=True, validate_primary_statement=True)["ABBV-2024"]
    assert case["selection"] is None
    assert case["lookup"]["answer"]["status"] == "evidence_unavailable"
    assert gap in case["lookup"]["answer"]["message"]
    if control.startswith("competing"):
        assert len(case["search"]["competing_statements"]) == 2
    else:
        assert gap in case["search"]["rejected_nominations"]["table-1"]


@pytest.mark.parametrize("include_fiscal_year", [False, True])
def test_model_period_schema_keeps_the_reporting_date_separate_from_the_fiscal_year(
    monkeypatch: pytest.MonkeyPatch, include_fiscal_year: bool,
) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive, record = evaluation_case("SFM-2022")

    def reply(_case: str, stage: str, request: dict[str, Any]) -> str:
        if stage.startswith("statement-"):
            return replay_claim_call(record["search"]["calls"], stage, request)
        if stage == "period-headers":
            schema = request["response_format"]["schema"]["properties"]["claims"]["items"]
            forms = {item["properties"]["kind"]["enum"][0]: item for item in schema["anyOf"]}
            assert "fiscal_year" not in forms["annual_period"]["properties"]
            assert "fiscal_year" in forms["fiscal_year_name"]["required"]
            assert forms["annual_period"]["additionalProperties"] is False
            saved_reply = str(record["period_interpretation"]["calls"][stage]["reply"])
            if include_fiscal_year:
                return saved_reply
            wrong_reply = json.loads(saved_reply)
            return json.dumps({"claims": [{key: value for key, value in claim.items() if key != "fiscal_year"}
                                         for claim in wrong_reply["claims"]]})
        if stage == "period-names-1":
            return '{"claims":["8:1009320:4"]}'
        if stage.startswith("period-confirm-"):
            return '{"claims":[{"role":"period_end","name":"Fiscal year 2022"}]}'
        return '{"claims":[]}'

    result = runner.run(archive, reply, model_statements=True)["SFM-2022"]
    fact = result["lookup"]["fact"]
    if include_fiscal_year:
        assert fact is None
        assert "period claim fields do not match its kind" in result["lookup"]["answer"]["message"]
        return
    assert fact["reporting_period"] == {"kind": "annual", "fiscal_year": 2022,
                                        "start": "2022-01-03", "end": "2023-01-01"}
    assert fact["normalized_amount"] == "6404223000"

# Independently checked coordinates and direct naming passages in the two original SEC filings.
REVIEW: dict[str, dict[str, Any]] = {
    "CRWD": {
        "table": "T28", "row": "T28R7", "cell": "8:1081515",
        "headers": ["8:1074748", "8:1075028"],
        "source": "8:721991", "year": 2025, "start": "2024-02-01", "end": "2025-01-31",
        "physical": (28, 7, 2), "amount": "3953624000",
    },
    "DLTR": {
        "table": "T31", "row": "T31R6", "cell": "8:659687",
        "headers": ["8:653027", "8:653538"],
        "source": "8:172883", "year": 2024, "start": "2024-02-04", "end": "2025-02-01",
        "physical": (31, 6, 3), "amount": "17578500000",
    },
}


def saved_control_reply(case: str, stage: str, request: dict[str, Any], control: str) -> str:
    """Supply authored replies at the same boundary as the local model."""
    expected = REVIEW[case]
    text = request["messages"][1]["content"]
    if not stage.startswith("period-"):
        identifier = expected["row" if stage.startswith("row-") else "table"]
        return json.dumps([identifier] if json.dumps(json.dumps(identifier)) in request["grammar"] else [])
    if stage.startswith("period-confirm-"):
        return json.dumps({"claims": [{"role": "period_end", "name": "Fiscal 2024"}
                                      if control == "conflict" else {"role": "other_date", "name": None}]})
    if stage.startswith("period-names-"):
        excerpts = json.loads(text)
        nominations = [ref for ref, excerpt in excerpts.items()
                       if ref.startswith(expected["source"] + ":")
                       and [expected["end"], expected["year"]] in excerpt["pairs"]]
        if control == "missing":
            nominations = []
        elif control == "invalid" and nominations:
            nominations = ["absent-source"]
        elif control == "conflict":
            nominations.extend(ref for ref, excerpt in excerpts.items()
                               if excerpt["text"].startswith("Fiscal 2024 ended on January 31, 2025,")
                               and excerpt["pairs"] == [["2025-01-31", 2024]])
        return json.dumps({"claims": nominations})
    claims = []
    if stage == "period-headers":
        headers = expected["headers"]
        if control == "wrong_column":
            headers = ["8:1074748", "8:1075338"]
        elif control == "missing_annual_header":
            headers = headers[-1:]
        form = request["response_format"]["schema"]["properties"]["claims"]["items"]
        fields = {"fiscal_year": None} if "anyOf" not in form else {}
        claims.append({"target": expected["cell"], "kind": "annual_period", "sources": headers, **fields})
    return json.dumps({"claims": claims})


def test_filing_lookup_replays_issuer_names_against_original_cells(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive = INPUTS.read_bytes()
    assert sha256(archive).hexdigest() == INPUTS_SHA
    saved = json.loads(gzip.decompress(RETAINED.read_bytes()))["cases"]

    def replay(case: str, stage: str, request: dict[str, Any]) -> str:
        record = saved[case]
        calls = (record["period_interpretation"]["calls"] if stage.startswith("period-")
                 else record["search"]["calls"])
        return replay_claim_call(calls, stage, request)

    result = runner.run(archive, replay)
    assert result == saved
    with pytest.raises(SourceError, match="saved filing interpretation request differs"):
        replay("CRWD", "period-headers", {})
    for ticker, expected in REVIEW.items():
        case = result[ticker]
        lookup = case["lookup"]
        assert lookup["fact"]["reporting_period"] == {
            "kind": "annual", "fiscal_year": expected["year"], "start": expected["start"], "end": expected["end"],
        }
        assert Decimal(lookup["fact"]["normalized_amount"]) == Decimal(expected["amount"])
        locator = lookup["original_cell"]["citation"]["locator"]
        assert (locator["table"], locator["row"], locator["cell"]) == expected["physical"]
        assert f'fiscal {expected["year"]}' in case["citation_excerpts"]["fiscal-year-name-1"]
        source = {
            "source_id": lookup["answer"]["source_id"], "facts": [lookup["fact"]],
            "period_interpretation": case["period_interpretation"],
        }
        assert lookup_citation(source, expected["year"], "fiscal-year-name-1") in lookup["answer"]["citations"]
    crowdstrike = result["CRWD"]["period_interpretation"]["dated_observations"][0]
    assert crowdstrike["cover_discrepancy"]["cover_fiscal_year"] == 2024
    assert crowdstrike["cover_discrepancy"]["fiscal_year"] == 2025
    dollar_tree = result["DLTR"]["period_interpretation"]["dated_observations"][0]
    assert "cover_discrepancy" not in dollar_tree


def test_model_lookup_cites_complete_original_inventory_for_absent_year(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    saved = json.loads(gzip.decompress((PHASE / "model-notes/live-run.json.gz").read_bytes()))["cases"]["CRWD"]
    output = BytesIO()
    with ZipFile(INPUTS) as source, ZipFile(output, "w") as archive:
        manifest = json.loads(source.read("manifest.json"))
        question = manifest["questions"][0]
        question.update(fiscal_year=2022, question="What was revenue in FY2022?")
        manifest["questions"] = [question]
        archive.writestr("manifest.json", json.dumps(manifest))
        original_path = manifest["sources"][0]["path"]
        archive.writestr(original_path, source.read(original_path))

    def replay(case: str, stage: str, request: dict[str, Any]) -> str:
        assert case == "CRWD"
        return str(runner.replay_case(saved, stage, request))

    result = runner.run(output.getvalue(), replay, model_statements=True, model_money=True, model_notes=True,
                        expanded_original_evidence=False, revised_claims=False)["CRWD"]
    answer = result["lookup"]["answer"]
    assert answer["status"] == "evidence_unavailable"
    assert answer["reason"] == "absent", answer["message"]
    excerpt = result["citation_excerpts"]["statement-periods"]
    assert "CONSOLIDATED STATEMENTS OF OPERATIONS" in excerpt.upper()
    assert all(str(year) in excerpt for year in (2023, 2024, 2025))
    assert any("fiscal 2025" in text for key, text in result["citation_excerpts"].items()
               if key.startswith("fiscal-year-name-") and isinstance(text, str))


@pytest.mark.parametrize("case_id", ["SFM-2021", "AVT-2022"])
def test_opened_absence_reopens_frozen_inventory_and_issuer_policy(
    monkeypatch: pytest.MonkeyPatch, case_id: str,
) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parent.parent / "scripts"))
    monkeypatch.syspath_prepend(str(PHASE))
    runner = importlib.import_module("lookup_model_periods")
    scorer = importlib.import_module("score_annual_lookup_measurement")
    archive, history = evaluation_case(case_id, captures_path="fiscal-period-regression/captures.zip")
    with (
        ZipFile(EVALUATION / "custody.zip") as custody,
        ZipFile(BytesIO(custody.read("scorer/expected.zip"))) as frozen,
        ZipFile(BytesIO(archive)) as inputs,
    ):
        review = json.loads(frozen.read("review.json"))
        filing, = json.loads(inputs.read("manifest.json"))["sources"]
        original = inputs.read(filing["path"])
    question, = (item for item in review["expected"] if item["case_id"] == case_id)
    reference, = (item for item in review["reviews"] if item["accession"] == filing["accession"])

    def replay(case: str, stage: str, request: dict[str, Any]) -> str:
        assert case == case_id
        return str(runner.replay_case(history, stage, request))

    result = runner.run(
        archive, replay, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, recover_fiscal_year_names=True,
        validate_primary_statement=True, match_fiscal_calendar_evidence=True, ground_period_absence=True,
        semantic_statement_review=False,
    )[case_id]
    score = scorer.score_case(original, result["original_sha256"], result, question, reference, [])
    assert score["outcome"] == "grounded_abstention"
    assert score["reviewed_fiscal_naming_cited"]
    assert score["citations"] == score["reopened_citations"]


@pytest.mark.parametrize("missing", ["annual header chain", "issuer naming", "consistent fiscal calendar"])
def test_opened_absence_retains_dated_evidence_when_verification_is_incomplete(
    monkeypatch: pytest.MonkeyPatch, missing: str,
) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parent.parent / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    case_id = "SFM-2021" if missing == "consistent fiscal calendar" else "AVT-2022"
    archive, history = evaluation_case(case_id, captures_path="fiscal-period-regression/captures.zip")
    if missing == "consistent fiscal calendar":
        archive = alter_original_heading(archive, 1009319, "Sunday", "Monday")

    def replay(case: str, stage: str, request: dict[str, Any]) -> str:
        assert case == case_id
        if stage.startswith("money-") and missing == "annual header chain":
            raise ModelUnavailable("No reply retained for the reduced set of annual cells.")
        if stage == "period-naming-evidence-1" and missing == "annual header chain":
            # The unchanged policy remains available for the two established intervals.
            return '{"claims":["48:3109"]}'
        # Simulate an unsupported model nomination against the unchanged original.
        retained = str(runner.replay_case(history, stage, request))
        if missing == "annual header chain" and stage == "period-interval-chains":
            claims = json.loads(retained)["claims"]
            claims[-1]["sources"] = claims[0]["sources"]
            return json.dumps({"claims": claims})
        if missing == "issuer naming" and stage.startswith(("period-names-", "period-naming-evidence-")):
            return '{"claims":[]}'
        return retained

    result = runner.run(
        archive, replay, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        ground_period_absence=True, semantic_statement_review=False,
    )[case_id]
    answer = result["lookup"]["answer"]
    assert answer["reason"] == "unverified"
    assert "complete, unambiguous inventory" in answer["message"]
    assert result["statement_periods"] is None
    assert result["lookup"]["plan"] is None
    assert [item["end"] for item in answer["dated_observations"]] == [
        item["end"] for item in history["period_interpretation"]["dated_observations"]
    ]
    assert all(isinstance(result["citation_excerpts"][f"dated-revenue-{index}"], str) for index in range(1, 4))
    if missing == "issuer naming":
        assert all("fiscal_year" not in item for item in answer["dated_observations"])
    if missing == "consistent fiscal calendar":
        assert "disagrees with the printed fiscal calendar" in answer["message"]


@pytest.mark.parametrize(("control", "expected_gap"), [
    ("missing", "did not establish a fiscal-year name"),
    ("conflict", "Direct filing sources disagree"),
    ("invalid", "invalid naming references"),
    ("wrong_column", "another physical column"),
    ("missing_annual_header", "omits the shared header"),
])
def test_filing_lookup_withholds_unsupported_year_and_retains_dated_cell(
    monkeypatch: pytest.MonkeyPatch, control: str, expected_gap: str,
) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive = INPUTS.read_bytes()
    with ZipFile(INPUTS) as source:
        original = source.read("0001535527-25-000009/original.htm")
    assert sha256(original).hexdigest() == "d7ce3a512e913b5b59e9d6f822e9b700d1d0060407d05bbebc811f5dbf6a44ba"
    if control == "conflict":
        # Synthetic source variant. Keep the original statement cell and insert a conflicting direct name.
        changed = original.replace(
            b"</body>", b"<div>Fiscal 2024 ended on January 31, 2025, according to the 2023 reporting calendar.</div></body>",
            1,
        )
        assert changed != original
        output = BytesIO()
        with ZipFile(INPUTS) as saved, ZipFile(output, "w") as variant:
            manifest = json.loads(saved.read("manifest.json"))
            for source in manifest["sources"]:
                path = source["path"]
                if source["ticker"] == "CRWD":
                    source["file_sha256"]["original.htm"] = sha256(changed).hexdigest()
                    variant.writestr(path, changed)
                else:
                    variant.writestr(path, saved.read(path))
            variant.writestr("manifest.json", json.dumps(manifest))
        archive = output.getvalue()
    case = runner.run(
        archive, lambda ticker, stage, payload: saved_control_reply(
            ticker, stage, payload,
            control if ticker == ("DLTR" if control == "missing_annual_header" else "CRWD") else "",
        ),
    )["DLTR" if control == "missing_annual_header" else "CRWD"]
    answer = case["lookup"]["answer"]
    assert answer["status"] == "evidence_unavailable"
    assert "fact" not in answer
    assert expected_gap in answer["message"]
    assert case["lookup"]["fact"] is None
    observation = answer["dated_observations"][0]
    expected = REVIEW[case["ticker"]]
    assert observation["start"] == expected["start"]
    assert observation["end"] == expected["end"]
    assert observation["value"]["cell"] == expected["physical"][2]
    assert observation["raw_amount"] in case["citation_excerpts"]["dated-revenue-1"]


def test_unfamiliar_period_caption_reaches_the_model() -> None:
    with ZipFile(INPUTS) as archive:
        original = archive.read("0000935703-25-000015/original.htm")
    inventory = filing_inventory(original)
    table = next(item for item in inventory.document.visible_tables if item.number == 31)
    line, character = table.position
    lines = inventory.lines.copy()
    end = lines[line - 1].index(">", character) + 1
    lines[line - 1] = (lines[line - 1][:end] + "<caption>Full reporting year through February 1, 2025</caption>"
                       + lines[line - 1][end:])
    changed = filing_inventory("\n".join(lines).encode())
    source = {
        "source_hash": changed.original_sha256, "company": None, "accession": None, "source_url": None,
        "form": "10-K", "filing_date": None, "provenance": {"kind": "synthetic"},
    }
    result = extract_selection(
        changed, source, Selection("table-31", "table-31/row-6"),
        period_model=lambda *_: '{"claims":[]}',
    )
    assert "period-headers" in result["period_interpretation"]["calls"]
    assert result["observations"] == []


@pytest.mark.parametrize("control", [
    "original", "unfamiliar", "wrong_label", "subannual", "regional", "segment", "neighboring_title", "component",
])
def test_model_statement_lookup_links_original_rows(monkeypatch: pytest.MonkeyPatch, control: str) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive_bytes = INPUTS.read_bytes()
    if control in {"unfamiliar", "subannual"}:
        # Synthetic source variants. The original coordinates and visible amounts stay fixed.
        output = BytesIO()
        with ZipFile(INPUTS) as saved, ZipFile(output, "w") as variant:
            manifest = json.loads(saved.read("manifest.json"))
            for source in manifest["sources"]:
                path = source["path"]
                original = saved.read(path)
                if source["ticker"] == "CRWD":
                    if control == "unfamiliar":
                        label_start = original.rindex(
                            b">Total revenue</span></td>", 0, original.index(b'id="f-160"'),
                        )
                        changed = original[:label_start] + original[label_start:].replace(
                            b">Total revenue</span></td>", b">Group takings</span></td>", 1,
                        )
                        title = b"Consolidated Statements of Operations"
                        alternate = b"Group-wide Trading and Earnings".ljust(len(title))
                        changed = changed.replace(b">" + title + b"</span></div>",
                                                  b">" + alternate + b"</span></div>", 1)
                    else:
                        start = original.index(b'<xbrli:context id="c-1">')
                        end = original.index(b"</xbrli:context>", start)
                        context = original[start:end].replace(b"2024-02-01", b"2024-11-01")
                        changed = original[:start] + context + original[end:]
                    assert changed != original
                    original = changed
                    source["file_sha256"]["original.htm"] = sha256(original).hexdigest()
                variant.writestr(path, original)
            variant.writestr("manifest.json", json.dumps(manifest))
        archive_bytes = output.getvalue()

    def reply(ticker: str, stage: str, payload: dict[str, Any]) -> str:
        if stage.startswith("statement-review-"):
            evidence = json.loads(payload["messages"][1]["content"])
            supported = evidence["proposed_title"] != "Table of Contents" and evidence["proposed_label"] != "Net sales"
            return json.dumps({"claims": ["supported" if supported else "unsupported"]})
        if stage.startswith("statement-"):
            evidence = json.loads(payload["messages"][1]["content"])
            expected = REVIEW[ticker]
            if (ticker, control) in {("CRWD", "regional"), ("DLTR", "segment")}:
                table, row, title, label = (
                    (56, 9, "9. Revenue, Deferred Revenue and Remaining Performance Obligations", "Total revenue")
                    if ticker == "CRWD" else
                    (60, 7, "Disaggregated Revenue", "Total Dollar Tree segment net sales")
                )
                if evidence["table"] != f"table-{table}":
                    return '{"claims":[]}'
                return json.dumps({"claims": [{"kind": "consolidated_annual_revenue",
                                               "row": f"table-{table}/row-{row}", "title": title, "label": label}]})
            if evidence["table"] != f'table-{expected["physical"][0]}':
                return '{"claims":[]}'
            if control == "component" and ticker == "DLTR":
                return json.dumps({"claims": [{"kind": "consolidated_annual_revenue", "row": "table-31/row-4",
                                               "title": "CONSOLIDATED STATEMENTS OF OPERATIONS", "label": "Net sales"}]})
            title_text = ("Group-wide Trading and Earnings" if ticker == "CRWD" and control == "unfamiliar"
                          else "Consolidated Statements of Operations")
            if ticker == "CRWD" and control == "neighboring_title":
                title_text = "Table of Contents"
            label_text = {"unfamiliar": "Group takings", "wrong_label": "Professional services"}.get(
                control, "Total revenue",
            ) if ticker == "CRWD" else "Total revenue"
            title = next(text for text in evidence["context"].values() if text.casefold() == title_text.casefold())
            row_id = f'{evidence["table"]}/row-{expected["physical"][1]}'
            return json.dumps({"claims": [{"kind": "consolidated_annual_revenue",
                                           "row": row_id, "title": title, "label": label_text}]})
        return saved_control_reply(ticker, stage, payload, "")

    result = runner.run(archive_bytes, reply, model_statements=True)
    for ticker, expected in REVIEW.items():
        table, row, cell = expected["physical"]
        lookup = result[ticker]["lookup"]
        if (ticker == "CRWD" and control in {"wrong_label", "subannual", "regional", "neighboring_title"}) or (
            ticker == "DLTR" and control in {"segment", "component"}
        ):
            assert lookup["fact"] is None
            assert lookup["answer"]["status"] == "evidence_unavailable"
            assert "fact" not in lookup["answer"]
            assert ("label outside" if control == "wrong_label" else "did not establish one original"
                    ) in lookup["answer"]["message"]
            continue
        assert lookup["fact"]["locators"]["table"]["table"] == table
        assert lookup["fact"]["locators"]["metric_label"]["row"] == row
        locator = lookup["original_cell"]["citation"]["locator"]
        assert (locator["table"], locator["row"], locator["cell"]) == (table, row, cell)
        if ticker == "CRWD" and control == "unfamiliar":
            assert "Group-wide Trading and Earnings" in lookup["original_cell"]["excerpt"]
            assert "Group takings" in lookup["original_cell"]["excerpt"]
        else:
            assert "Total revenue" in lookup["original_cell"]["excerpt"]


def test_unfamiliar_original_title_and_row_are_linked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    # Original statement coordinates reviewed in the preserved ServiceNow and Buckle 10-Ks.
    reviewed = {
        "NOW": (39, 7, 2, "8:859982", "10,984", "Total revenues", "CONSOLIDATED STATEMENTS OF COMPREHENSIVE INCOME",
                "80b9c19ea6ba54dd51e65659c49def3bd3e67fa8f362d0dced9bf50ef26435b1"),
        "BKE": (14, 6, 3, "8:506309", "1,217,689", "SALES, Net of returns and allowances",
                "CONSOLIDATED STATEMENTS OF INCOME",
                "d7821d197801d0f5693583f4e828d206981fdd2132cfd9ca99f3da714294d0a0"),
    }
    output = BytesIO()
    with ZipFile(PHASE / "fresh-verification/runner/inputs.zip") as saved, ZipFile(output, "w") as variant:
        sources = [source for source in json.loads(saved.read("manifest.json"))["sources"]
                   if source["ticker"] in reviewed or source["ticker"] == "META"]
        for source in sources:
            original = saved.read(source["path"])
            expected_hash = (reviewed[source["ticker"]][-1] if source["ticker"] in reviewed
                             else "3edc983f0f7acc4ef293e57973622e8dbe335c1ff919c4285c8c7e339d21a3db")
            assert sha256(original).hexdigest() == expected_hash
            variant.writestr(source["path"], original)
        variant.writestr("manifest.json", json.dumps({"sources": sources, "questions": [
            {"case_id": source["ticker"], "accession": source["accession"], "fiscal_year": 2024,
             "question": "What was reported consolidated revenue in FY2024?"} for source in sources
        ]}))

    def reply(ticker: str, stage: str, payload: dict[str, Any]) -> str:
        if ticker == "META":
            # Both notes contain structurally eligible annual company-wide totals.
            if stage in {"statement-32", "statement-33"}:
                table = int(stage.rsplit("-", 1)[1])
                title = ("Note 2. Revenue" if table == 32 else
                         "Revenue disaggregated by geography, based on the addresses of our customers, "
                         "consists of the following (in millions):")
                return json.dumps({"claims": [{"kind": "consolidated_annual_revenue", "row": f"table-{table}/row-8",
                                               "title": title, "label": "Total revenue"}]})
            if stage in {"statement-review-32", "statement-review-33"}:
                return '{"claims":["unsupported"]}'
            return '{"claims":[]}'
        table, row, _, target, _, label, title, _ = reviewed[ticker]
        if stage == f"statement-{table}":
            return json.dumps({"claims": [{"kind": "consolidated_annual_revenue",
                                           "row": f"table-{table}/row-{row}", "title": title, "label": label}]})
        if stage == f"statement-review-{table}":
            return '{"claims":["supported"]}'
        if ticker == "BKE" and stage == "period-headers":
            return json.dumps({"claims": [{"kind": "annual_period", "target": target,
                                           "sources": ["8:503971", "8:504450"]}]})
        if ticker == "BKE" and stage.startswith("period-names-"):
            evidence = json.loads(payload["messages"][1]["content"])
            return json.dumps({"claims": ["8:669492:4"] if "8:669492:4" in evidence else []})
        return '{"claims":[]}'

    result = runner.run(output.getvalue(), reply, model_statements=True)
    assert set(result["META"]["search"]["calls"]) >= {"statement-review-32", "statement-review-33"}
    assert result["META"]["lookup"]["answer"]["status"] == "evidence_unavailable"
    assert result["META"]["lookup"]["fact"] is None
    for ticker, (table, row, cell, _, raw, label, _, _) in reviewed.items():
        case = result[ticker]
        assert case["search"]["selected"]["label"]["row"] == row
        observation = case["period_interpretation"]["dated_observations"][0]
        assert observation["raw_amount"] == raw
        assert tuple(observation["value"][key] for key in ("table", "row", "cell")) == (table, row, cell)
        if ticker == "BKE":
            assert label in case["lookup"]["original_cell"]["excerpt"]
        else:
            assert raw in case["citation_excerpts"]["dated-revenue-1"]


@pytest.mark.parametrize("control", [
    "baseline", "original", "external", "before_title", "described_span", "inline", "interrupted_context", "external_annual",
    "calendar_convention", "calendar_convention_recovery",
    "unresolved", "conflicting", "footer_conflict",
    "adjacent", "adjacent_description", "wrong_column", "wrong_scale", "wrong_currency",
    "invalid_reference", "wrong_quote", "year_as_unit", "notes_missing", "notes_supported", "notes_conflict",
    "notes_wrong_period", "notes_wrong_scope", "notes_wrong_amount", "notes_invalid_source", "notes_scan_failure",
    "notes_stale_header", "notes_total_only", "notes_review_batches", "notes_statement_reference", "notes_graph_omitted",
    "targeted_notes_clean", "targeted_notes_missing", "targeted_notes_conflict", "targeted_notes_wrong_period",
    "targeted_notes_wrong_scope", "targeted_notes_statement_reference", "targeted_notes_referenced_conflict",
    "targeted_notes_mixed_policy", "targeted_notes_after_total", "targeted_notes_partial_with_total",
])
def test_verified_model_statement_lookup_returns_citations(monkeypatch: pytest.MonkeyPatch, control: str) -> None:
    if control == "notes_graph_omitted":
        pytest.importorskip("langgraph")
    targeted = control.startswith("targeted_")
    if targeted:
        control = control.removeprefix("targeted_")
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    output = BytesIO()
    with ZipFile(PHASE / "fresh-lookup/runner/inputs.zip") as saved, ZipFile(output, "w") as variant:
        source = next(source for source in json.loads(saved.read("manifest.json"))["sources"]
                      if source["ticker"] == "ADSK")
        original = saved.read(source["path"])
        assert sha256(original).hexdigest() == "8f8296f88b288b775baf5f8b312d44201ad339f401493eba726e9d5430e98de1"
        # Synthetic naming passage. Retain the original statement and disclosures used for verification.
        naming = "Fiscal 2025 closed on January 31, 2025 and Fiscal 2024 closed on January 31, 2024."
        if control.startswith("calendar_convention"):
            naming = "We name each financial year after the calendar year in which that reporting period ends."
        old_caption = b"(In millions, except per share data)"
        caption = "Monetary figures represent 10^6 USD"
        if control == "conflicting":
            caption += ". A thousand dollars corresponds to each printed monetary unit."
        changed = original.replace(b"</body>", b"<div>" + naming.encode() + b"</div></body>", 1)
        assert changed != original
        note_heading = "How we compile the group's figures"
        policy = "We count the parent and its controlled entities as one reporting group."
        recognition = "We record consideration as we deliver the promised services to customers."
        lead_in = "The following company-wide figures show how customer receipts add up."
        qualification = "We cannot reconcile the revised 2025 receipts to the published figure."
        if control == "notes_graph_omitted":
            qualification = "We also report a different management measure."
        referenced_conflict = "The reported figures exclude stores otherwise included by the consolidated statement."
        statement_reference = "Total net revenue (presentation qualified by Note 23)"
        nested_policy = "The acquisition proceeds are included from the date we obtained control."
        irrelevant_prefix = "Synthetic office lease detail"
        if targeted:
            note_heading = "Basis of Presentation"
            policy = "The consolidated financial statements include the accounts of the parent and its subsidiaries."
            recognition = "Revenue is recognized as we deliver promised services to customers."
            qualification = "The restated 2025 receipts cannot be reconciled to the published figure."
            if control == "notes_mixed_policy":
                recognition += " Restated revenue excludes sales that the original statement included."
        refers_to_note = control in {"notes_statement_reference", "notes_referenced_conflict"}
        if control.startswith("notes_"):
            # Labeled synthetic note and XBRL controls appended to the preserved filing derivative.
            document = filing_inventory(original).document
            statement = next(table for table in document.visible_tables if table.number == 33)
            if refers_to_note:
                row_label = table_grid(statement)[9].cells[0].cell
                line, column = row_label.position
                lines = changed.decode().split("\n")
                chunk = lines[line - 1]
                text_start = chunk.index("Total net revenue", column)
                lines[line - 1] = chunk[:text_start] + statement_reference + chunk[text_start + len("Total net revenue"):]
                changed = "\n".join(lines).encode()
            inline = table_grid(statement)[9].cells[1].cell.inline_facts[0].attrs
            context = inline["contextref"]
            component_context = None
            if targeted or control == "notes_wrong_scope":
                original_fields = {key: value.text for key, value in document.contexts[str(context)][0].fields.items()}
                component_context = next(
                    key for key, contexts in document.contexts.items()
                    if len(contexts[0].dimensions) == 1 and contexts[0].dimensions[0][1] is not None and {
                        field: value.text for field, value in contexts[0].fields.items()
                    } == original_fields
                )
            if control == "notes_wrong_scope":
                context = component_context
            header = "2021" if control == "notes_wrong_period" else "2025"
            total = "6,132" if control == "notes_wrong_amount" else "6,131"
            intervening = ("<tr><td>Years ended January 31</td><td>2024</td></tr>"
                           if control == "notes_stale_header" else "")
            original_policy = "" if targeted and control == "notes_missing" else f"<div>{policy}</div>"
            component_amount = "1,000" if control == "notes_partial_with_total" else "6,131"
            if targeted:
                component_amount = (
                    f'<ix:nonfraction name="{inline["name"]}" contextRef="{component_context}" '
                    f'unitRef="{inline["unitref"]}" scale="6" decimals="-6" format="{inline["format"]}">'
                    f'{component_amount}</ix:nonfraction>'
                )
            component = f"<tr><td>Subscription and other receipts</td><td>{component_amount}</td></tr>"
            if control == "notes_partial_with_total":
                component += "<tr><td>Number of stores</td><td>5,131</td></tr>"
            total_row = (
                f'<tr><td>Sum across the group</td><td><ix:nonfraction name="{inline["name"]}" '
                f'contextRef="{context}" unitRef="{inline["unitref"]}" scale="6" decimals="-6" '
                f'format="{inline["format"]}">{total}</ix:nonfraction></td></tr>'
            )
            breakdown = total_row + component if control == "notes_after_total" else component + total_row
            note = (
                f"<div>{note_heading}<p>Reporting policies</p></div>{original_policy}<div>{recognition}</div>"
                f"<div>{lead_in}</div><table><tr><td>Fiscal year</td><td>{header}</td></tr>"
                f"{intervening}{breakdown}</table>"
                + (f"<div>{qualification}</div>" if control == "notes_conflict" else "")
                + (f"<div>{qualification}</div><div>{nested_policy}</div>"
                   if control == "notes_graph_omitted" else "")
                + ("<div>Note 23. Presentation</div><div>Supplemental information.</div>"
                   f"<div>{referenced_conflict}</div><div>Note 24. Other</div>"
                   if control == "notes_referenced_conflict" else "")
                + ("<table><tr><td><table><tr><td>Original navigation</td></tr></table>"
                   f"{nested_policy}</td></tr></table>" if control == "notes_supported" else "")
            )
            if control == "notes_review_batches":
                unrelated = "".join(
                    f"<div>{irrelevant_prefix} {index}. " + "The offices have assigned parking. " * 92 + "</div>"
                    for index in range(5)
                )
                note = unrelated + note
            changed = changed.replace(b"</body>", note.encode() + b"</body>", 1)
        adjacent_reference = None
        if control in {"inline", "adjacent"}:
            # Place the same-scale declaration in the selected or preceding table.
            inventory = filing_inventory(changed)
            table_number = 33 if control == "inline" else 32
            table = next(table for table in inventory.document.visible_tables if table.number == table_number)
            lines = changed.decode().split("\n")
            line, column = table.position
            # Parser columns are character offsets into the decoded original.
            table_line = lines[line - 1]
            end = table_line.index(">", column) + 1
            lines[line - 1] = table_line[:end] + f"<caption>{caption}</caption>" + table_line[end:]
            adjacent_reference = f"{line}:{end + 1}"
            changed = "\n".join(lines).encode().replace(old_caption, b"", 1)
        elif control == "external_annual":
            statement = next(table for table in filing_inventory(changed).document.visible_tables if table.number == 33)
            lines = changed.decode().split("\n")
            line, column = statement.position
            annual_label = "Fiscal year ended January 31,"
            original_line = lines[line - 1]
            assert annual_label in original_line[column:]
            lines[line - 1] = (original_line[:column] + f"<div>{annual_label}</div>"
                               + original_line[column:].replace(annual_label, "", 1))
            changed = "\n".join(lines).encode()
        elif control == "interrupted_context":
            # Synthetic wrapper text cut short by the original table start.
            statement = next(table for table in filing_inventory(changed).document.visible_tables if table.number == 33)
            lines = changed.decode().split("\n")
            line, column = statement.position
            end = lines[line - 1].index("</table>", column) + len("</table>")
            lines[line - 1] = (lines[line - 1][:column] + "<div>Consolidated Statements of Income"
                               + lines[line - 1][column:end] + "</div>" + lines[line - 1][end:])
            changed = "\n".join(lines).encode()
        elif control == "before_title":
            inventory = filing_inventory(changed)
            table = next(table for table in inventory.document.visible_tables if table.number == 33)
            title = next(block for block in table.nearby if block.text == "CONSOLIDATED STATEMENTS OF OPERATIONS")
            lines = changed.decode().split("\n")
            line, column = title.position
            lines[line - 1] = lines[line - 1][:column] + f"<div>{caption}</div>" + lines[line - 1][column:]
            changed = "\n".join(lines).encode().replace(old_caption, b"", 1)
        elif control in {"adjacent_description", "described_span", "footer_conflict"}:
            inventory = filing_inventory(changed)
            table_number = 32 if control == "adjacent_description" else 33
            associated = next(table for table in inventory.document.visible_tables if table.number == table_number)
            lines = changed.decode().split("\n")
            line, column = associated.position
            chunk = lines[line - 1]
            if control == "footer_conflict":
                insertion = chunk.index("</table>", column)
                footer = '<tfoot><tr><td colspan="18">Figures for the entire table are in thousands of USD</td></tr></tfoot>'
                lines[line - 1] = chunk[:insertion] + footer + chunk[insertion:]
            else:
                start_tag_end = column + len("<table")
                span = (f'<span id="owned-units">{caption}</span>' if control == "described_span" else "")
                lines[line - 1] = (chunk[:column] + span + chunk[column:start_tag_end]
                                   + ' aria-describedby="owned-units"' + chunk[start_tag_end:])
            changed = "\n".join(lines).encode()
            if control == "adjacent_description":
                caption_block = changed.rfind(b"<div", 0, changed.index(old_caption))
                assert caption_block >= 0
                insert_at = caption_block + len(b"<div")
                changed = (changed[:insert_at] + b' id="owned-units"' + changed[insert_at:]
                           ).replace(old_caption, caption.encode(), 1)
            elif control == "described_span":
                changed = changed.replace(old_caption, b"", 1)
        elif control in {"external", "unresolved", "conflicting"}:
            changed = changed.replace(old_caption, caption.encode(), 1)
        source["file_sha256"]["original.htm"] = sha256(changed).hexdigest()
        variant.writestr(source["path"], changed)
        variant.writestr("manifest.json", json.dumps({"sources": [source], "questions": [
            {"case_id": "ADSK", "accession": source["accession"], "fiscal_year": 2025,
             "question": "What was reported consolidated revenue in FY2025?"}
        ]}))

    table = next(table for table in filing_inventory(changed).document.visible_tables if table.number == 33)
    rows = table_grid(table)
    note_table = next((table.number for table in filing_inventory(changed).document.visible_tables
                       if any(cell.text == "Sum across the group" for row in table.rows for cell in row)), None)
    target = position_reference(rows[9].cells[1].cell.locator())
    headers = [
        position_reference(cell.cell.locator()) for index, value in [(1, "Fiscal year ended January 31,"), (2, "2025")]
        for cell in rows[index].cells if cell.cell.text == value
    ]

    def reply(ticker: str, stage: str, payload: dict[str, Any]) -> str:
        if stage.startswith("notes-review-graph-"):
            evidence = json.loads(payload["messages"][1]["content"])
            nomination, = evidence["nomination"]
            if not evidence["opened"]:
                adjacent, = (key for key, kind in evidence["available"].items() if kind == "adjacent_paragraph")
                return json.dumps({"claims": [{"action": "open", "kind": "adjacent_paragraph", "locator": adjacent}]})
            adjacent, = evidence["opened"]
            assert evidence["opened"][adjacent]["text"] == nested_policy
            return json.dumps({"claims": [{"action": "decide", "status": "inapplicable",
                                          "reason": "The management measure is outside the reported observation.",
                                          "sources": [nomination, adjacent]}]})
        if stage.startswith("notes-discover-"):
            if control == "notes_scan_failure" and stage == "notes-discover-1":
                return '{"claims":["unknown-source"]}'
            entries = json.loads(payload["messages"][1]["content"])
            return json.dumps({"claims": [key for key, item in entries.items()
                                          if item["text"] in (note_heading, policy, recognition,
                                                              lead_in, qualification, nested_policy, statement_reference)
                                          or item["text"].startswith(irrelevant_prefix)
                                          or item.get("table", -1) == note_table]})
        if stage.startswith("notes-review-"):
            evidence = json.loads(payload["messages"][1]["content"])
            period = evidence["observation"]["reporting_period"]
            assert period["fiscal_year"] == 2025
            if not targeted or any(candidate["topic"] != "revenue_breakdown"
                                   for candidate in evidence["candidates"].values()):
                assert period["end"] == "2025-01-31"
            assert evidence["observation"]["scope"] == "consolidated"
            if targeted:
                claims = []
                for key, candidate in evidence["candidates"].items():
                    passages = {source["text"] for source in candidate["sources"].values()}
                    status = "inapplicable"
                    reason = "The source is outside the synthetic verification control."
                    if (recognition in passages or (policy in passages and control != "notes_missing")
                            or ("Sum across the group" in passages and candidate.get("total"))):
                        status, reason = "supported", "The original evidence governs the observation."
                    if qualification in passages:
                        status, reason = "conflicting", "The restated receipts cannot be reconciled."
                    if referenced_conflict in passages:
                        status, reason = "conflicting", "Note 23 shows a conflicting reporting scope."
                    if (control == "notes_mixed_policy" and recognition in passages
                            and candidate["topic"] == "revenue_qualification"):
                        status, reason = "conflicting", "The standing policy also discloses a conflicting restatement."
                    claims.append({"candidate": key, "status": status, "reason": reason})
                return json.dumps({"claims": claims})
            entries = evidence["sources"]

            def claim(topic: str, status: str, sources: list[str], *, total: str | None = None,
                      header: str | None = None, reason: str = "The original evidence governs the observation.") -> dict[str, Any]:
                return {"topic": topic, "status": status, "reason": reason, "sources": sources,
                        "total": total, "period_header": header}

            refs = {item["text"]: key for key, item in entries.items() if "table" not in item}
            table_refs = [key for key, item in entries.items() if item.get("table") == note_table]
            unrelated_refs = [key for passage, key in refs.items() if passage.startswith(irrelevant_prefix)]
            unrelated_claims = ([claim("revenue_qualification", "inapplicable", unrelated_refs,
                                       reason="Office leases do not qualify the reported revenue.")] if unrelated_refs else [])
            statement_ref = next((key for key, item in entries.items() if item["text"] == statement_reference), None)
            if not table_refs:
                if statement_ref:
                    return json.dumps({"claims": [claim("revenue_qualification", "unresolved", [statement_ref],
                                                       reason="Note 23 lacks original support.")]})
                assert control == "notes_review_batches" and unrelated_refs
                return json.dumps({"claims": unrelated_claims})
            total_row = next(entries[key]["row"] for key in table_refs if entries[key]["text"] == "Sum across the group")
            total_ref = next(key for key in table_refs if entries[key]["row"] == total_row and entries[key]["columns"] == [2, 2])
            header_ref = next(key for key in table_refs if entries[key]["row"] == 1 and entries[key]["columns"] == [2, 2])
            breakdown_refs = [header_ref, total_ref] if control == "notes_total_only" else [refs[lead_in], *table_refs]
            claims = [
                claim("revenue_recognition", "supported", [refs[recognition]]),
                claim("revenue_breakdown", "supported", breakdown_refs,
                      total=total_ref, header=header_ref),
            ]
            if control != "notes_missing":
                claims.append(claim("consolidation", "supported", [
                    refs[note_heading], "unknown-source" if control == "notes_invalid_source" else refs[policy],
                ]))
            if control == "notes_conflict":
                claims.append(claim("revenue_qualification", "conflicting", [refs[qualification]],
                                    reason="The revised receipts cannot be reconciled."))
            if control == "notes_graph_omitted":
                claims.append(claim("revenue_qualification", "unresolved", [refs[qualification]]))
            if statement_ref:
                claims.append(claim("revenue_qualification", "unresolved", [statement_ref],
                                    reason="Note 23 lacks original support."))
            if control == "notes_supported":
                nested_ref = next(key for key, item in entries.items() if item["text"] == nested_policy)
                claims.append(claim("revenue_qualification", "supported", [nested_ref]))
            return json.dumps({"claims": [*claims, *unrelated_claims]})
        if stage == "statement-33":
            if control == "interrupted_context":
                evidence = json.loads(payload["messages"][1]["content"])
                assert "Consolidated Statements of Income" in evidence["context"].values()
            return json.dumps({"claims": [{"kind": "consolidated_annual_revenue", "row": "table-33/row-10",
                                           "title": "CONSOLIDATED STATEMENTS OF OPERATIONS",
                                           "label": statement_reference if refers_to_note
                                           else "Total net revenue"}]})
        if stage == "statement-review-33":
            return '{"claims":["supported"]}'
        if stage == "period-headers":
            if control == "external_annual":
                return '{"claims":[]}'
            header_claims: list[dict[str, Any]] = [{"kind": "annual_period", "target": target, "sources": headers}]
            if control == "calendar_convention_recovery":
                header_claims.append({"kind": "fiscal_year_name", "target": target, "sources": headers[-1:],
                                      "fiscal_year": 2025})
            return json.dumps({"claims": header_claims})
        if stage == "period-external-headers" and control == "external_annual":
            sources = json.loads(payload["messages"][1]["content"])["sources"]
            heading, = (key for key, entry in sources.items() if entry.get("outside_table")
                        and entry["text"] == "Fiscal year ended January 31,")
            return json.dumps({"claims": [{"kind": "annual_period", "target": target,
                                           "sources": [heading, *headers]}]})
        if stage.startswith("period-names-"):
            evidence = json.loads(payload["messages"][1]["content"])
            return json.dumps({"claims": [key for key, item in evidence.items() if item["text"] == naming]})
        if stage.startswith("period-calendar-") and control.startswith("calendar_convention"):
            evidence = json.loads(payload["messages"][1]["content"])
            return json.dumps({"claims": [{"convention": "end_calendar_year", "sources": [ref]}
                               for ref, text in evidence["sources"].items() if text == naming]})
        if stage.startswith("period-naming-evidence-") and control == "calendar_convention_recovery":
            evidence = json.loads(payload["messages"][1]["content"])
            return json.dumps({"claims": [ref for ref, item in evidence.items() if item["text"] == naming]})
        if stage == "money-captions":
            evidence = json.loads(payload["messages"][1]["content"])
            sources = evidence["sources"]
            matches = [key for key, item in sources.items() if item["text"] in (caption, old_caption.decode())]
            if control == "adjacent":
                assert not matches and adjacent_reference not in sources
                scale_ref = adjacent_reference
            else:
                scale_ref, = matches
            if control == "adjacent_description":
                assert scale_ref not in evidence["targets"][target]["scale_sources"]
            if control == "footer_conflict":
                assert any(item["placement"] == "table_footer" and "thousands" in item["text"]
                           for item in sources.values())
            if control == "unresolved":
                return '{"claims":[]}'
            if control == "invalid_reference":
                scale_ref = "1:1"
            markers = [key for key, item in sources.items() if item["text"] == "$"]
            currency_ref = markers[1] if control == "wrong_column" else markers[0]
            if control in {"external", "before_title", "described_span", "inline", "conflicting", "adjacent",
                           "adjacent_description"}:
                currency_ref = scale_ref
            if control == "year_as_unit":
                scale_ref = currency_ref = headers[-1]
            scale_text = sources.get(scale_ref, {}).get("text", caption)
            currency_text = sources.get(currency_ref, {}).get("text", caption)
            return json.dumps({"claims": [{
                "target": target, "scale_source": scale_text if control == "external" else scale_ref,
                "currency_source": currency_text if control == "external" else currency_ref,
                "scale": 1000 if control == "wrong_scale" else 1_000_000,
                "currency": "CAD" if control == "wrong_currency" else "USD",
                "scale_text": "Unprinted caption" if control == "wrong_quote" else scale_text,
                "currency_text": currency_text,
            }]})
        if stage == "money-review":
            return json.dumps({"claims": [] if control in {"conflicting", "footer_conflict"} else [target]})
        return '{"claims":[]}'

    if control.startswith("notes_"):
        case = runner.run(output.getvalue(), reply, model_statements=True, model_money=True, model_notes=True,
                          bounded_disclosure_review=control == "notes_graph_omitted",
                          note_discovery_cache=NoteDiscoveryCache() if targeted else None)["ADSK"]
        answer = case["lookup"]["answer"]
        expected_gaps = {
            "notes_missing": "consolidation",
            "notes_conflict": "The revised receipts cannot be reconciled.",
            "notes_wrong_period": "displayed annual period",
            "notes_wrong_scope": "Inline XBRL issuer, reporting interval, or scope",
            "notes_wrong_amount": "amount or currency disagrees",
            "notes_invalid_source": "invalid applicable disclosure claim",
            "notes_scan_failure": "Original disclosure discovery failed in batch 1.",
            "notes_stale_header": "An intervening annual header",
            "notes_total_only": "without any original breakdown amounts",
            "notes_statement_reference": "Note 23 lacks original support.",
            "notes_graph_omitted": "without an applicability decision",
        }
        if targeted:
            expected_gaps.update(
                notes_conflict="The restated receipts cannot be reconciled.",
                notes_wrong_period="revenue breakdown",
                notes_wrong_scope="revenue breakdown",
                notes_statement_reference="The statement refers to Note 23",
                notes_referenced_conflict="Note 23 shows a conflicting reporting scope.",
                notes_mixed_policy="The standing policy also discloses a conflicting restatement.",
                notes_after_total="revenue breakdown",
                notes_partial_with_total="do not establish a reconciliation to the consolidated total",
            )
        if control in expected_gaps:
            assert answer["status"] == "evidence_unavailable"
            assert "fact" not in answer
            assert expected_gaps[control] in answer["message"]
            if targeted:
                assert "6,131" in case["citation_excerpts"]["revenue"]
                partial_disclosures = [value for key, value in case["citation_excerpts"].items()
                                       if key.startswith("disclosure-")]
                assert any(recognition in value for value in partial_disclosures)
        else:
            assert answer["status"] == "answered"
            assert answer["fact"]["normalized_amount"] == "6131000000"
            excerpts = "\n".join(value for key, value in case["citation_excerpts"].items() if key.startswith("disclosure-"))
            for passage in (note_heading, policy, recognition, lead_in, "Sum across the group", "6,131"):
                assert passage in excerpts
            if control == "notes_supported":
                assert nested_policy in excerpts
            elif not targeted:
                assert irrelevant_prefix not in excerpts
                stages = case["notes_interpretation"]["calls"]
                assert {"notes-review-2025-1", "notes-review-2025-2"} <= stages.keys()
            baseline = runner.run(output.getvalue(), reply, model_statements=True, model_money=True)["ADSK"]
            assert baseline["lookup"]["answer"]["status"] == "answered"
            assert baseline["lookup"]["answer"]["fact"]["normalized_amount"] == "6131000000"
            assert baseline["lookup"]["original_cell"] == case["lookup"]["original_cell"]

            def replay(ticker: str, stage: str, request: dict[str, Any]) -> str:
                return str(runner.replay_case(case, stage, request))

            assert runner.run(output.getvalue(), replay, model_statements=True, model_money=True,
                              model_notes=True, note_discovery_cache=NoteDiscoveryCache() if targeted else None)["ADSK"] == case
        return
    case = runner.run(output.getvalue(), reply, model_statements=True, model_money=control != "baseline",
                      recover_fiscal_year_names=control == "calendar_convention_recovery")["ADSK"]
    answer = case["lookup"]["answer"]
    if control not in {"baseline", "original", "external", "before_title", "described_span", "inline",
                       "interrupted_context", "external_annual", "calendar_convention", "calendar_convention_recovery"}:
        assert answer["status"] == "evidence_unavailable"
        assert case["lookup"]["fact"] is None
        assert "6,131" in case["citation_excerpts"]["dated-revenue-1"]
        gap = case["period_interpretation"]["dated_observations"][0]["gap"]
        expected = {"wrong_scale": "Inline XBRL scale", "wrong_currency": "inline XBRL unit"}
        assert expected.get(control, "monetary caption") in gap
        if control in {"adjacent", "adjacent_description", "wrong_column", "invalid_reference", "wrong_quote", "year_as_unit"}:
            assert "money-review" not in case["period_interpretation"]["calls"]
        return
    assert answer["status"] == "answered", answer.get("message")
    assert answer["fact"]["normalized_amount"] == "6131000000"
    assert answer["fact"]["currency"] == "USD"
    citation = next(item for item in answer["citations"] if item["id"] == "revenue")
    assert tuple(citation["locator"][key] for key in ("table", "row", "cell")) == (33, 10, 2)
    assert "Total net revenue" in case["citation_excerpts"]["revenue"]
    assert (caption if control in {"external", "before_title", "described_span", "inline"} else old_caption.decode()
            ) in case["citation_excerpts"]["revenue"]
