"""Verify reported HEICO revenue and acquisition scope through annual lookup."""

import gzip
import importlib
from io import BytesIO
import json
from typing import Any
from zipfile import ZipFile

import pytest

from frag.filing_claims import project_annual_lookup_replay
from frag.annual_note_claims import NoteDiscoveryCache
from frag.citations import citation_text
from test_avnet_revenue_breakdown import original_from_archive
from test_heico_monetary_review import EXPECTED
from test_issuer_naming_review import append_synthetic_naming_passage
from test_model_periods import EVALUATION, PHASE, evaluation_case


CAPTURES = "remaining-evidence/captures.zip"
RECORDS = EVALUATION / "heico-reported-revenue-followup/cases.json.gz"
REBATES = "8:1297754"
VARIABLE_CONSIDERATION = "8:1316295"
WENCOR = "8:1363211"
PRO_FORMA = "8:1365828"
EXXELIA = "8:1395013"
GEOGRAPHY = {
    2023: (2357597, 2359497, 2361498, "1,963,451", "1,004,654"),
    2024: (2357030, 2358930, 2360874, "2,420,892", "1,436,777"),
    2025: (2356463, 2358363, 2360251, "2,776,103", "1,708,941"),
}
CONFLICT = (
    "The operating results of Example Components were included in the Company's results of operations from "
    "the effective acquisition date. The Company's consolidated net sales for the fiscal year ended October "
    "31, 2023 includes approximately $175.0 million from the acquisition of Example Components. "
    "But the Company's actual net sales for fiscal 2023 were $2,900 million."
)
COMPETING_TOTAL = CONFLICT.replace(
    "But the Company's actual net sales for fiscal 2023 were $2,900 million.",
    "For that fiscal year, the correct reported consolidated total was $2,900 million.",
)
PLURAL_CONFLICT = CONFLICT.replace("actual net sales", "reported revenues")
PRO_FORMA_CONFLICT = (
    "Had the acquisition of Example Components occurred as of November 1, 2021, net sales on a pro forma "
    "basis for fiscal 2023 would have been $3,476.3 million. "
    "The Company's reported revenues for fiscal 2023 were $2,900 million."
)


def replay_reported_heico(
    monkeypatch: pytest.MonkeyPatch, year: int, *, conflict: str | None = None,
) -> tuple[bytes, dict[str, Any], dict[str, Any]]:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    case_id = f"HEI-{year}"
    archive, prior = evaluation_case(case_id, captures_path=CAPTURES)
    if conflict:
        archive = append_synthetic_naming_passage(archive, conflict)

    def reply(_: str, stage: str, request: dict[str, Any]) -> str:
        if not conflict or not stage.startswith("notes-"):
            return str(runner.replay_case(prior, stage, request))
        candidates = json.loads(request["messages"][1]["content"])["candidates"]
        retained = {}
        for call in prior["notes_interpretation"]["calls"].values():
            sources = json.loads(call["request"]["messages"][1]["content"])["candidates"]
            for claim in json.loads(call["reply"])["claims"]:
                entry = sources[claim["candidate"]]
                retained[entry["topic"], tuple(entry["sources"])] = claim
        claims = []
        for key, candidate in candidates.items():
            if any(conflict in source["text"] for source in candidate["sources"].values()):
                claims.append({"candidate": key, "status": "conflicting",
                               "reason": "The original passage directly contradicts reported net sales."})
            else:
                saved = retained[candidate["topic"], tuple(candidate["sources"])]
                claims.append(saved | {"candidate": key})
        return json.dumps({"claims": claims})

    result = runner.run(
        archive, reply, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        note_discovery_cache=NoteDiscoveryCache(), planner_alias="frag-qwen25-15b-q4km",
        validate_primary_statement=True, match_fiscal_calendar_evidence=True, ground_period_absence=True,
        semantic_statement_review=False,
        scoped_interval_headers=True, match_tagged_fiscal_year_names=True,
    )[case_id]
    return original_from_archive(archive), result, prior


def frozen_score(
    monkeypatch: pytest.MonkeyPatch, original: bytes, result: dict[str, Any], year: int,
) -> dict[str, Any]:
    monkeypatch.syspath_prepend(str(PHASE))
    scorer = importlib.import_module("score_annual_lookup_measurement")
    with ZipFile(EVALUATION / "custody.zip") as custody, \
            ZipFile(BytesIO(custody.read("scorer/expected.zip"))) as expected:
        review = json.loads(expected.read("review.json"))
    question, = (item for item in review["expected"] if item["case_id"] == f"HEI-{year}")
    reference, = (item for item in review["reviews"] if item["accession"] == question["accession"])
    score: dict[str, Any] = scorer.score_case(original, result["original_sha256"], result, question, reference, [])
    return score


@pytest.mark.parametrize("year", EXPECTED)
def test_heico_lookup_distinguishes_reported_revenue_from_acquisition_disclosures(
    monkeypatch: pytest.MonkeyPatch, year: int,
) -> None:
    original, result, prior = replay_reported_heico(monkeypatch, year)
    lookup = result["lookup"]
    fact = lookup["fact"]
    expected_prior = prior["lookup"]["fact"]
    for key in ("currency", "scale", "raw_amount", "normalized_amount", "reporting_period", "locators"):
        assert fact[key] == expected_prior[key]
    assert lookup["original_cell"] == prior["lookup"]["original_cell"]
    assert fact["normalized_amount"] == EXPECTED[year][-1]
    assert lookup["answer"]["status"] == "answered"
    assert result["period_interpretation"] == prior["period_interpretation"]

    observed = result["notes_interpretation"]["outcomes"][fact["fact_id"]]["decisions"]
    decisions = {item["sources"][0]: item for item in observed if len(item["sources"]) == 1}
    assert decisions[REBATES]["status"] == decisions[VARIABLE_CONSIDERATION]["status"] == "supported"
    assert decisions[PRO_FORMA]["status"] == "inapplicable"
    acquisition = "supported" if year == 2023 else "inapplicable"
    assert decisions[WENCOR]["status"] == decisions[EXXELIA]["status"] == acquisition
    for ref, wording in (
        (REBATES, "a reduction within net sales as the revenue is recognized"),
        (VARIABLE_CONSIDERATION, "includes variable consideration in the transaction price"),
        (WENCOR, "includes approximately $185.7 million"),
        (EXXELIA, "includes approximately $179.0 million"),
        (PRO_FORMA, "on a pro forma basis for fiscal 2023 would have been $3,476.3 million"),
    ):
        locator, = decisions[ref]["locators"]
        excerpt = citation_text(original, result["original_sha256"], {
            "title": "Original disclosure", "locator": locator, "original_element": "start" not in locator,
        })
        assert wording in excerpt

    us, international, total, us_amount, international_amount = GEOGRAPHY[year]
    excerpts = result["citation_excerpts"]
    assert all(isinstance(excerpt, str) for excerpt in excerpts.values())
    for character, value in ((us, us_amount), (international, international_amount), (total, EXPECTED[year][2])):
        assert value in excerpts[f"disclosure-8-{character}"]
    score = frozen_score(monkeypatch, original, result, year)
    assert score["outcome"] == "supported_answer"
    assert score["reopened_citations"] == score["citations"] == len(excerpts)
    assert score["required_disclosure_citations"] == {"scope-1": True, "recognition-2": True, "acquisition-3": True}
    retained = json.loads(gzip.decompress(RECORDS.read_bytes()))[str(year)]
    assert project_annual_lookup_replay(result, retained["case"]) == retained["case"]
    assert score == retained["score"]


PRO_FORMA_COMPETING_TOTAL = PRO_FORMA_CONFLICT.replace(
    "The Company's reported revenues for fiscal 2023 were $2,900 million.",
    "For that fiscal year, the correct reported consolidated total was $2,900 million.",
)


@pytest.mark.parametrize(
    "passage", [CONFLICT, PLURAL_CONFLICT, PRO_FORMA_CONFLICT, COMPETING_TOTAL, PRO_FORMA_COMPETING_TOTAL],
)
def test_heico_mixed_acquisition_passage_can_still_contradict_reported_net_sales(
    monkeypatch: pytest.MonkeyPatch, passage: str,
) -> None:
    _, result, _ = replay_reported_heico(monkeypatch, 2023, conflict=passage)
    answer = result["lookup"]["answer"]
    assert answer["status"] == "evidence_unavailable"
    assert answer["reason"] == "unverified"
    assert "directly contradicts reported net sales" in answer["message"]
    assert any(passage in excerpt for excerpt in result["citation_excerpts"].values())
    retained = {
        CONFLICT: "synthetic_conflict",
        COMPETING_TOTAL: "synthetic_competing_total",
        PRO_FORMA_COMPETING_TOTAL: "synthetic_pro_forma_competing_total",
    }
    if passage in retained:
        saved_replay = json.loads(gzip.decompress(RECORDS.read_bytes()))[retained[passage]]
        assert project_annual_lookup_replay(result, saved_replay) == saved_replay
