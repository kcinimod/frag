"""CLI acceptance for the local filing repair pilot."""

import json
from pathlib import Path
import re
import socket
from typing import Any
from zipfile import ZipFile

import pytest

from frag.cli import main
from frag.store import SourceMetadata, SourceStore

PHASE = Path("artifacts/phase06")
RECORDS = PHASE / "filing-repair"


def preserve_development(store: Path, cik: str, *, conflicting_focus: bool = False) -> str:
    with ZipFile(PHASE / "expanded-extraction/development-inputs.zip") as bundle:
        sources = json.loads(bundle.read("manifest.json"))["sources"]
        source, = [entry for entry in sources if entry["cik"] == cik]
        original = bundle.read(source["path"])
        if conflicting_focus:
            # Synthetic negative control based on the preserved filing.
            original, substitutions = re.subn(rb'(name="dei:DocumentFiscalYearFocus"[^>]*>)2025',
                                               rb"\g<1>2005", original)
            assert substitutions == 1
        result = SourceStore(store).ingest_bytes(
            original, provenance="local_original",
            metadata=SourceMetadata(company=source["issuer"], accession=source["accession"],
                                    form=source["form"], filing_date=source["filing_date"],
                                    source_url=source["source_url"]),
        )
    return str(result["source_id"])


def test_replay_rejects_an_original_other_than_the_saved_filing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    source = preserve_development(tmp_path, "0000109198")
    record = tmp_path / "wrong-original.json"
    record.write_text(json.dumps({
        "version": 1, "source_id": source, "original_sha256": "0" * 64,
        "model_status": "proposed", "proposal": "null",
    }), encoding="utf-8")
    assert main(["replay-filing-repair", str(record), "--store", str(tmp_path)]) == 1
    error = json.loads(capsys.readouterr().err)
    assert "original hash" in error["error"]


@pytest.mark.parametrize(("cik", "name", "years"), [
    ("0000109198", "tjx", [2023, 2024, 2025]),
    ("0000745732", "ross", [2022, 2023, 2024]),
    ("0000109198", "conflicting-value", []),
])
def test_cli_replays_saved_locators_with_sockets_blocked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch,
    cik: str, name: str, years: list[int],
) -> None:
    preserve_development(tmp_path, cik)

    def forbid_socket(*args: object, **kwargs: object) -> None:
        raise AssertionError("Offline filing replay tried to open a socket.")

    monkeypatch.setattr(socket, "socket", forbid_socket)
    record = RECORDS / f"{name}.json"
    saved = json.loads(record.read_bytes())
    assert main(["replay-filing-repair", str(record), "--store", str(tmp_path)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["matched"]
    assert result["baseline"]["stop"] == "verification_gap"
    assert result["ordinary_extraction"] == saved["ordinary_extraction"]
    retry = result["retry"]
    assert retry == saved["retry"]
    if not years:
        assert retry["validation"] == "rejected"
        assert retry["result"]["stop"] == "invalid_locator"
        assert retry["result"]["observations"] == []
        assert retry["locators"] is None
        return

    assert retry["validation"] == "accepted"
    assert retry["result"]["stop"] == "verification_gap"
    facts = retry["result"]["observations"]
    assert [fact["reporting_period"]["fiscal_year"] for fact in facts] == years
    assert all(fact["status"] == "provisional" and fact["reporting_period"]["start"] for fact in facts)
    assert [fact["locators"]["value"] for fact in facts] == [item["value"] for item in retry["locators"]["periods"]]


def test_cli_rejects_original_fiscal_focus_incompatible_with_displayed_dates(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    source = preserve_development(tmp_path, "0000109198", conflicting_focus=True)
    saved = json.loads((RECORDS / "tjx.json").read_bytes())
    saved.update(source_id=source, original_sha256=source.removeprefix("sha256:"))
    record = tmp_path / "conflicting-focus.json"
    record.write_text(json.dumps(saved), encoding="utf-8")
    assert main(["replay-filing-repair", str(record), "--store", str(tmp_path)]) == 1
    retry = json.loads(capsys.readouterr().out)["retry"]
    assert retry["validation"] == "rejected"
    assert "fiscal year focus" in retry["result"]["diagnostics"][0]["message"]
    assert retry["result"]["observations"] == []


@pytest.mark.parametrize("conflicting_scale", [False, True])
def test_cli_verifies_consistent_original_evidence_and_rejects_conflicting_units(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch,
    conflicting_scale: bool,
) -> None:
    original = Path("tests/fixtures/synthetic_filing_repair.html").read_bytes()
    if conflicting_scale:
        original = original.replace(b"<!-- alternate scale -->", b"(in thousands; per-share amounts in dollars)")
    # This synthetic fixture exercises the real filing path with a simulated model response.
    source = SourceStore(tmp_path).ingest_bytes(
        original, provenance="local_original",
        metadata=SourceMetadata(company="Example Corp", form="10-K", filing_date="2025-02-15"),
    )
    expected_stop = "extraction_gap" if conflicting_scale else "verification_gap"

    def propose(evidence: str, **options: Any) -> tuple[str, dict[str, Any]]:
        assert json.loads(evidence)["stop"] == expected_stop
        return json.dumps({
            "table": 1, "heading": 1, "row": 3, "annual": "a-r1c2",
            "periods": [["d-r2c2", "v-r3c3"], ["d-r2c3", "v-r3c5"]],
        }), {}

    monkeypatch.setattr("frag.cli.propose_filing_locators", propose)
    record = tmp_path / "repair.json"
    assert main(["repair-filing", source["source_id"], "--store", str(tmp_path), "--record", str(record)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["baseline"]["stop"] == expected_stop
    retry = result["retry"]
    facts = retry["result"]["observations"]
    if conflicting_scale:
        assert retry["validation"] == "rejected"
        assert "consolidated statement scale" in retry["result"]["diagnostics"][0]["message"]
        assert facts == []
    else:
        assert retry["validation"] == "accepted"
        assert retry["result"]["stop"] is None
        assert [(fact["reporting_period"]["fiscal_year"], fact["normalized_amount"], fact["status"])
                for fact in facts] == [(2023, "70000000", "verified"), (2024, "80000000", "verified")]
