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

from frag.filing_claims import replay_claim_call
from frag.lookup import lookup_citation
from frag.revenue_selection import Selection, extract_selection, filing_inventory
from frag.store import SourceError

PHASE = Path(__file__).resolve().parents[1] / "artifacts/phase06"
INPUTS = PHASE / "model-periods/inputs.zip"
INPUTS_SHA = "97857029f28dfb02c95d55c1c5bbe09064575ed7e61f8e3043a2db326d99996d"
RETAINED = PHASE / "model-periods/live-run.json.gz"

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
        claims.append({"target": expected["cell"], "kind": "annual_period", "sources": headers, "fiscal_year": None})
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
