"""Recorded synthetic replies exercise question validation separately from evidence."""

import gzip
import json
from pathlib import Path
from typing import Any

import pytest

from frag import cli, local_model
from frag.collection import CollectionIndex, ask_collection, replay_collection
from frag.local_model import InvalidModelResponse, ModelUnavailable
from frag.lookup import METRIC
from frag.revenue_intent import ClarificationTurn, interpret_question, replay_question
from frag.store import SourceStore
from frag.web import create_app
from test_verification_workflow import ARCHIVE


def retained_reply(
    operation: str, years: list[int], issuer: str | None = None,
    equal_length: bool = False, clarification: str | None = None,
) -> str:
    return json.dumps({
        "operation": operation, "years": years, "issuer": issuer,
        "equal_length": equal_length, "clarification": clarification,
    })


def test_annual_intent_prompt_preserves_prior_question_receipts() -> None:
    question = "What was Lyft's FY2024 reported consolidated revenue?"
    reply = retained_reply("lookup", [2024], "Lyft")
    current = interpret_question(question, lambda _: reply, filing_scope=False)
    assert current.request == {"operation": "lookup", "metric": METRIC, "fiscal_year": 2024}
    saved = json.loads(json.dumps(current.receipt))
    saved["version"] = "revenue-question-v2"
    prompt = saved["request"]["messages"][0]["content"]
    saved["request"]["messages"][0]["content"] = prompt.replace(
        "For a revenue lookup, copy the explicit fiscal year into years. A year such as FY2024 specifies "
        "the annual period by itself. Return period null unless the user actually names a quarter. ",
        "lookup uses one fiscal year and may specify one fiscal quarter. For an annual lookup, period is null. ",
    )
    assert replay_question(question, saved, filing_scope=False).request == current.request


@pytest.mark.parametrize("context,reply,model_reply,expected_year,reason", [
    ([{"question": "What was FY2023 revenue?", "reason": "issuer"}], "NVIDIA",
     retained_reply("lookup", [2023], "NVIDIA"), 2023, None),
    ([{"question": "NVIDIA FY2022 or FY2023 revenue?", "reason": "year"}], "2023",
     retained_reply("lookup", [2023], "NVIDIA"), 2023, None),
    ([{"question": "NVIDIA FY2022 or FY2023 revenue?", "reason": "year"}], "2023",
     retained_reply("lookup", [2022], "NVIDIA"), None, "year"),
    ([{"question": "NVIDIA or Microsoft FY2023 revenue?", "reason": "issuer"}], "NVIDIA",
     retained_reply("lookup", [2023], "Microsoft"), None, "issuer"),
    ([{"question": "What was annual revenue?", "reason": "issuer"}, {"question": "NVIDIA", "reason": "year"}],
     "FY2023", retained_reply("lookup", [2023], "NVIDIA"), 2023, None),
])
def test_clarification_uses_only_pending_turns_and_replays(
    context: list[ClarificationTurn], reply: str, model_reply: str, expected_year: int | None, reason: str | None,
) -> None:
    def model(payload: dict[str, Any]) -> str:
        assert [item["content"] for item in payload["messages"] if item["role"] == "user"] == [
            *(item["question"] for item in context), reply,
        ]
        return model_reply

    resolved = interpret_question(reply, model, filing_scope=False, clarification_context=context)
    if expected_year is not None:
        assert resolved.request is not None and resolved.request["fiscal_year"] == expected_year
    else:
        assert resolved.request is None and resolved.clarification == reason
    assert replay_question(reply, resolved.receipt, filing_scope=False) == resolved


def test_operation_clarification_uses_the_original_issuer_and_fiscal_year_pair() -> None:
    reply = "Percentage growth, please."
    result = interpret_question(
        reply, lambda _: retained_reply("growth", [2023, 2022], "NVIDIA"), filing_scope=False,
        clarification_context=[{
            "question": "What changed for NVIDIA revenue between FY2022 and FY2023?",
            "reason": "operation",
        }],
    )
    assert result.issuer == "NVIDIA"
    assert result.request == {"operation": "growth", "metric": METRIC, "prior_year": 2022, "current_year": 2023}
    assert replay_question(reply, result.receipt, filing_scope=False) == result


@pytest.mark.parametrize("wording,reply,expected,issuer", [
    ("NVIDIA FY2023 revenue", retained_reply("lookup", [2023], "NVIDIA"),
     {"operation": "lookup", "fiscal_year": 2023}, "NVIDIA"),
    ("How much total revenue did NVDA report for its fiscal 2023?",
     retained_reply("lookup", [2023], "NVDA"), {"operation": "lookup", "fiscal_year": 2023}, "NVDA"),
    ("CIK 2020 FY2020 revenue", retained_reply("lookup", [2020], "2020"),
     {"operation": "lookup", "fiscal_year": 2020}, "2020"),
    ("While checking the annual filing, " + "please use the reported consolidated basis. " * 10
     + "What was NVIDIA's revenue in FY23?",
     retained_reply("lookup", [2023], "NVIDIA"), {"operation": "lookup", "fiscal_year": 2023}, "NVIDIA"),
    ("For Microsoft, in FY2023 how much faster was revenue than in FY2022, comparing only if the years "
     "contain the same number of weeks?", retained_reply("growth", [2023, 2022], "Microsoft", True),
     {"operation": "growth", "prior_year": 2022, "current_year": 2023, "equal_length": True}, "Microsoft"),
])
def test_structured_intent_and_offline_replay(
    wording: str, reply: str, expected: dict[str, Any], issuer: str,
) -> None:
    captured: list[dict[str, Any]] = []

    def model(payload: dict[str, Any]) -> str:
        captured.append(payload)
        return reply

    intent = interpret_question(wording, model, filing_scope=False)
    assert intent.request == expected | {"metric": METRIC}
    assert intent.issuer == issuer and intent.outcome is None
    assert captured[0]["messages"][1]["content"] == wording
    assert intent.receipt["reply"] == reply
    assert replay_question(wording, intent.receipt, filing_scope=False) == intent


def test_configured_question_endpoint_is_recorded_and_replays_without_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FRAG_QUESTION_MODEL_ALIAS", "local-intent")
    monkeypatch.setenv("FRAG_QUESTION_MODEL_PORT", "18089")

    def reply(payload: dict[str, Any], *, expected_model: str, port: int) -> str:
        assert payload["model"] == expected_model == "local-intent"
        assert port == 18089
        return retained_reply("lookup", [2023], "NVIDIA")

    monkeypatch.setattr(local_model, "propose_lookup", reply)
    question = "NVIDIA FY2023 revenue"
    interpretation = interpret_question(question, local_model.propose_question, filing_scope=False)
    monkeypatch.delenv("FRAG_QUESTION_MODEL_ALIAS")
    monkeypatch.delenv("FRAG_QUESTION_MODEL_PORT")
    assert interpretation.receipt["request"]["model"] == "local-intent"
    assert replay_question(question, interpretation.receipt, filing_scope=False) == interpretation


@pytest.mark.parametrize("wording,reply,expected", [
    ("NVIDIA revenue", retained_reply("lookup", [2023], "NVIDIA"), "clarify"),
    ("NVIDIA FY2024 revenue", retained_reply("lookup", [2023], "NVIDIA"), "clarify"),
    ("How much did NVIDIA revenue grow between FY2022 and FY2023?",
     retained_reply("lookup", [2023], "NVIDIA"), "clarify"),
    ("Revenue for FY2023", retained_reply("lookup", [2023]), "clarify"),
    ("What was revenue in fiscal year 2020?", retained_reply("lookup", [2020], "2020"), "clarify"),
    ("CIK 2020 revenue", retained_reply("lookup", [2020], "2020"), "clarify"),
    ("How much did NVIDIA's revenue change?",
     retained_reply("clarify", [], clarification="operation"), "clarify"),
    ("What was NVIDIA's FY2022 or FY2023 revenue?",
     retained_reply("clarify", [], clarification="year"), "clarify"),
    ("How much was NVIDIA's revenue in FY2023?", retained_reply("lookup", [2023], "Microsoft"), "invalid_plan"),
    ("NVIDIA FY2023 revenue", "{}", "invalid_plan"),
])
def test_no_lookup_with_unresolved_or_invalid_intent(
    tmp_path: Path, wording: str, reply: str, expected: str,
) -> None:
    def never_download(*args: Any) -> dict[str, Any]:
        pytest.fail("Unvalidated intent reached filing acquisition")

    store = SourceStore(tmp_path)
    record: dict[str, Any] = {}
    response = ask_collection(CollectionIndex.build(store), wording, intent_model=lambda _: reply,
                              acquire=never_download, record=record)
    assert response["status"] == expected
    assert response["request"] is None
    assert replay_collection(store, record) == response


@pytest.mark.parametrize("error,status", [
    (ModelUnavailable(), "model_unavailable"),
    (TimeoutError(), "model_timeout"),
    (InvalidModelResponse(), "invalid_plan"),
])
def test_question_transport_failures_are_distinct_and_replayable(error: Exception, status: str) -> None:
    def failing_model(_: dict[str, Any]) -> str:
        raise error

    wording = "NVIDIA FY2023 revenue"
    intent = interpret_question(wording, failing_model, filing_scope=False)
    assert intent.outcome is not None and intent.outcome["status"] == status
    assert replay_question(wording, intent.receipt, filing_scope=False) == intent


def test_runtime_context_limit_has_explicit_outcome() -> None:
    wording = "NVIDIA FY2023 revenue " + ("請" * 4096)

    def unused(_: dict[str, Any]) -> str:
        pytest.fail("Question exceeds the model context budget")

    intent = interpret_question(wording, unused, filing_scope=False)
    assert intent.outcome is not None and intent.outcome["status"] == "question_too_long"
    assert intent.receipt["request"] is None


@pytest.mark.parametrize("issuer,status", [(None, "answered"), ("MSFT", "answered"), ("NVIDIA", "clarify")])
def test_filing_browser_uses_original_issuer_and_withholds_on_mismatch(
    tmp_path: Path, issuer: str | None, status: str,
) -> None:
    store = SourceStore(tmp_path / "sources")
    source = store.ingest_bytes(gzip.decompress(ARCHIVE.read_bytes()), provenance="local_original")
    fact = next(fact for fact in source["facts"] if fact["reporting_period"]["fiscal_year"] == 2023)

    def planner(_: dict[str, Any]) -> str:
        assert status == "answered"
        return json.dumps({"operation": "lookup", "fact_id": fact["fact_id"]})

    client = create_app(store, tmp_path, planner=planner,
                        intent_model=lambda _: retained_reply("lookup", [2023], issuer)).test_client()
    response = client.post(
        f'/api/sources/{source["source_id"]}/lookup', headers={"X-Frag-Ask": "1"},
        json={"question": f"What did {issuer or 'the company'} report for FY2023 revenue?"},
    ).get_json()
    assert response["status"] == status
    if status == "answered":
        assert response["fact"]["normalized_amount"] == "211915000000"
    else:
        assert "NVIDIA" in response["message"] and "Ask the collection" in response["message"]
        assert "fact" not in response


def test_cli_captures_and_replays_long_new_wording(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    store = SourceStore(tmp_path / "sources")
    source = store.ingest_bytes(gzip.decompress(ARCHIVE.read_bytes()), provenance="local_original")
    fact = next(fact for fact in source["facts"] if fact["reporting_period"]["fiscal_year"] == 2023)
    record = tmp_path / "ask.json"
    wording = "Please review the original annual filing. " * 12 + "What did MSFT report for FY2023 revenue?"
    reply = retained_reply("lookup", [2023], "MSFT")
    monkeypatch.setattr(cli, "propose_lookup", lambda _: json.dumps({
        "operation": "lookup", "fact_id": fact["fact_id"],
    }))
    assert cli.main(["ask", source["source_id"], wording, "--store", str(store.root), "--record", str(record)],
                    intent_model=lambda _: reply) == 0
    response = json.loads(capsys.readouterr().out)
    assert response["status"] == "answered"
    assert json.loads(record.read_bytes())["question_interpretation"]["reply"] == reply
    assert cli.main(["replay-ask", str(record), "--store", str(store.root)]) == 0
    assert json.loads(capsys.readouterr().out) == response
