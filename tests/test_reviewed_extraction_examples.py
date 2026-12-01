"""Regression for the unlabeled General Dynamics total in the frozen #85 original."""

import json
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import pytest

from frag.cli import main
from frag.extraction_examples import load_approved_examples
from frag.filing_repair import run_filing_repair
from frag.lookup import ask_revenue
from frag.revenue_selection import filing_inventory, run_rules
from frag.store import SourceMetadata, SourceStore
from frag.verification import inspect_revenue

PHASE = Path("artifacts/phase06")


def frozen_filing(ticker: str) -> tuple[bytes, dict[str, Any]]:
    with ZipFile(PHASE / "fresh-lookup/runner/inputs.zip") as filings:
        sources = json.loads(filings.read("manifest.json"))["sources"]
        filing = next(source for source in sources if source["ticker"] == ticker)
        original = filings.read(filing["path"])
    digest = filing["file_sha256"]["original.htm"]
    return original, {
        **filing, "company": filing["issuer"], "provenance": {"kind": "local_original"},
        "source_id": f"sha256:{digest}", "source_hash": digest,
    }


def test_unlabeled_general_dynamics_total_keeps_first_value_cell() -> None:
    original, source = frozen_filing("GD")
    inventory = filing_inventory(original)
    assert inventory.original_sha256 == "cd1aade7884448cff31c693e89f5500f09532d045306d4b73fc8c454cbf9e401"
    result = run_rules(inventory, source)
    facts = {fact["reporting_period"]["fiscal_year"]: fact for fact in result["observations"]}
    assert 2024 in facts, result["diagnostics"]
    fact = facts[2024]
    assert fact["normalized_amount"] == "47716000000"
    assert (fact["currency"], fact["scale"], fact["scope"]) == ("USD", 1000000, "consolidated")
    assert fact["reporting_period"] == {
        "kind": "annual", "fiscal_year": 2024, "start": "2024-01-01", "end": "2024-12-31",
    }
    value = fact["locators"]["value"]
    assert (value["table"], value["row"], value["cell"]) == (37, 7, 2)
    assert fact["inline_xbrl"]["fact_element_id"] == "f-57"
    assert fact["status"] == "provisional"
    assert result["stop"] == "verification_gap"


def test_repair_retrieves_only_approved_issuer_disjoint_layout_guidance(tmp_path: Path) -> None:
    library = json.loads((PHASE / "reviewed-extraction/library.json").read_bytes())
    approved = library["examples"][0]
    for approval in ("draft", "rejected"):
        library["examples"].append({**approved, "id": approval, "approval": {"status": approval}})
    library_path = tmp_path / "examples.json"
    library_path.write_text(json.dumps(library), encoding="utf-8")
    examples = load_approved_examples(library_path)
    original, source = frozen_filing("RTX")
    source |= inspect_revenue(original, source)

    def abstain(evidence: str) -> tuple[str, dict[str, Any]]:
        assert [example["id"] for example in json.loads(evidence)["reviewed_examples"]] == [approved["id"]]
        assert "47716000000" not in evidence
        assert "f-57" not in evidence
        return "null", {}

    repair = run_filing_repair(original, source, model=abstain, selection_examples=examples)
    assert repair["retry"]["validation"] == "abstained"
    replay = run_filing_repair(original, source, saved=repair, selection_examples=examples)
    assert replay["matched"]

    # A family alias is enough to exclude the example even when the accession and hash differ.
    same_family = {**source, "family_names": [*source["family_names"], "generaldynamicscorp"]}
    repair = run_filing_repair(original, same_family, model=lambda _: ("null", {}), selection_examples=examples)
    assert json.loads(repair["model_input"])["reviewed_examples"] == []


def test_manual_repair_and_replay_can_use_reviewed_examples_from_the_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    original, filing = frozen_filing("RTX")
    store = tmp_path / "store"
    source = SourceStore(store).ingest_bytes(
        original, provenance="local_original",
        metadata=SourceMetadata(company=filing["company"], accession=filing["accession"], form=filing["form"],
                                filing_date=filing["filing_date"], source_url=filing["source_url"]),
    )
    options = ["--store", str(store), "--reviewed-examples", str(PHASE / "reviewed-extraction/library.json")]
    record = tmp_path / "repair.json"

    def propose(evidence: str, **settings: Any) -> tuple[str, dict[str, Any]]:
        assert settings["reviewed_examples"] is True
        retrieved, = json.loads(evidence)["reviewed_examples"]
        assert "Products and Services" in retrieved["excerpt"]
        return "null", {}

    monkeypatch.setattr("frag.cli.propose_filing_locators", propose)
    assert main(["repair-filing", source["source_id"], *options, "--record", str(record)]) == 0
    assert json.loads(capsys.readouterr().out)["version"] == 2
    saved = json.loads(record.read_bytes())
    assert saved["retry"]["validation"] == "abstained"

    def offline_model(*_: object, **__: object) -> None:
        pytest.fail("Replaying a repair cannot call the model.")

    monkeypatch.setattr("frag.cli.propose_filing_locators", offline_model)
    assert main(["replay-filing-repair", str(record), *options]) == 0
    assert json.loads(capsys.readouterr().out)["matched"]


@pytest.mark.parametrize("value_cell", [2, 3])
def test_repair_does_not_answer_with_a_provisional_or_wrong_cell(value_cell: int) -> None:
    original, source = frozen_filing("GD")
    source |= inspect_revenue(original, source)
    proposal = json.dumps({"table": 37, "row": 7, "cells": [[2024, value_cell]]})
    repair = run_filing_repair(original, source, model=lambda _: (proposal, {}), selection_examples=())
    retry = repair["retry"]
    if value_cell == 2:
        assert retry["validation"] == "accepted"
        assert retry["result"]["stop"] == "verification_gap"
        assert retry["locators"]["2024"]["cell"] == 2
    else:
        assert retry["validation"] == "rejected"
        assert retry["result"]["stop"] == "invalid_locator"
        assert retry["result"]["observations"] == []

    def unexpected_lookup(_: dict[str, Any]) -> str:
        pytest.fail("An evidence gap must stop before lookup planning.")

    evidence = {"facts": retry["result"]["observations"], "diagnostics": retry["result"]["diagnostics"]}
    answer = ask_revenue(source | evidence, "What was revenue in FY2024?", unexpected_lookup)
    assert answer["status"] == "evidence_unavailable"
    assert "fact" not in answer
