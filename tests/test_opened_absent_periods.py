"""Offline development regressions from the four released #77 controls."""

from hashlib import sha256
import json
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import pytest

from frag.citations import citation_text
from frag.lookup import ask_revenue, lookup_citation, replay_revenue
from frag.revenue_selection import filing_inventory, standalone_revenue_evidence
from test_fiscal_calendar_revenue import block_sockets as block_sockets


COHORT = Path(__file__).resolve().parents[1] / "artifacts/phase06/fresh-verification"
CONTROLS = ("AEO-2021", "ANF-2021", "URBN-2022", "BKE-2021")
HEADING_POSITIONS = {
    "AEO-2021": (4813, 3), "ANF-2021": (8, 978122), "URBN-2022": (4422, 3), "BKE-2021": (8, 502233),
}


def preserved_case(case_id: str) -> tuple[bytes, dict[str, Any], dict[str, Any], dict[str, Any]]:
    freeze = json.loads((COHORT / "freeze.json").read_bytes())
    with ZipFile(COHORT / "runner/inputs.zip") as runner, ZipFile(COHORT / "scorer/expected.zip") as scorer:
        assert sha256((COHORT / "scorer/expected.zip").read_bytes()).hexdigest() == freeze["scorer_sha256"]
        reference = json.loads(scorer.read("review.json"))
        question, = (case for case in reference["expected"] if case["case_id"] == case_id)
        accession = question["accession"]
        review, = (entry for entry in reference["reviews"] if entry["accession"] == accession)
        filing, = (entry for entry in freeze["cohort"]["filings"] if entry["accession"] == accession)
        original = runner.read(filing["path"])
    assert sha256(original).hexdigest() == filing["file_sha256"]["original.htm"]
    metadata = {key: filing[key] for key in ("accession", "form", "filing_date", "source_url")}
    metadata.update(company=filing["issuer"], provenance={"kind": "local_original"})
    return original, metadata, question, review


def lookup(
    original: bytes, metadata: dict[str, Any], year: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    source = standalone_revenue_evidence(filing_inventory(original), metadata, year, year + 1)
    record: dict[str, Any] = {}
    answer = ask_revenue(source, f"What was revenue in FY{year}?", fail_if_planned, record=record)
    assert replay_revenue(source, json.loads(json.dumps(record))) == answer
    assert answer["status"] == "evidence_unavailable"
    assert "fact" not in answer
    return source, answer


def fail_if_planned(payload: dict[str, Any]) -> str:
    pytest.fail("An unsupported lookup reached the planner")


def byte_offset(original: bytes, locator: dict[str, int]) -> int:
    lines = original.decode("utf-8-sig").split("\n")
    line, character = locator["line"] - 1, locator["character"] - 1
    prefix = "\n".join([*lines[:line], lines[line][:character]])
    return len(prefix.encode("utf-8")) + (3 if original.startswith(b"\xef\xbb\xbf") else 0)


@pytest.mark.parametrize("case_id", CONTROLS)
def test_absent_year_reopens_independently_reviewed_statement_cells(case_id: str) -> None:
    original, metadata, question, review = preserved_case(case_id)
    year = question["fiscal_year"]
    source, answer = lookup(original, metadata, year)
    assert answer["reason"] == "absent", answer["message"]
    assert answer["fiscal_year"] == year
    assert set(source["statement_periods"]["period_headers"]) == {
        str(year) for year in question["statement_period_inventory"]
    }
    citation, = answer["citations"]
    assert citation == lookup_citation(source, year, "statement-periods")
    context = citation["context_locators"]
    heading = context["statement_heading"]
    assert (heading["line"], heading["character"]) == HEADING_POSITIONS[case_id]
    excerpt = citation_text(original, source["source_hash"], citation).splitlines()
    assert excerpt[4].casefold() == review["statement_title"].casefold()
    assert excerpt[5].casefold() == review["row_label"].casefold()
    if case_id in {"AEO-2021", "BKE-2021"}:
        assert "fiscal_year_focus" in context
        assert "Filing fiscal year focus · FY2024" in excerpt
    label = context["metric_label"]
    assert (label["table"], label["row"], byte_offset(original, label)) == (
        review["dom_table"], review["dom_row"], review["label_cell_byte"],
    )
    newest = max(question["statement_period_inventory"])
    for observation in review["observations"]:
        observed_year = observation["fiscal_year"]
        header = citation["locator"] if observed_year == newest else context[f"year_{observed_year}"]
        prefix = context.get(f"date_prefix_{observed_year}")
        cells = [prefix, header] if prefix else [header]
        for locator, expected in zip(cells, observation["header_cells"], strict=True):
            assert (locator["table"], locator["row"], locator["cell"], byte_offset(original, locator)) == (
                review["dom_table"], expected["row"], expected["cell"], expected["byte"],
            )
            assert "".join(expected["text"].split()) in "".join("".join(excerpt[6:]).split())


def test_listed_year_with_unverified_observation_remains_an_evidence_gap() -> None:
    original, metadata, _, _ = preserved_case("BKE-2021")
    source, answer = lookup(original, metadata, 2024)
    observation, = (fact for fact in source["facts"] if fact["reporting_period"]["fiscal_year"] == 2024)
    assert observation["status"] == "provisional"
    assert answer["reason"] == "unverified"
    assert answer["citations"] == []


@pytest.mark.parametrize("replacement", [b"", b"Fiscal 2023"])
def test_incomplete_or_conflicting_inventory_remains_an_evidence_gap(replacement: bytes) -> None:
    original, metadata, _, review = preserved_case("ANF-2021")
    # Synthetic variants of the original with a missing or duplicate oldest fiscal year.
    oldest = review["observations"][-1]["header_cells"][0]
    offset = original.index(b"Fiscal 2022", oldest["byte"])
    changed = original[:offset] + replacement + original[offset + len(b"Fiscal 2022"):]
    source, answer = lookup(changed, metadata, 2021)
    assert not source.get("statement_periods")
    assert answer["reason"] == "unverified"
    assert answer["citations"] == []


def test_a_missing_header_and_revenue_amount_do_not_hide_another_statement_column() -> None:
    original, metadata, _, review = preserved_case("ANF-2021")
    # Synthetic variant. Cost of sales and other rows still populate the unlabeled column.
    oldest = review["observations"][-1]
    label = oldest["header_cells"][0]["byte"]
    amount = oldest["original_byte_offset"]
    row_cells = original.rindex(b"<td", label, amount)
    dollar_cell = original.rindex(b"<td", label, row_cells)
    revenue_cells_end = original.index(b"</td>", amount) + len(b"</td>")
    changed = (
        original[:label] + original[label:dollar_cell].replace(b"Fiscal 2022", b"", 1)
        + b"<td></td><td></td>" + original[revenue_cells_end:]
    )
    _, answer = lookup(changed, metadata, 2022)
    assert answer["reason"] == "unverified"
    assert answer["citations"] == []


def test_conflicting_inline_duration_blocks_absence_even_with_all_headers_present() -> None:
    original, metadata, _, _ = preserved_case("ANF-2021")
    # Synthetic variant. The comparative revenue context now spans just 13 weeks.
    context_start = original.index(b'id="c-4"')
    context_end = original.index(b"</xbrli:context>", context_start)
    context = original[context_start:context_end]
    assert b"2023-01-29" in context
    changed = original[:context_start] + context.replace(b"2023-01-29", b"2023-11-05") + original[context_end:]
    _, answer = lookup(changed, metadata, 2021)
    assert answer["reason"] == "unverified"
    assert answer["citations"] == []


@pytest.mark.parametrize("hidden_row", [
    b'<tr style="display:none"><td>Hidden</td></tr>',
    b'<tbody hidden><tr><td><table><tr><td>Hidden</td></tr></table></td></tr></tbody>',
])
def test_hidden_rows_and_cells_count_toward_original_citation_coordinates(hidden_row: bytes) -> None:
    original, metadata, _, review = preserved_case("ANF-2021")
    # Synthetic variant. The already-hidden cells and the inserted row shift DOM positions only.
    first_header = review["observations"][0]["header_cells"][0]["byte"]
    row_start = original.rindex(b"<tr>", 0, first_header)
    changed = original[:row_start] + hidden_row + original[row_start:]
    _, answer = lookup(changed, metadata, 2021)
    assert answer["reason"] == "absent"
    citation, = answer["citations"]
    assert (citation["locator"]["row"], citation["locator"]["cell"]) == (3, 5)
    assert citation["context_locators"]["metric_label"]["row"] == 4
