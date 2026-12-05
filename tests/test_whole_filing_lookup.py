"""Opened qualification at the whole-filing scan and original lookup boundary."""

import importlib
import gzip
import json
from pathlib import Path

import pytest

from frag.citations import citation_text
from frag.revenue_selection import Selection, filing_inventory

PHASE = Path(__file__).resolve().parents[1] / "artifacts/phase06"


def test_original_span_discovery_restores_autodesk_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.syspath_prepend(str(PHASE))
    scanner = importlib.import_module("whole_filing_scan")
    lookup = importlib.import_module("whole_filing_verification")
    autodesk = importlib.import_module("autodesk_notes_replay")
    original, source, questions = autodesk.filing_inputs()
    source["ticker"] = "ADSK"
    retained = json.loads(gzip.decompress((PHASE / "whole-filing-lookup/ADSK.json.gz").read_bytes()))
    attempts = iter(attempt for chunk in retained["chunks"] for attempt in chunk["attempts"])

    def reply(request: dict[str, object]) -> dict[str, object]:
        attempt = next(attempts)
        assert request == attempt["request"]
        return dict(attempt["reply"])

    scan = scanner.scan_filing(original, reply, discovery="original-spans-v3")
    assert next(attempts, None) is None
    case = lookup.lookup_filing(filing_inventory(original), original, source, questions, scan)["ADSK-2025"]
    assert case["lookup"]["answer"]["status"] == "answered"
    assert case["lookup"]["fact"]["normalized_amount"] == "6131000000"
    assert "6,131" in case["citation_excerpts"]["revenue"]
    assert {item["topic"] for item in case["assessment"]["decisions"] if item["status"] == "supported"} == {
        "sales_model", "acquisition", "revenue_breakdown", "hedge", "consolidation", "recognition",
    }
    assert case["assessment"]["gaps"] == []
    assert {key for chunk in scan["chunks"] for key in chunk["links"]["notes"]} >= {"T49", "T72"}
    assert not any({"T49", "T72"} & set(chunk["model_note_links"]) for chunk in scan["chunks"])


def test_split_chunks_retain_the_original_context(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.syspath_prepend(str(PHASE))
    runner = importlib.import_module("whole_filing_scan")
    # Synthetic split control. Each filler still fits with its governing context.
    original = b"""<h1>Consolidated Statements of Operations</h1>
<p>(In millions)</p><table><tr><td>Years ended December 31</td><td>2024</td></tr>
<tr><td>Operating expenses and several unrelated categories</td><td>99</td></tr>
<tr><td>Revenue</td><td>123</td></tr></table>
<h1>Notes to Consolidated Financial Statements</h1><h2>Note 1. Revenue</h2>
<p>Revenue is recognized upon delivery under the terms of sales contracts.</p>
<p>Contracts are measured at the contract price upon customer acceptance.</p>"""
    def reply(request: dict[str, object]) -> dict[str, str]:
        messages = request["messages"]
        assert isinstance(messages, list)
        identifiers = {line.split(" ", 1)[0] for line in messages[1]["content"].splitlines()}
        return {"content": json.dumps({
            "rows": sorted({"T1R3"} & identifiers),
            "headers": ["T1R1"] if "T1R3" in identifiers else [],
            "scales": ["P2:1"] if "T1R3" in identifiers else [],
            "notes": sorted({"P7:1"} & identifiers),
        })}

    scan = runner.scan_filing(original, reply, budget=175)
    chunks = scan["chunks"]
    row = next(chunk for chunk in chunks if "T1R3" in chunk["body"])
    assert {"T1R1", "P1:1", "P2:1"} <= set(row["context"])
    assert row["links"] == {"rows": ["T1R3"], "headers": ["T1R1"], "scales": ["P2:1"], "notes": []}
    header_chunk = next(chunk for chunk in chunks if "T1R1" in chunk["body"])
    assert header_chunk["id"] != row["id"]
    assert not any(header_chunk["links"].values())
    note = next(chunk for chunk in chunks if "P7:1" in chunk["body"])
    assert note["links"]["notes"] == ["P7:1"]
    assert "P5:52" in note["context"]
    heading_chunk = next(chunk for chunk in chunks if "P5:52" in chunk["body"])
    assert heading_chunk["id"] != note["id"]
    assert scan["coverage"]["completed"] == scan["coverage"]["planned"]
    entries = scan["entries"]
    for key, starting_html in {
        "P1:1": "<h1>", "P2:1": "<p>", "T1R1": "<tr>", "T1R3": "<tr>", "P5:52": "<h2>",
    }.items():
        line = entries[key]["locator"]["line"] - 1
        column = entries[key]["locator"]["character"] - 1
        assert original.splitlines()[line][column:].decode().startswith(starting_html)
    paragraph = entries["P7:1"]
    assert citation_text(original, scan["original_sha256"], {
        "title": "Contract measurement", "id": "contract",
        "locator": {"start": paragraph["locator"], "end_exclusive": paragraph["end_exclusive"]},
    }).endswith("Contracts are measured at the contract price upon customer acceptance.\n")


def test_note_title_inside_a_table_governs_later_table_chunks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.syspath_prepend(str(PHASE))
    runner = importlib.import_module("whole_filing_scan")
    original = b"""<table><tr><td>Notes to Consolidated Financial Statements</td><td>58</td></tr></table>
<p>Consolidated statements begin here.</p>
<h1>Notes to Consolidated Financial Statements</h1>
<table><tr><td>NOTE 14 - REVENUES</td></tr></table>
<table><tr><td>Annual revenue was derived from company-owned stores, e-commerce, and distribution.</td></tr>
<tr><td>Wholesale revenue</td><td>555</td></tr></table>"""
    scan = runner.scan_filing(original, lambda _: {
        "content": '{"rows":[],"headers":[],"scales":[],"notes":[]}',
    }, budget=151)
    intro = next(chunk for chunk in scan["chunks"] if "P2:1" in chunk["body"])
    title = next(chunk for chunk in scan["chunks"] if "T2R1" in chunk["body"])
    table = next(chunk for chunk in scan["chunks"] if "T3R2" in chunk["body"])
    assert "T1R1" not in intro["context"]
    assert title["id"] != table["id"]
    assert table["status"] == "completed"
    assert "T2R1" in table["context"]
    assert scan["entries"]["T2R1"]["locator"] == {"line": 4, "character": 8}


def test_oversized_paragraph_is_retained_as_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.syspath_prepend(str(PHASE))
    runner = importlib.import_module("whole_filing_scan")
    original = b"<p>Before</p>\n<p>" + b"long paragraph " * 30 + b"</p>\n<p>After</p>"
    scan = runner.scan_filing(original, lambda _: {
        "content": '{"rows":[],"headers":[],"scales":[],"notes":[]}',
    }, budget=100)
    assert scan["coverage"] == {"planned": 3, "completed": 2, "failed": 0, "skipped": 1}
    skipped, = (chunk for chunk in scan["chunks"] if chunk["status"] == "skipped")
    assert skipped["body"] == ["P2:1"]
    assert skipped["attempts"] == []
    assert scan["entries"]["P2:1"]["locator"] == {"line": 2, "character": 1}


@pytest.mark.parametrize(("control", "discovery"), [
    ("positive", None), ("missing_note", None), ("conflicting_note", None),
    ("unclassified_note", None), ("failed_chunk", None), ("foreign_caption", None),
    ("conflicting_note", "original-spans-v3"), ("unclassified_note", "original-spans-v3"),
    ("duplicate_notes_title", "original-spans-v3"), ("failed_chunk", "original-spans-v3"),
    ("unclassified_scope", "original-spans-v3"),
])
def test_nominations_through_standalone_lookup(
    monkeypatch: pytest.MonkeyPatch, control: str, discovery: str | None,
) -> None:
    monkeypatch.syspath_prepend(str(PHASE))
    scanner = importlib.import_module("whole_filing_scan")
    lookup = importlib.import_module("whole_filing_verification")
    original_note = importlib.import_module("original_note_replay")
    autodesk = importlib.import_module("autodesk_notes_replay")
    original, source, questions = autodesk.filing_inputs()
    if control == "duplicate_notes_title":
        # Synthetic control with an extra notes title before the statements.
        original = b"<h1>Notes to Consolidated Financial Statements</h1>\n" + original
    if control == "conflicting_note":
        original = original.replace(
            b"</body>", b"<p>Reported consolidated revenue for fiscal 2025 was misstated.</p></body>", 1,
        )
    if control == "unclassified_note":
        original = original.replace(
            b"</body>", b"<p>18. Revenue Reconciliation: Fiscal 2025 consolidated revenue of $6,131 million includes "
            b"$1,000 million mistakenly attributed to Autodesk. The amount attributable to Autodesk was "
            b"$5,131 million.</p></body>", 1,
        )
    if control == "unclassified_scope":
        original = original.replace(
            b"</body>", b"<p>18. Revenue Reconciliation: Fiscal 2025 consolidated revenue of $6,131 million "
            b"includes $1,000 million attributable to an unconsolidated joint venture. The amount attributable "
            b"to Autodesk was $5,131 million.</p></body>", 1,
        )
    inventory = filing_inventory(original)
    if control == "conflicting_note":
        source["provenance"] = {"kind": "synthetic"}
    # In the unclassified-note control, the test adapter isolates the
    # applicability check by passing the modified HTML as a local original.
    source["source_hash"] = inventory.original_sha256
    source["source_id"] = f"sha256:{inventory.original_sha256}"
    source["ticker"] = "ADSK"
    selection = Selection("table-33", "table-33/row-10")
    records = original_note.discover(inventory, selection)
    entries, _ = scanner.inventory_items(inventory)
    starts = {lookup.point(entry["locator"]): key for key, entry in entries.items()}
    notes = {starts[lookup.point(record["locator"]["start"])] for record in records
             if record["topic"] != "recognition" or control != "missing_note"}
    if control in {"unclassified_note", "unclassified_scope"}:
        notes.add(next(key for key, entry in entries.items() if entry["text"].startswith("18. Revenue Reconciliation")))
    unrelated = next(key for key, entry in entries.items()
                     if entry["kind"] == "paragraph" and "in millions" in entry["text"].casefold()
                     and any(table.position < lookup.point(entry["locator"])
                             for table in inventory.document.visible_tables if table.number == 33))
    failure = next(key for key, entry in entries.items() if entry["kind"] == "paragraph"
                   and entry["text"].startswith("UNITED STATES"))

    def reply(request: dict[str, object]) -> dict[str, str]:
        messages = request["messages"]
        assert isinstance(messages, list)
        prompt = {line.split(" ", 1)[0] for line in messages[1]["content"].splitlines() if line}
        if failure in prompt and control == "failed_chunk":
            return {"error": "Injected model failure"}
        return {"content": json.dumps({
            "rows": sorted(prompt & {"T33R10"}), "headers": [],
            "scales": sorted(prompt & {unrelated}) if control == "foreign_caption" else [],
            "notes": sorted(prompt & notes),
        })}

    scan = scanner.scan_filing(original, reply, discovery=discovery)
    year = [question for question in questions if question["case_id"] == "ADSK-2025"]
    case = lookup.lookup_filing(inventory, original, source, year, scan)["ADSK-2025"]
    assert case["lookup"]["fact"]["normalized_amount"] == "6131000000"
    if control in {"positive", "foreign_caption", "duplicate_notes_title"}:
        assert case["lookup"]["answer"]["status"] == "answered"
        assert "6,131" in case["citation_excerpts"]["revenue"]
        if control == "foreign_caption":
            assert case["statement_links"]["scales"] == [{
                "id": unrelated, "locator": entries[unrelated]["locator"], "status": "unconfirmed",
                "fiscal_years": [], "confirmed_locators": [],
                "reason": "The original verifier did not establish this link for the selected row.",
            }]
    else:
        assert case["lookup"]["answer"]["status"] == "evidence_unavailable"
        assert "fact" not in case["lookup"]["answer"]
        assert case["lookup"]["fact"]["status"] == "provisional"
        if control == "failed_chunk":
            assert scan["coverage"]["failed"] > 0
            assert case["selection_stop"] == "filing_scan_coverage"
        else:
            assert "applicable_notes" in case["lookup"]["fact"]["unresolved_requirements"]
            if control == "conflicting_note":
                assert any(decision["topic"] == "basis_qualification" for decision in case["assessment"]["decisions"])
            if control in {"unclassified_note", "unclassified_scope"}:
                assert len(case["unresolved_note_links"]) == 1
                link, = case["unresolved_note_links"]
                assert entries[link["id"]]["text"].startswith("18. Revenue Reconciliation")
