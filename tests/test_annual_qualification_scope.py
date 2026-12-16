"""Replay qualification decisions at the normal annual revenue lookup boundary."""

from copy import deepcopy
import gzip
from hashlib import sha256
import importlib
from io import BytesIO
import json
from typing import Any
from zipfile import ZipFile

import pytest

from frag.filing_claims import project_annual_lookup_replay
from frag.annual_note_claims import NoteDiscoveryCache
from test_issuer_naming_review import BASELINE
from test_model_periods import EVALUATION, PHASE, alter_original_heading, evaluation_case


AMOUNTS = {
    "CAVA-2024": "963713000",
    "DECK-2023": "3627286000",
    "DECK-2024": "4287763000",
    "CAVA-2022": "564119000",
    "CAVA-2023": "728700000",
    "DECK-2025": "4985612000",
}
QUALIFICATIONS = {
    "CAVA-2024": {"8:1308571": "deferred tax assets"},
    "DECK-2023": {"8:1420616": "segment results"},
    "DECK-2024": {"8:1421462": "share", "8:1453364": "SG&A"},
}
REPLAY_RECORDS = EVALUATION / "cava-deckers-qualification/cases.json.gz"


@pytest.mark.parametrize("version", ["original-note-claims-v1", "original-note-claims-v2"])
def test_legacy_review_projection_keeps_requests_decisions_answers_and_citations_exact(version: str) -> None:
    saved: dict[str, Any] = {
        "notes_interpretation": {
            "version": version,
            "calls": {"notes-review": {"request": {"model": "recorded-alias"}}},
            "outcomes": {"fact": {"decisions": [{"status": "supported"}], "gaps": []}},
        },
        "lookup": {
            "original_cell": {"locator": {"table": 1, "row": 2}},
            "answer": {"status": "answered", "citations": [{"id": "revenue"}]},
        },
    }
    current = deepcopy(saved)
    review = current["notes_interpretation"]
    review["review_schema_version"] = 2
    review["outcomes"]["fact"]["candidates_considered"] = [{"id": "candidate-1"}]
    assert project_annual_lookup_replay(current, saved) == saved
    assert "review_schema_version" not in saved["notes_interpretation"]
    assert "candidates_considered" not in saved["notes_interpretation"]["outcomes"]["fact"]

    for path, changed in [
        (("notes_interpretation", "calls", "notes-review", "request", "model"), "different-alias"),
        (("notes_interpretation", "outcomes", "fact", "decisions", 0, "status"), "inapplicable"),
        (("lookup", "original_cell", "locator", "row"), 3),
        (("lookup", "answer", "status"), "evidence_unavailable"),
        (("lookup", "answer", "citations", 0, "id"), "other-citation"),
        (("notes_interpretation", "review_schema_version"), 3),
    ]:
        drifted = deepcopy(current)
        parent: Any = drifted
        for segment in path[:-1]:
            parent = parent[segment]
        parent[path[-1]] = changed
        assert project_annual_lookup_replay(drifted, saved) != saved

    tagged = deepcopy(current)
    assert project_annual_lookup_replay(current, tagged) == tagged
    tagged["notes_interpretation"]["outcomes"]["fact"]["candidates_considered"] = [{"id": "different"}]
    assert project_annual_lookup_replay(current, tagged) != tagged
    del tagged["notes_interpretation"]["review_schema_version"]
    assert project_annual_lookup_replay(current, tagged) != tagged


def conflicting_qualification(archive: bytes, conflict_kind: str) -> bytes:
    """Insert a synthetic revenue contradiction in a share or segment passage."""
    if conflict_kind == "segment-conflict":
        original_comparison = ("worldwide wholesale operations of the UGG brand, HOKA brand, Teva brand, Sanuk brand, "
                               "and Other brands (primarily the AHNU brand and the Koolaburra brand), and DTC.")
        revised_comparison = ("worldwide wholesale operations of the UGG brand and DTC, and the consolidated top line "
                              "for FY2023 was revised to $3,527,286,000.")
        return alter_original_heading(
            archive, 1420990, original_comparison, revised_comparison.ljust(len(original_comparison)),
        )
    output = BytesIO()
    with ZipFile(BytesIO(archive)) as source, ZipFile(output, "w") as variant:
        manifest = json.loads(source.read("manifest.json"))
        filing, = manifest["sources"]
        original = source.read(filing["path"])
        lines = original.decode().split("\n")
        anchor = 1421461
        preceding, paragraph = lines[7][:anchor], lines[7][anchor:]
        if conflict_kind == "same-sentence-conflict":
            marker = "5,000,000</ix:nonFraction> shares."
            start = paragraph.index(marker) + len(marker) - 1
            end = start + 1
            conflict = "; the amount we reported for the year ended March 31, 2024 should instead read $4,187,763,000."
        else:
            start = paragraph.index("The stock split and the authorized share increase were effected")
            end_marker = "(Annual Meeting)."
            end = paragraph.index(end_marker, start) + len(end_marker)
            assert end < 4000
            conflict = ("The Company restated consolidated net sales for the fiscal year ended March 31, 2024 "
                        "from $4,287,763,000 to $4,187,763,000.").ljust(end - start)
        lines[7] = preceding + paragraph[:start] + conflict + paragraph[end:]
        changed = "\n".join(lines).encode()
        filing["synthetic_derivative_of_sha256"] = sha256(original).hexdigest()
        filing["file_sha256"]["original.htm"] = sha256(changed).hexdigest()
        variant.writestr("manifest.json", json.dumps(manifest))
        variant.writestr(filing["path"], changed)
    return output.getvalue()


def replay_qualification(
    monkeypatch: pytest.MonkeyPatch, case_id: str, *, conflict_kind: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any], bytes]:
    monkeypatch.syspath_prepend(str(PHASE.parents[1] / "scripts"))
    runner = importlib.import_module("lookup_model_periods")
    archive, saved = evaluation_case(case_id, captures_path=BASELINE)
    if conflict_kind is not None:
        archive = conflicting_qualification(archive, conflict_kind)

    def reply(_: str, stage: str, request: dict[str, Any]) -> str:
        if conflict_kind is None:
            return str(runner.replay_case(saved, stage, request))
        # Source-bound IDs and offsets change in the synthetic derivative.
        ledger = (saved["notes_interpretation"] if stage.startswith("notes-")
                  else saved["period_interpretation"] if stage.startswith(("period-", "money-"))
                  else saved["search"])
        retained = str(runner.replay_case(saved, stage, ledger["calls"][stage]["request"]))
        if stage != f"notes-review-{case_id.rsplit('-', 1)[-1]}-2":
            return retained
        candidates = json.loads(request["messages"][1]["content"])["candidates"]
        claims = json.loads(retained)["claims"]
        conflict, = (claim for claim in claims if any(
            "should instead read $4,187,763,000" in source["text"]
            or "restated consolidated net sales" in source["text"]
            or "consolidated top line for FY2023 was revised" in source["text"]
            for source in candidates[claim["candidate"]]["sources"].values()
        ))
        conflict.update(status="conflicting", reason="The note contradicts the reported consolidated net sales amount.")
        return json.dumps({"claims": claims})

    result = runner.run(
        archive, reply, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        note_discovery_cache=NoteDiscoveryCache(), planner_alias="frag-qwen25-15b-q4km",
        validate_primary_statement=True, match_fiscal_calendar_evidence=True, ground_period_absence=True,
        semantic_statement_review=False,
        scoped_interval_headers=True, match_tagged_fiscal_year_names=True,
    )[case_id]
    return result, saved, archive


@pytest.mark.parametrize("case_id", QUALIFICATIONS)
def test_out_of_scope_disclosure_does_not_withhold_consolidated_revenue(
    monkeypatch: pytest.MonkeyPatch, case_id: str,
) -> None:
    case, saved, archive = replay_qualification(monkeypatch, case_id)
    lookup = case["lookup"]
    assert saved["lookup"]["answer"]["status"] == "evidence_unavailable"
    assert lookup["answer"]["status"] == "answered"
    assert lookup["fact"]["normalized_amount"] == AMOUNTS[case_id]
    assert lookup["original_cell"] == saved["lookup"]["original_cell"]
    assert lookup["fact"]["reporting_period"] == saved["lookup"]["fact"]["reporting_period"]
    assert lookup["fact"]["fiscal_year_sources"] == saved["lookup"]["fact"]["fiscal_year_sources"]
    outcome, = case["notes_interpretation"]["outcomes"].values()
    assert not outcome["gaps"]
    for locator, reason in QUALIFICATIONS[case_id].items():
        decision, = (item for item in outcome["decisions"] if locator in item["sources"])
        assert decision["status"] == "inapplicable"
        assert reason.casefold() in decision["reason"].casefold()

    with ZipFile(BytesIO(archive)) as inputs, ZipFile(EVALUATION / "custody.zip") as custody, \
            ZipFile(BytesIO(custody.read("scorer/expected.zip"))) as scorer:
        source, = json.loads(inputs.read("manifest.json"))["sources"]
        original = inputs.read(source["path"])
        reviewed = json.loads(scorer.read("review.json"))
    reference, = (item for item in reviewed["reviews"] if item["accession"] == source["accession"])
    question, = (item for item in reviewed["expected"] if item["case_id"] == case_id)
    score = importlib.import_module("score_annual_lookup_measurement").score_case
    before, after = [score(original, record["original_sha256"], record, question, reference, [])
                     for record in (saved, case)]
    assert after["outcome"] == "supported_answer"
    assert after["reopened_citations"] == after["citations"]
    assert before["required_disclosure_citations"] == after["required_disclosure_citations"]
    saved_replay = json.loads(gzip.decompress(REPLAY_RECORDS.read_bytes()))[case_id]
    assert project_annual_lookup_replay(case, saved_replay) == saved_replay


@pytest.mark.parametrize("case_id", sorted(AMOUNTS.keys() - QUALIFICATIONS.keys()))
def test_previously_supported_lookup_replays_unchanged(monkeypatch: pytest.MonkeyPatch, case_id: str) -> None:
    case, saved, _ = replay_qualification(monkeypatch, case_id)
    assert case["lookup"]["answer"]["status"] == "answered"
    assert case["lookup"]["fact"]["normalized_amount"] == AMOUNTS[case_id]
    # Each focused run opens a fresh cache. The cohort reuses discovery after
    # the first lookup for the same filing.
    saved["notes_interpretation"]["discovery"]["reused"] = False
    assert project_annual_lookup_replay(case, saved) == saved


@pytest.mark.parametrize(("case_id", "conflict_kind", "wording"), [
    ("DECK-2024", "genuine-conflict", "restated consolidated net sales"),
    ("DECK-2024", "same-sentence-conflict", "should instead read $4,187,763,000"),
    ("DECK-2023", "segment-conflict", "consolidated top line for FY2023 was revised"),
])
def test_mixed_qualification_with_applicable_conflict_still_withholds(
    monkeypatch: pytest.MonkeyPatch, case_id: str, conflict_kind: str, wording: str,
) -> None:
    case, saved, _ = replay_qualification(monkeypatch, case_id, conflict_kind=conflict_kind)
    lookup = case["lookup"]
    assert lookup["fact"]["locators"]["value"] == saved["lookup"]["fact"]["locators"]["value"]
    assert lookup["fact"]["reporting_period"] == saved["lookup"]["fact"]["reporting_period"]
    assert lookup["answer"]["reason"] == "unverified"
    assert "The note contradicts the reported consolidated net sales amount." in lookup["answer"]["message"]
    assert any(wording in excerpt for excerpt in case["citation_excerpts"].values())
    assert all(isinstance(excerpt, str) for excerpt in case["citation_excerpts"].values())
    assert "Allowance for doubtful accounts reduces revenue" not in lookup["answer"]["message"]
    saved_replay = json.loads(gzip.decompress(REPLAY_RECORDS.read_bytes()))[conflict_kind]
    assert project_annual_lookup_replay(case, saved_replay) == saved_replay
