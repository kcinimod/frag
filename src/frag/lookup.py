"""Resolve, validate, execute, and replay filing-scoped revenue questions."""

import json
import re
from collections.abc import Callable
from decimal import Decimal
from time import perf_counter
from typing import Any, Literal, NotRequired, TypedDict, cast
from urllib.parse import quote

from frag import dated_revenue
from frag.citations import (
    FISCAL_CALENDAR_CITATION, has_citable_amount, revenue_cell_citation, statement_period_citation,
)
from frag.filing_claims import unique_json_keys
from frag.growth import METRIC as METRIC
from frag.growth import annual_revenue_facts, assess_growth, calculate_growth, disclosure_citations, observation_gap
from frag.local_model import MODEL_ALIAS, MODEL_SETTINGS, InvalidModelResponse, ModelUnavailable
from frag.revenue_intent import QuestionIntent, filing_issuer_aliases, interpret_question, replay_question
from frag.revenue import PARSER_VERSION as LEGACY_STATEMENT_PARSER
from frag.sec import issuer_name_key
from frag.store import SourceError
from frag.trace import QuestionTrace, result_details

Planner = Callable[[dict[str, Any]], str]
RECORD_VERSION = 1
DATED_GROWTH_RECORD_VERSION = 2
STATEMENT_LOOKUP_RECORD_VERSION = 3
ORIGINAL_GROWTH_RECORD_VERSION = 4
EVIDENCE_GAP_RECORD_VERSION = 5
STATEMENT_GROWTH_RECORD_VERSION = 6
CALENDAR_GAP_RECORD_VERSION = 7
REVENUE = r"(?:(?:annual|reported|consolidated|total) )*revenue"
YEAR = r"(?:fy ?|fiscal year )?([1-9][0-9]{3})"
LOOKUP = re.compile(
    rf"(?:(?:what (?:was|is)|show me|look up) (?:the )?)?"
    rf"(?:{REVENUE} (?:in |for )?{YEAR}|{YEAR} {REVENUE})[?.]?"
)
GROWTH_PHRASE = rf"(?:(?:what (?:was|is)|show me) (?:the )?)?{REVENUE} growth"
GROWTH_SUFFIX = (
    r"(?P<as_reported> as reported)?"
    r"(?:(?P<equal_length> using equal-length fiscal years)?[?.]?"
    r"|[?.] (?P<equal_length_instruction>compare equal-length fiscal periods only)[?.]?)"
)
GROWTH_FROM = re.compile(
    rf"(?:how did {REVENUE} change|{GROWTH_PHRASE}) from {YEAR} to {YEAR}{GROWTH_SUFFIX}"
)
GROWTH_BETWEEN = re.compile(rf"{GROWTH_PHRASE} between {YEAR} and {YEAR}{GROWTH_SUFFIX}")
CLARIFICATION = (
    "Ask for annual reported consolidated revenue for one fiscal year, such as “What was revenue in FY2023?” "
    "For growth, name both fiscal years in order, such as “How did revenue change from FY2022 to FY2023?”"
)
GENERATION_SETTINGS = {"model": MODEL_ALIAS, "temperature": 0, "seed": 42, "cache_prompt": False}
MODEL_FAILURE_MESSAGES = {
    "model_unavailable": "Start the local planner and try again.",
    "model_timeout": "The local planner timed out.",
    "invalid_plan": "The local planner returned an invalid response.",
}
GROWTH_STEPS = (("subtract", 2), ("divide", 2), ("to_percent", 1))


class ResolvedLookup(TypedDict):
    operation: Literal["lookup"]
    metric: str
    fiscal_year: int


class ResolvedGrowth(TypedDict):
    operation: Literal["growth"]
    metric: str
    prior_year: int
    current_year: int
    equal_length: NotRequired[bool]


ResolvedRequest = ResolvedLookup | ResolvedGrowth


def resolve_request(question: str, *, filing_scope: bool = True) -> ResolvedRequest | None:
    if len(question) > 300:
        return None
    normalized = " ".join(question.lower().split())
    match = LOOKUP.fullmatch(normalized)
    if match is not None:
        return {"operation": "lookup", "metric": METRIC, "fiscal_year": int(match[1] or match[2])}
    match = GROWTH_FROM.fullmatch(normalized) or GROWTH_BETWEEN.fullmatch(normalized)
    if not match:
        return None
    instruction = match["equal_length_instruction"]
    if not filing_scope and (match["as_reported"] or instruction):
        return None
    prior, current = int(match[1]), int(match[2])
    if prior >= current:
        return None
    growth: ResolvedGrowth = {"operation": "growth", "metric": METRIC, "prior_year": prior, "current_year": current}
    if match["equal_length"] or instruction:
        growth["equal_length"] = True
    return growth


def _eligible_facts(source: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        fact for fact in annual_revenue_facts(source)
        if fact["status"] == "verified" and has_citable_amount(fact)
    ]


def _facts_for_year(facts: list[dict[str, Any]], year: int) -> list[dict[str, Any]]:
    return [fact for fact in facts if fact["reporting_period"]["fiscal_year"] == year]


def lookup_citation(source: dict[str, Any], year: int, citation_id: str) -> dict[str, Any] | None:
    eligible = _eligible_facts(source)
    if source.get("period_interpretation") or any(fact.get("recognition_coverage")
                                                  for fact in _facts_for_year(source["facts"], year)):
        gap = _lookup_gap(source, eligible, year)
        if gap is not None:
            return next((item for item in gap["citations"] if item["id"] == citation_id), None)
    if citation_id == "statement-periods":
        gap = _lookup_gap(source, eligible, year)
        return gap["citations"][0] if gap and gap["reason"] == "absent" else None
    facts = _facts_for_year(eligible, year)
    if len(facts) != 1:
        return None
    return next((item for item in _lookup_citations(facts[0]) if item["id"] == citation_id), None)


def _lookup_citations(fact: dict[str, Any], *, legacy: bool = False) -> list[dict[str, Any]]:
    naming_sources = list(fact.get("fiscal_year_sources", []))
    for locator in fact.get("corroborating_fiscal_year_sources", []):
        if locator not in naming_sources:
            naming_sources.append(locator)
    include_context = bool(naming_sources) or (fact["parser_version"] == LEGACY_STATEMENT_PARSER and not legacy)
    citations = [revenue_cell_citation(fact, "revenue", include_statement_context=include_context)]
    if include_context or fact["parser_version"] in dated_revenue.FILING_SCOPED_PARSERS:
        citations.extend(disclosure_citations([fact], {}).values())
    year = fact["reporting_period"]["fiscal_year"]
    return citations + _naming_citations([(year, naming_sources)], {year} if fact.get("fiscal_year_inferred") else set())


def _naming_citations(
    year_sources: list[tuple[int | str, list[dict[str, Any]]]], inferred_years: set[int] | None = None,
) -> list[dict[str, Any]]:
    citations: list[dict[str, Any]] = []
    for year, locators in year_sources:
        inferred = int(year) in (inferred_years or ())
        title = (f"Fiscal-year inference evidence for FY{year}" if inferred
                 else f"Issuer naming evidence for FY{year}")
        for locator in locators:
            citations.append({
                "id": f"fiscal-year-name-{len(citations) + 1}", "title": title,
                "locator": locator, **({"context_locators": {}} if "cell" in locator else {}),
                **({"original_element": True} if locator.get("fiscal_year_focus")
                   or (inferred and "start" not in locator and "cell" not in locator) else {}),
            })
    return citations


def _inference_notice(years: set[int]) -> dict[str, str]:
    if not years:
        return {}
    labels = ", ".join(f"FY{year}" for year in sorted(years))
    return {"fiscal_year_inference": f"{labels} inferred from the filing’s annual reporting dates."}


def _rounding_notice(fact: dict[str, Any]) -> dict[str, str]:
    rounded = fact.get("rounded_reconciliation")
    if not rounded:
        return {}
    prefix = "$" if fact["currency"] == "USD" else f'{fact["currency"]} '
    total, precision, difference = (
        f"{prefix}{Decimal(rounded[key]):,}" for key in ("breakdown_sum", "published_precision", "difference")
    )
    if Decimal(rounded["published_precision"]) == 0:
        statement_precision = f'{prefix}{Decimal(rounded["statement_precision"]):,}'
        breakdown = f"The exact breakdown totals {total}. The statement is published at {statement_precision} precision. "
    elif rounded["mixed_precision"]:
        precision_description = f"The figures use different published precisions, with {precision} the coarsest. "
        breakdown = f"The published breakdown totals {total}. {precision_description}"
    else:
        breakdown = f"The breakdown totals {total} at its published {precision} precision. "
    match = (f"The {difference} difference is consistent with rounding." if Decimal(rounded["difference"])
             else "The published sum matches the statement amount.")
    return {"revenue_reconciliation": breakdown + match}


def _evidence(facts: list[dict[str, Any]], year: int) -> list[dict[str, Any]]:
    keys = ("fact_id", "metric", "reporting_period", "normalized_amount", "currency", "scale")
    # Put matching evidence next to the question at the end of the prompt.
    ranked = sorted(facts, key=lambda fact: fact["reporting_period"]["fiscal_year"] == year)
    evidence = [{key: fact[key] for key in keys} for fact in ranked]
    for fact, item in zip(ranked, evidence, strict=True):
        if fact.get("parser_version") in dated_revenue.FILING_SCOPED_PARSERS:
            # Keep the request identical for newly extracted and cached observations.
            item["reporting_period"] = dict(sorted(item["reporting_period"].items()))
    return evidence


def _lookup_payload(year: int, evidence: list[dict[str, Any]]) -> dict[str, Any]:
    reference: dict[str, Any] = {"type": "string"}
    if evidence:
        reference["enum"] = [item["fact_id"] for item in evidence]
    return {
        **GENERATION_SETTINGS,
        "max_tokens": 120,
        "messages": [
            {"role": "system", "content": (
                "Plan a reported consolidated revenue lookup. Find the evidence whose "
                "reporting_period.fiscal_year equals requested_fiscal_year. Copy its exact "
                'fact_id into a JSON object of the form {"operation":"lookup","fact_id":"<ID>"}.'
            )},
            {"role": "user", "content": json.dumps({"evidence": evidence, "requested_fiscal_year": year})},
        ],
        "response_format": {"type": "json_object", "schema": {
            "type": "object",
            "properties": {"operation": {"const": "lookup"}, "fact_id": reference},
            "required": ["operation", "fact_id"],
            "additionalProperties": False,
        }},
    }


def _growth_payload(request: ResolvedGrowth, evidence: list[dict[str, Any]]) -> dict[str, Any]:
    references = [fact["fact_id"] for fact in evidence] + ["subtract", "divide"]
    return {
        **GENERATION_SETTINGS,
        "max_tokens": 320,
        "messages": [
            {"role": "system", "content": (
                "Plan reported consolidated revenue growth. Match each requested fiscal year to "
                "reporting_period.fiscal_year in the evidence. Replace CURRENT and PRIOR with the "
                "corresponding exact fact_id strings. Copy the second input of subtract again as "
                "the second input of divide. The denominator must be the older fiscal year's fact ID. "
                'Use compact JSON with this exact structure: {"operation":"growth","steps":['
                '{"operation":"subtract","inputs":["CURRENT","PRIOR"]},'
                '{"operation":"divide","inputs":["subtract","PRIOR"]},'
                '{"operation":"to_percent","inputs":["divide"]}]}.'
            )},
            {"role": "user", "content": json.dumps({
                "evidence": evidence, "prior_fiscal_year": request["prior_year"],
                "current_fiscal_year": request["current_year"],
            })},
        ],
        "response_format": {"type": "json_object", "schema": {
            "type": "object",
            "properties": {
                "operation": {"const": "growth"},
                "steps": {"type": "array", "minItems": len(GROWTH_STEPS), "maxItems": len(GROWTH_STEPS), "items": {
                    "type": "object",
                    "properties": {
                        "operation": {"enum": [operation for operation, _ in GROWTH_STEPS]},
                        "inputs": {"type": "array", "minItems": 1, "maxItems": 2, "items": {"enum": references}},
                    },
                    "required": ["operation", "inputs"],
                    "additionalProperties": False,
                }},
            },
            "required": ["operation", "steps"],
            "additionalProperties": False,
        }},
    }


def _planner_input(
    source: dict[str, Any], facts: list[dict[str, Any]], request: ResolvedRequest, *, legacy_growth: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if request["operation"] == "lookup":
        year = request["fiscal_year"]
        if source.get("parser_version") in dated_revenue.FILING_SCOPED_PARSERS:
            facts = _facts_for_year(facts, year)
        evidence = _evidence(facts, year)
        return evidence, _lookup_payload(year, evidence)
    if source.get("parser_version") in dated_revenue.FILING_SCOPED_PARSERS and not legacy_growth:
        prior, current = request["prior_year"], request["current_year"]
        pair = [fact for fact in facts if fact["reporting_period"]["fiscal_year"] in (prior, current)]
        # Present the reviewed operands in subtraction order.
        evidence = _evidence(pair, prior)
        for item in evidence:
            item["role"] = "current" if item["reporting_period"]["fiscal_year"] == current else "prior"
        payload = _growth_payload(request, evidence)
        if [item["role"] for item in evidence] == ["current", "prior"]:
            current_id, prior_id = (item["fact_id"] for item in evidence)
            plan = {"operation": "growth", "steps": [
                {"operation": operation, "inputs": inputs}
                for (operation, _), inputs in zip(GROWTH_STEPS, _growth_inputs(current_id, prior_id), strict=True)
            ]}
            payload["messages"][1]["content"] += "\nUse these exact inputs in the growth plan: " + json.dumps(plan)
        return evidence, payload
    evidence = _evidence(facts, request["current_year"])
    return evidence, _growth_payload(request, evidence)


def _parse_plan(proposal: str) -> Any:
    try:
        return json.loads(proposal, object_pairs_hook=unique_json_keys) if len(proposal) <= 4096 else None
    except (ValueError, RecursionError):
        return None


def _execute_lookup(facts: list[dict[str, Any]], year: int, plan: Any, *, legacy: bool) -> dict[str, Any]:
    invalid = {"status": "invalid_plan", "message": f"The plan did not match the verified FY{year} lookup."}
    if (not isinstance(plan, dict) or set(plan) != {"operation", "fact_id"}
            or plan["operation"] != "lookup" or not isinstance(plan["fact_id"], str)):
        return invalid
    expected = _facts_for_year(facts, year)
    if len(expected) != 1:
        return {
            "status": "evidence_unavailable",
            "message": f"The selected filing does not have one eligible verified revenue fact for FY{year}.",
        }
    fact = expected[0]
    if plan["fact_id"] != fact["fact_id"]:
        return invalid
    return {
        "status": "answered",
        "fiscal_year": year,
        "fact": fact,
        "citations": _lookup_citations(fact, legacy=legacy),
        **_inference_notice({year} if fact.get("fiscal_year_inferred") else set()),
        **_rounding_notice(fact),
        "trace": [{
            "operation": "lookup",
            "fact_id": fact["fact_id"],
            "normalized_amount": fact["normalized_amount"],
            "currency": fact["currency"],
        }],
    }


def _execute_growth(
    source: dict[str, Any], facts: list[dict[str, Any]], request: ResolvedGrowth, plan: Any,
    *, legacy_citations: bool,
) -> dict[str, Any]:
    invalid = {"status": "invalid_plan", "message": "The plan did not match the requested revenue growth calculation."}
    if not isinstance(plan, dict) or set(plan) != {"operation", "steps"} or plan["operation"] != "growth":
        return invalid
    steps = plan["steps"]
    if not isinstance(steps, list) or len(steps) != len(GROWTH_STEPS):
        return invalid
    for step, (operation, arity) in zip(steps, GROWTH_STEPS, strict=True):
        if (not isinstance(step, dict) or set(step) != {"operation", "inputs"} or step["operation"] != operation
                or not isinstance(step["inputs"], list) or len(step["inputs"]) != arity
                or any(not isinstance(reference, str) for reference in step["inputs"])):
            return invalid

    prior_year, current_year = request["prior_year"], request["current_year"]
    prior, current = _facts_for_year(facts, prior_year), _facts_for_year(facts, current_year)
    if len(prior) != 1 or len(current) != 1:
        return {
            "status": "evidence_unavailable",
            "message": f"Growth requires one eligible verified revenue fact for each of FY{prior_year} and FY{current_year}.",
        }

    # Bind references to resolved roles before the calculator verifies and uses the pair.
    prior_id, current_id = prior[0]["fact_id"], current[0]["fact_id"]
    if [step["inputs"] for step in steps] != _growth_inputs(current_id, prior_id):
        return invalid
    return {"operation": "growth", **calculate_growth(
        source, prior_year, current_year, equal_length=request.get("equal_length", False),
        include_statement_context=not legacy_citations,
    )}


def _growth_inputs(current: str, prior: str) -> list[list[str]]:
    return [[current, prior], ["subtract", prior], ["divide"]]


def _execute(
    source: dict[str, Any], facts: list[dict[str, Any]], request: ResolvedRequest, proposal: str,
    *, legacy_citations: bool = False,
) -> dict[str, Any]:
    plan = _parse_plan(proposal)
    if request["operation"] == "lookup":
        return _execute_lookup(facts, request["fiscal_year"], plan, legacy=legacy_citations)
    return _execute_growth(source, facts, request, plan, legacy_citations=legacy_citations)


def _identity(source: dict[str, Any]) -> dict[str, Any]:
    return {key: source.get(key) for key in ("source_id", "source_hash", "parser_version", "evidence_version")}


def _record_version(source: dict[str, Any], request: ResolvedRequest) -> int:
    if source.get("parser_version") == LEGACY_STATEMENT_PARSER:
        return STATEMENT_LOOKUP_RECORD_VERSION if request["operation"] == "lookup" else STATEMENT_GROWTH_RECORD_VERSION
    if request["operation"] == "growth" and source.get("parser_version") in dated_revenue.FILING_SCOPED_PARSERS:
        if source.get("parser_version") in dated_revenue.ORIGINAL_EVIDENCE_PARSERS:
            return ORIGINAL_GROWTH_RECORD_VERSION
        return DATED_GROWTH_RECORD_VERSION
    return RECORD_VERSION


def _legacy_dated_lookup_gap(
    source: dict[str, Any], facts: list[dict[str, Any]], request: ResolvedRequest,
) -> dict[str, Any] | None:
    if request["operation"] != "lookup" or source.get("parser_version") not in dated_revenue.FILING_SCOPED_PARSERS:
        return None
    year = request["fiscal_year"]
    if len(_facts_for_year(facts, year)) == 1:
        return None
    reasons = [item["message"] for item in source["diagnostics"] if item.get("fiscal_year", year) == year]
    for fact in _facts_for_year(source["facts"], year):
        reasons.extend(fact["unresolved_requirements"])
    if not reasons:
        reasons.append("No unique annual revenue observation was found for the requested fiscal year.")
    return {"status": "evidence_unavailable", "message": f"FY{year} revenue evidence gap. " + " ".join(reasons)}


def _lookup_gap(source: dict[str, Any], eligible: list[dict[str, Any]], year: int) -> dict[str, Any] | None:
    if len(_facts_for_year(eligible, year)) == 1:
        return None
    candidates = _facts_for_year(annual_revenue_facts(source), year)
    reason, message = observation_gap(source, year, candidates)
    if len(candidates) == 1:
        for field in ("inline_xbrl_gap", "fiscal_calendar_gap", "applicable_notes_gap"):
            if detail := candidates[0].get(field):
                message = f"{message} {detail}"
    gap: dict[str, Any] = {
        "status": "evidence_unavailable", "fiscal_year": year, "reason": reason, "message": message,
        "citations": [statement_period_citation(source)] if reason == "absent" else [],
    }
    if len(candidates) == 1 and candidates[0].get("recognition_coverage"):
        gap["citations"] = _lookup_citations(candidates[0])
        if review_stop := candidates[0]["recognition_coverage"].get("review_stop"):
            gap["recognition_review_stop"] = review_stop
    if interpretation := source.get("period_interpretation"):
        observations = interpretation["dated_observations"]
        inferred_years = {item["fiscal_year"] for item in observations
                          if item.get("fiscal_year_inferred") and "fiscal_year" in item}
        gap.update(_inference_notice(inferred_years if reason == "absent" else inferred_years & {year}))
        gap["dated_observations"] = observations
        if candidates:
            gap["citations"] = _lookup_citations(candidates[0]) if len(candidates) == 1 else []
            if len(candidates) == 1:
                gap.update(_rounding_notice(candidates[0]))
        elif reason == "absent":
            gap["citations"].extend(_naming_citations(
                sorted(source["statement_periods"].get("fiscal_year_sources", {}).items()), inferred_years,
            ))
        elif not any(item.get("fiscal_year") == year for item in observations):
            gap["message"] = message + " The filing evidence did not establish a unique fiscal-year name for this lookup."
        if not gap["citations"]:
            gap["citations"] = [{
                "id": f"dated-revenue-{index}", "title": f'Revenue cell for interval ending {item["end"]}',
                "locator": item["value"], "context_locators": {
                    **({f"annual_header_{number}": locator
                        for number, locator in enumerate(item["annual_sources"], 1)}
                       if (interpretation.get("interval_header_chains")
                           or interpretation.get("recover_fiscal_year_names")) else {}),
                    **{f"fiscal_calendar_{number}": locator
                       for number, locator in enumerate(item.get("calendar_sources", []), 1)},
                    "inline_context": item["inline_context"],
                },
            } for index, item in enumerate(observations, 1)]
            if interpretation.get("recover_fiscal_year_names"):
                gap["citations"].extend(_naming_citations([
                    (claim["fiscal_year"], claim["sources"]) for item in observations
                    for claim in item["fiscal_year_claims"] if item.get("fiscal_year") == claim["fiscal_year"]
                ], inferred_years))
    return gap


def filing_lookup_gap(source: dict[str, Any], year: int) -> dict[str, Any] | None:
    return _lookup_gap(source, _eligible_facts(source), year)


def _question_gap(
    source: dict[str, Any], facts: list[dict[str, Any]], request: ResolvedRequest,
    *, legacy: bool = False,
) -> dict[str, Any] | None:
    if request["operation"] == "lookup":
        if legacy:
            return _legacy_dated_lookup_gap(source, facts, request)
        return _lookup_gap(source, facts, request["fiscal_year"])
    growth = assess_growth(source, request["prior_year"], request["current_year"],
                           equal_length=request.get("equal_length", False), legacy_gaps=legacy)
    if growth["status"] == "unavailable":
        return {"operation": "growth", **growth}
    return None


def _fact_details(fact: dict[str, Any]) -> dict[str, Any]:
    fields = ("fact_id", "source_id", "status", "raw_amount", "normalized_amount", "currency", "scale", "scope",
              "basis", "unresolved_requirements")
    locator = fact["locators"].get("value")
    return {
        **{key: fact[key] for key in fields if key in fact},
        "reporting_period": {key: fact["reporting_period"].get(key) for key in ("kind", "fiscal_year", "start", "end")},
        "value_locator": ({key: value for key, value in locator.items()
                           if key in ("table", "row", "cell", "element", "start", "end")} if locator else None),
        "applicable_notes": [{key: note[key] for key in ("id", "title", "interpretation") if key in note}
                             for note in fact.get("applicable_notes", [])],
    }


def _proposed_plan_details(proposal: str) -> dict[str, Any]:
    plan = _parse_plan(proposal)
    if not isinstance(plan, dict):
        return {"proposal_status": "not_a_plan_object"}
    def show(value: object) -> object:
        return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,160}", value) else "Unrecognized value"

    details: dict[str, Any] = {}
    if "operation" in plan:
        details["operation"] = show(plan["operation"])
    if "fact_id" in plan:
        details["fact_id"] = show(plan["fact_id"])
    if isinstance(steps := plan.get("steps"), list):
        details["steps"] = [{
            "operation": show(step.get("operation")),
            "inputs": [show(value) for value in step["inputs"]]
            if isinstance(step.get("inputs"), list) else None,
        } if isinstance(step, dict) else {"invalid_step": True} for step in steps]
    return {"proposal": details, **({"omitted_fields": True} if plan != details else {})}


def _filing_intent_outcome(intent: QuestionIntent, original: bytes | None) -> dict[str, str] | None:
    if intent.outcome is not None:
        return intent.outcome
    if intent.issuer is None or (original is not None and issuer_name_key(intent.issuer) in filing_issuer_aliases(original)):
        return None
    return {
        "status": "clarify",
        "message": (f"The selected filing could not be matched to {intent.issuer}. Ask about the selected "
                    f"issuer or use Ask the collection to look up {intent.issuer}."),
    }


def ask_revenue(
    source: dict[str, Any], question: str, planner: Planner, *, record: dict[str, Any] | None = None,
    trace: QuestionTrace | None = None,
    intent_model: Planner | None = None, original: bytes | None = None,
) -> dict[str, Any]:
    start = perf_counter()
    resolution_stage = trace.start("resolve_request", {"question": question}) if trace else ""
    if intent_model is None:
        request = resolve_request(question)
    else:
        intent = interpret_question(question, intent_model, filing_scope=True)
        if record is not None:
            record["question_interpretation"] = intent.receipt
        if interpretation_outcome := _filing_intent_outcome(intent, original):
            identity = _identity(source)
            response = {**identity, **interpretation_outcome}
            if record is not None:
                record.update(question=question, source=identity, result=response)
            if trace is not None:
                trace.finish(resolution_stage, interpretation_outcome,
                             failed=interpretation_outcome["status"] != "clarify")
                for kind in ("retrieve_evidence", "check_evidence", "propose_plan", "validate_execute"):
                    trace.skip(kind, interpretation_outcome["message"])
            return response
        request = cast(ResolvedRequest, intent.request)
    if request is None:
        if trace is not None:
            trace.finish(resolution_stage, {"status": "clarify", "message": CLARIFICATION})
            for kind in ("retrieve_evidence", "check_evidence", "propose_plan", "validate_execute"):
                trace.skip(kind, "The question requires clarification.")
        if record is not None:
            raise SourceError("Validation runs require a supported annual revenue lookup or growth question.")
        return {"status": "clarify", "message": CLARIFICATION}
    if trace is not None:
        trace.finish(resolution_stage, {"request": request})

    retrieval_stage = trace.start("retrieve_evidence", {"request": request}) if trace else ""
    facts = _eligible_facts(source)
    evidence, payload = _planner_input(source, facts, request)
    selected: list[dict[str, Any]] = []
    selected_ids: list[str] = []
    check_stage = ""
    if trace is not None:
        roles = ({request["fiscal_year"]: "requested"} if request["operation"] == "lookup"
                 else {request["prior_year"]: "prior", request["current_year"]: "current"})
        selected = [{"role": roles[year], **_fact_details(fact)} for fact in annual_revenue_facts(source)
                    if (year := fact["reporting_period"]["fiscal_year"]) in roles]
        for item in selected:
            year = item["reporting_period"]["fiscal_year"]
            if (item["status"] == "verified" and
                    (citation := lookup_citation(source, year, "revenue")) is not None):
                source_id = quote(source["source_id"], safe=":")
                item["citation"] = {"title": citation["title"],
                                    "href": f"/api/sources/{source_id}/lookup/citations/{year}/revenue"}
        selected_ids = [item["fact_id"] for item in selected]
        trace.finish(retrieval_stage, {
            "matching_observations": selected, "verification_origin": "preserved evidence",
            "planner_context": evidence,
        }, evidence_refs=selected_ids)
        check_stage = trace.start("check_evidence", {"request": request, "operands": selected},
                                  evidence_refs=selected_ids)
    proposal = None
    model_ms = None
    execution_start: float | None = perf_counter()
    outcome = _question_gap(source, facts, request)
    if trace is not None:
        if outcome is None:
            checked = {"status": "ready", "check": "comparison compatibility" if request["operation"] == "growth"
                       else "unique verified revenue with a citable amount"}
            references = selected_ids
        else:
            checked, references = result_details(outcome)
        trace.finish(check_stage, {"verification_origin": "checks performed during this run", **checked},
                     evidence_refs=references)
        if outcome is not None:
            trace.skip("propose_plan", "The available evidence does not support the requested answer.")
            trace.skip("validate_execute", "The evidence check stopped the question before planning.")
    if outcome is None:
        version = _record_version(source, request)
    elif any(citation["id"] == FISCAL_CALENDAR_CITATION for citation in outcome["citations"]):
        version = CALENDAR_GAP_RECORD_VERSION
    else:
        version = EVIDENCE_GAP_RECORD_VERSION
    if outcome is None:
        execution_start = None
        model_start = perf_counter()
        planner_stage = trace.start("propose_plan", {"model": payload["model"], "request": payload},
                                    evidence_refs=(item["fact_id"] for item in evidence)) if trace else ""
        try:
            proposal = planner(payload)
        except ModelUnavailable:
            outcome = {"status": "model_unavailable", "message": MODEL_FAILURE_MESSAGES["model_unavailable"]}
        except TimeoutError:
            outcome = {"status": "model_timeout", "message": MODEL_FAILURE_MESSAGES["model_timeout"]}
        except InvalidModelResponse:
            outcome = {"status": "invalid_plan", "message": MODEL_FAILURE_MESSAGES["invalid_plan"]}
        else:
            execution_start = perf_counter()
            execution_stage = ""
            if trace is not None:
                proposed = _proposed_plan_details(proposal)
                trace.finish(planner_stage, proposed)
                execution_stage = trace.start("validate_execute", {
                    "request": request, "operands": selected, **proposed,
                }, evidence_refs=selected_ids)
            outcome = _execute(source, facts, request, proposal)
            if trace is not None:
                executed, references = result_details(outcome)
                calculation = [{key: step[key] for key in ("operation", "inputs", "result", "fact_id",
                                                           "normalized_amount", "currency") if key in step}
                               for step in outcome.get("trace", [])]
                trace.finish(execution_stage, {**executed, "calculation": calculation}, evidence_refs=references,
                             failed=outcome["status"] == "invalid_plan")
        if trace is not None and execution_start is None:
            failure, _ = result_details(outcome)
            trace.finish(planner_stage, failure, failed=True)
            trace.skip("validate_execute", "The local planner did not return a usable plan.")
        model_ms = round(((execution_start or perf_counter()) - model_start) * 1000, 3)
    end = perf_counter()
    result = {**_identity(source), **outcome}
    if record is not None:
        record.update({
            "version": version,
            "question": question,
            "resolved_request": request,
            "source": _identity(source),
            "evidence": evidence,
            "model_settings": {"expected_server_configuration": MODEL_SETTINGS},
            "model_request": payload if model_ms is not None else None,
            "proposed_plan": proposal,
            "validation_status": outcome["status"],
            "result": result,
            "timings_ms": {
                "model": model_ms,
                "validation_and_execution": round((end - execution_start) * 1000, 3)
                if execution_start is not None else None,
                "total": round((end - start) * 1000, 3),
            },
        })
    return result


def _matches_legacy_dated_payload(saved: dict[str, Any], expected: dict[str, Any]) -> bool:
    try:
        messages = saved["messages"]
        user_message = messages[1]
        content = expected["messages"][1]["content"]
        if json.loads(user_message["content"], object_pairs_hook=unique_json_keys) != json.loads(content):
            return False
        normalized = [*messages[:1], user_message | {"content": content}, *messages[2:]]
    except (ValueError, TypeError, KeyError, IndexError, RecursionError):
        return False
    return saved | {"messages": normalized} == expected


def replay_revenue(
    source: dict[str, Any], record: dict[str, Any], *, original: bytes | None = None,
) -> dict[str, Any]:
    question, proposal = record.get("question"), record.get("proposed_plan")
    if not isinstance(question, str):
        raise SourceError("The validation record must contain a supported saved question.")
    request: ResolvedRequest | None
    if "question_interpretation" in record:
        try:
            intent = replay_question(question, record["question_interpretation"], filing_scope=True)
        except ValueError as exc:
            raise SourceError(str(exc)) from exc
        if interpretation_outcome := _filing_intent_outcome(intent, original):
            identity = _identity(source)
            response = {**identity, **interpretation_outcome}
            if record != {"question": question, "source": identity, "result": response,
                          "question_interpretation": intent.receipt}:
                raise SourceError("The saved filing question does not match the replayed interpretation.")
            return response
        request = cast(ResolvedRequest, intent.request)
    else:
        request = resolve_request(question)
    if request is None or record.get("resolved_request") != request:
        raise SourceError("The saved request does not match its question.")
    version = record.get("version")
    expected_version = _record_version(source, request)
    old_original_growth = (version == DATED_GROWTH_RECORD_VERSION
                           and expected_version == ORIGINAL_GROWTH_RECORD_VERSION)
    gap_versions = (EVIDENCE_GAP_RECORD_VERSION, CALENDAR_GAP_RECORD_VERSION)
    if version not in (RECORD_VERSION, expected_version, *gap_versions) and not old_original_growth:
        raise SourceError("The validation record must contain a supported saved question.")
    if old_original_growth:
        source = source | {"comparison": dated_revenue.legacy_comparison()}
    legacy_growth = version == RECORD_VERSION and expected_version == DATED_GROWTH_RECORD_VERSION
    facts = _eligible_facts(source)
    evidence, expected_payload = _planner_input(source, facts, request, legacy_growth=legacy_growth)
    identity = _identity(source)
    if record.get("source") != identity or record.get("evidence") != evidence:
        raise SourceError("The saved source or evidence does not match the current filing evidence.")
    saved_payload = record.get("model_request")
    # Older records may contain a model proposal for a growth question with missing evidence.
    if version in gap_versions:
        gap = _question_gap(source, facts, request)
        if gap is None:
            raise SourceError("The saved evidence gap does not match the current filing evidence.")
        gap["citations"] = [
            citation for citation in gap["citations"]
            if version == CALENDAR_GAP_RECORD_VERSION or citation["id"] != FISCAL_CALENDAR_CITATION
        ]
        if version == CALENDAR_GAP_RECORD_VERSION and not any(
            citation["id"] == FISCAL_CALENDAR_CITATION for citation in gap["citations"]
        ):
            raise SourceError("The saved evidence gap does not match the current filing evidence.")
    else:
        gap = (_question_gap(source, facts, request, legacy=True) if saved_payload is None
               else _legacy_dated_lookup_gap(source, facts, request))
    if gap is not None:
        if "proposed_plan" not in record or proposal is not None or "model_request" not in record or saved_payload is not None:
            raise SourceError("The saved evidence gap must record that no model request was made.")
        return {**identity, **gap}
    if not isinstance(saved_payload, dict) or not isinstance(saved_payload.get("model"), str):
        raise SourceError("The validation record must contain its original model request.")
    # The alias identifies the original planner. Replay validates the proposal with no model loaded.
    expected_payload["model"] = saved_payload["model"]
    legacy_dated = version == RECORD_VERSION and source.get("parser_version") == dated_revenue.PARSER_VERSION
    if saved_payload != expected_payload and not (
        legacy_dated and _matches_legacy_dated_payload(saved_payload, expected_payload)
    ):
        raise SourceError("The saved source or evidence does not match the current filing evidence.")
    recorded_status = record.get("validation_status")
    if ("proposed_plan" in record and proposal is None and isinstance(recorded_status, str)
            and recorded_status in MODEL_FAILURE_MESSAGES):
        return {**identity, "status": recorded_status, "message": MODEL_FAILURE_MESSAGES[recorded_status]}
    if not isinstance(proposal, str):
        raise SourceError("The validation record must contain a supported saved proposal.")
    if legacy_growth:
        source = source | {"comparison": dated_revenue.legacy_comparison()}
    outcome = _execute(source, facts, request, proposal, legacy_citations=version == RECORD_VERSION)
    if legacy_growth and outcome["status"] == "unavailable":
        outcome["citations"] = []
    return {**identity, **outcome}


replay_lookup = replay_revenue
