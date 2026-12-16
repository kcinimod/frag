"""Synthetic model replies exercise fiscal-quarter intent and issuer selection."""

import json
from pathlib import Path
from time import perf_counter
from typing import Any

import pytest

from frag.collection import CollectionIndex, ask_collection
from frag.growth import METRIC
from frag.revenue_intent import ClarificationTurn, interpret_question, replay_question
from frag.store import SourceStore
from frag.trace import QuestionTrace
from test_question_intent import retained_reply


def structured_reply(
    issuer: str | None, years: list[int], *, period: dict[str, Any] | None = None,
    mentions: list[tuple[str, str]] | None = None, operation: str = "lookup", clarification: str | None = None,
) -> str:
    fields = json.loads(retained_reply(operation, years, issuer, clarification=clarification))
    if mentions is None:
        mentions = [(issuer, "requested")] if issuer else []
    fields["issuer_mentions"] = [{"text": name, "role": role} for name, role in mentions]
    fields["period"] = period
    return json.dumps(fields)


def quarter(quarter_text: str = "Q2", year_text: str = "FY2024", number: int = 2) -> dict[str, Any]:
    return {"type": "quarter", "quarter": number, "quarter_text": quarter_text, "year_text": year_text}


@pytest.mark.parametrize("question,evidence", [
    ("NVIDIA Q2 FY2024 revenue", quarter()),
    ("NVIDIA revenue for the second quarter of FY24", quarter("second quarter", "FY24")),
    ("NVIDIA revenue in the second fiscal quarter of FY2024", quarter("second fiscal quarter")),
    ("NVIDIA 2nd fiscal quarter revenue FY2024", quarter("2nd fiscal quarter")),
])
def test_quarter_is_grounded_and_replays(question: str, evidence: dict[str, Any]) -> None:
    intent = interpret_question(
        question, lambda _: structured_reply("NVIDIA", [2024], period=evidence), filing_scope=False,
    )
    assert intent.issuer == "NVIDIA"
    assert intent.request == {
        "operation": "lookup", "metric": METRIC, "period_type": "quarter", "fiscal_year": 2024, "fiscal_quarter": 2,
    }
    assert replay_question(question, json.loads(json.dumps(intent.receipt)), filing_scope=False) == intent


@pytest.mark.parametrize("question,reply,reason", [
    ("NVIDIA quarterly revenue FY2024", structured_reply("NVIDIA", [2024], period=quarter()), "quarter"),
    ("NVIDIA Q2 revenue", structured_reply("NVIDIA", [2024], period=quarter()), "year"),
    ("NVIDIA Q2 or Q3 FY2024 revenue", structured_reply("NVIDIA", [2024], period=quarter()), "quarter"),
    ("NVIDIA Q2 FY2024 or FY2025 revenue", structured_reply("NVIDIA", [2024], period=quarter()), "year"),
    ("NVIDIA Q1 FY2024 revenue", structured_reply("NVIDIA", [2024], period=quarter()), "quarter"),
    ("NVIDIA Q2 FY2024 revenue", structured_reply("NVIDIA", [2024], period=quarter(number=3)), "quarter"),
    ("NVIDIA Q5 FY2024 revenue", structured_reply("NVIDIA", [2024], period=quarter("Q5", number=5)), None),
    ("NVIDIA Q2 FY2024 revenue", retained_reply("lookup", [2024], "NVIDIA"), "quarter"),
    ("NVIDIA Q2 FY2023 to FY2024 revenue growth", structured_reply("NVIDIA", [2023, 2024], operation="growth"),
     "unsupported"),
])
def test_missing_ambiguous_and_unsupported_quarter_intent(question: str, reply: str, reason: str | None) -> None:
    result = interpret_question(question, lambda _: reply, filing_scope=False)
    assert result.request is None and result.clarification == reason
    assert result.outcome is not None and result.outcome["status"] == ("clarify" if reason else "invalid_plan")


@pytest.mark.parametrize("question,reply,context,evidence", [
    ("NVIDIA Q2 or Q3 FY2024 revenue", "Q2", "quarter", quarter()),
    ("NVIDIA second-quarter revenue", "FY2024", "year", quarter("second-quarter")),
])
def test_follow_up_retains_original_period_fields(
    question: str, reply: str, context: str, evidence: dict[str, Any],
) -> None:
    intent = interpret_question(
        reply, lambda _: structured_reply("NVIDIA", [2024], period=evidence), filing_scope=False,
        clarification_context=[{"question": question, "reason": context}],
    )
    assert intent.issuer == "NVIDIA"
    assert intent.request is not None and intent.request["fiscal_year"] == 2024
    assert intent.request["fiscal_quarter"] == 2


@pytest.mark.parametrize("connector", ["and", "or"])
def test_cold_issuer_choice_overrides_a_single_issuer_reply(connector: str) -> None:
    question = f"NVIDIA {connector} AMD FY2024 revenue"
    result = interpret_question(
        question, lambda _: retained_reply("lookup", [2024], "NVIDIA"), filing_scope=False,
    )
    assert result.outcome == {
        "status": "clarify", "message": "Which company should I look up for FY2024 revenue, NVIDIA or AMD?",
    }
    assert result.request is None and result.clarification == "issuer"
    assert replay_question(question, result.receipt, filing_scope=False) == result
    context: list[ClarificationTurn] = [{"question": question, "reason": "issuer"}]
    follow_up = interpret_question(
        "AMD", lambda _: retained_reply("lookup", [2024], "AMD"), filing_scope=False, clarification_context=context,
    )
    assert follow_up.issuer == "AMD"
    assert follow_up.request == {"operation": "lookup", "metric": METRIC, "fiscal_year": 2024}


def test_lowercase_cold_issuer_choice_keeps_year_across_follow_up() -> None:
    question = "nvidia and amd fy2024 revenue"
    result = interpret_question(question, lambda _: retained_reply("lookup", [2024], "nvidia"), filing_scope=False)
    assert result.outcome == {
        "status": "clarify", "message": "Which company should I look up for FY2024 revenue, nvidia or amd?",
    }
    follow_up = interpret_question(
        "amd", lambda _: structured_reply("amd", [2024], mentions=[("nvidia", "context"), ("amd", "requested")]),
        filing_scope=False, clarification_context=[{"question": question, "reason": "issuer"}],
    )
    assert follow_up.issuer == "amd"
    assert follow_up.request == {"operation": "lookup", "metric": METRIC, "fiscal_year": 2024}


@pytest.mark.parametrize("role,expected", [("context", None), ("uncertain", "issuer"), ("requested", "issuer")])
def test_context_roles_are_grounded_and_omitted_names_are_corroborated(role: str, expected: str | None) -> None:
    question = "With AMD in mind, what was NVIDIA FY2024 revenue?"
    aliases = {"1045810": {"NVIDIA", "NVDA"}, "2488": {"AMD", "Advanced Micro Devices"}}
    result = interpret_question(
        question, lambda _: structured_reply("NVIDIA", [2024], mentions=[("AMD", role), ("NVIDIA", "requested")]),
        filing_scope=False, issuer_aliases=aliases,
    )
    assert result.clarification == expected
    assert replay_question(question, result.receipt, filing_scope=False) == result
    omitted = interpret_question(
        question, lambda _: structured_reply("NVIDIA", [2024]), filing_scope=False, issuer_aliases=aliases,
    )
    assert omitted.clarification == "issuer"


def test_contextual_pair_can_mention_requested_company_in_background() -> None:
    question = "The NVIDIA and AMD partnership prompted this question. What was NVIDIA FY2024 revenue?"
    result = interpret_question(
        question, lambda _: structured_reply("NVIDIA", [2024], mentions=[("AMD", "context"), ("NVIDIA", "requested")]),
        filing_scope=False,
    )
    assert result.issuer == "NVIDIA"
    assert result.request == {"operation": "lookup", "metric": METRIC, "fiscal_year": 2024}


def test_saved_aliases_group_symbols_and_names_but_preserve_issuer_ambiguity() -> None:
    aliases = {"1045810": {"NVIDIA", "NVDA"}}
    result = interpret_question(
        "What was NVIDIA (NVDA) revenue in FY2024?",
        lambda _: structured_reply("NVIDIA", [2024], mentions=[("NVDA", "requested"), ("NVIDIA", "requested")]),
        filing_scope=False, issuer_aliases=aliases,
    )
    assert result.issuer == "NVIDIA" and result.request is not None
    ambiguous = interpret_question(
        "What was Example revenue in FY2024?", lambda _: retained_reply("lookup", [2024], "Example"),
        filing_scope=False, issuer_aliases={"1": ["Example"], "2": ["Example"]},
    )
    assert ambiguous.clarification == "issuer"
    assert ambiguous.outcome is not None and "ticker or SEC CIK" in ambiguous.outcome["message"]


def test_issuer_choice_skips_filing_acquisition_on_collection_route(tmp_path: Path) -> None:
    def acquire(*_: Any) -> dict[str, Any]:
        pytest.fail("Issuer-choice clarification reached filing acquisition")

    collection = CollectionIndex.build(SourceStore(tmp_path / "store"))
    question = "NVIDIA and AMD FY2024 revenue"
    events: list[dict[str, Any]] = []
    trace = QuestionTrace(events.append, perf_counter, question=question, scope="collection", mode="one-pass")
    result = ask_collection(
        collection, question, intent_model=lambda _: retained_reply("lookup", [2024], "NVIDIA"),
        acquire=acquire, trace=trace,
    )
    assert result["status"] == "clarify"
    assert result["message"] == "Which company should I look up for FY2024 revenue, NVIDIA or AMD?"
    stages = [event["stage"]["kind"] for event in events if event["type"] == "stage-start"]
    assert "resolve_request" in stages and "acquire_filing" not in stages
