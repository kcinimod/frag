"""Synthetic controls for scoring semantic statement citations."""

from importlib import import_module
import json
from pathlib import Path

import pytest


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
ORIGINAL = b"""<table>
<caption>Consolidated Statements of Income</caption>
<tr><td>Revenue</td><td>100</td></tr>
<tr><td>Net Income</td><td>20</td><td>Footnote B</td></tr>
<tr><td>Net Income Attributable to Example Company</td><td>18</td></tr>
</table>"""


@pytest.mark.parametrize("variant", [
    "supported", "earnings_uses_revenue", "earnings_uses_footnote", "earnings_misaligned",
    "different_wire_reply", "correction", "different_correction_reply",
])
def test_statement_audit_checks_original_roles_and_captured_claim(
    variant: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.syspath_prepend(str(SCRIPTS))
    scorer = import_module("score_semantic_statement_comparison")
    heading = "Consolidated Statements of Income"
    stage = "statement-review-1"
    request = {"messages": [{"role": "user", "content": json.dumps({
        "headings": {"table-1/heading-1": heading},
        "rows": {
            "table-1/row-1": ["Revenue", "100"],
            "table-1/row-2": ["Net Income", "20", "Footnote B"],
            "table-1/row-3": ["Net Income Attributable to Example Company", "18"],
        },
        "proposed_title": heading,
        "proposed_row": "table-1/row-1",
        "proposed_label": "Revenue",
    })}]}
    reply = json.dumps({"claims": [{
        "heading_id": "table-1/heading-1", "revenue_row_id": "table-1/row-1", "earnings_row_id": "table-1/row-2",
    }]})
    revenue_label = {"table": 1, "row": 1, "cell": 1, "column": 1, "line": 3, "character": 5}
    earnings_label = {"table": 1, "row": 2, "cell": 1, "column": 1, "line": 4, "character": 5}
    earnings = {
        "label": revenue_label if variant == "earnings_uses_revenue" else earnings_label,
        "value_cells": [{"table": 1, "row": 2, "cell": 2, "column": 2, "line": 4, "character": 24}],
    }
    selected = {
        "table": {"table": 1, "line": 1, "character": 1},
        "title": {"line": 2, "character": 1},
        "label": revenue_label,
        "value_cells": [{"table": 1, "row": 1, "cell": 2, "column": 2, "line": 3, "character": 21}],
        "earnings": earnings,
    }
    call = {
        "stage": stage,
        "role": "upstream",
        "status": "complete",
        "request": request | {"model": "synthetic"},
        "reply": {"content": '{"claims":[]}' if variant == "different_wire_reply" else reply},
    }
    reviews = {stage: {"request": request, "reply": reply}}
    calls = [call]
    original = ORIGINAL
    if variant == "earnings_uses_footnote":
        earnings["value_cells"] = [{"table": 1, "row": 2, "cell": 3, "column": 3, "line": 4, "character": 35}]
    if variant == "earnings_misaligned":
        original = ORIGINAL.replace(b"<td>20", b"<td></td><td>20")
        earnings["value_cells"] = [{"table": 1, "row": 2, "cell": 3, "column": 3, "line": 4, "character": 33}]
    if variant in {"correction", "different_correction_reply"}:
        initial_reply = reply.replace("table-1/row-2", "table-1/row-3")
        reviews[stage]["reply"] = initial_reply
        call["reply"] = {"content": initial_reply}
        correction_stage = "statement-earnings-correction-1"
        correction_request = {"messages": [{"role": "system", "content": "Correct the earnings citation."},
                                           *request["messages"]]}
        reviews[correction_stage] = {"request": correction_request, "reply": reply}
        calls.append(call | {
            "stage": correction_stage,
            "request": correction_request | {"model": "synthetic"},
            "reply": {"content": initial_reply if variant == "different_correction_reply" else reply},
        })
    opened = scorer.statement_citations(
        scorer.OriginalEvidence(original),
        scorer.filing_inventory(original).document.visible_tables,
        {"selected": selected, "calls": reviews},
        calls,
    )
    if variant == "earnings_uses_revenue":
        assert "source_error" in opened["earnings_label"]
        assert opened["revenue_label"]["original"] == "Revenue"
    elif variant == "earnings_uses_footnote":
        assert "source_error" in opened["earnings_value_1"]
    elif variant == "earnings_misaligned":
        assert "align" in opened["review"]["source_error"]
    elif variant in {"different_wire_reply", "different_correction_reply"}:
        assert "source_error" in opened["review"]
    else:
        assert {kind: entry["original"] for kind, entry in opened.items()} == {
            "heading": heading, "revenue_label": "Revenue", "earnings_label": "Net Income",
            "revenue_value_1": "100", "earnings_value_1": "20",
        }
