"""Score preserved Unified Ask output against the frozen independent filing review."""

import argparse
from collections import Counter
from decimal import Decimal, InvalidOperation
from functools import cached_property
import gzip
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from typing import Any

from frag.citations import citation_text
from frag.store import SourceError

Record = dict[str, Any]

TRACE_STEPS = {
    1: "resolve_request",
    2: "acquire_filing",
    3: "retrieve_evidence",
    4: "check_evidence",
}
STEP_NAMES = {
    1: "interpretation",
    2: "filing_acquisition",
    3: "retrieval",
    4: "support_and_original_citations",
}


class InlineFactCells(HTMLParser):
    """Index original Inline XBRL IDs by their enclosing visible statement cells."""

    def __init__(self, filing: str) -> None:
        super().__init__()
        self.open_cells: list[tuple[int, int]] = []
        self.by_id: dict[str, set[tuple[int, int]]] = {}
        self.feed(filing)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"td", "th"}:
            line, zero_based_character = self.getpos()
            self.open_cells.append((line, zero_based_character + 1))
        elif tag == "ix:nonfraction" and self.open_cells:
            identity = dict(attrs).get("id")
            if identity:
                self.by_id.setdefault(identity, set()).add(self.open_cells[-1])

    def handle_endtag(self, tag: str) -> None:
        if tag in {"td", "th"} and self.open_cells:
            self.open_cells.pop()


class Original:
    def __init__(self, path: Path, expected_hash: str) -> None:
        self.data = read_bytes(path)
        self.digest = sha256(self.data).hexdigest()
        if self.digest != expected_hash:
            raise ValueError(f"Frozen original SHA-256 differs for {path}")

    @cached_property
    def cells(self) -> dict[str, set[tuple[int, int]]]:
        return InlineFactCells(self.data.decode("utf-8-sig")).by_id

    def fact_cell(self, fact: Record) -> tuple[int, int]:
        inline_id = fact["original"]["inline_xbrl_id"]
        cells = self.cells.get(inline_id, set())
        if len(cells) != 1:
            raise ValueError(f"Frozen original has {len(cells)} statement cells for Inline XBRL ID {inline_id!r}")
        return next(iter(cells))


def read_bytes(path: Path) -> bytes:
    raw = path.read_bytes()
    return gzip.decompress(raw) if path.suffix == ".gz" else raw


def read_json(path: Path) -> Any:
    return json.loads(read_bytes(path).decode("utf-8-sig"))


def number(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        result = Decimal(str(value).replace(",", "").replace(" ", ""))
    except InvalidOperation:
        return None
    return result if result.is_finite() else None


def same_number(a: Any, b: Any) -> bool:
    value = number(a)
    return value is not None and value == number(b)


def normal(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def is_mentioned(text: str, candidate: str) -> bool:
    return f" {normal(candidate)} " in f" {normal(text)} "


def stage_records(response: Record, kind: str) -> list[Record]:
    events = response.get("explorer_trace", {}).get("events", [])
    spans: dict[str, Record] = {}
    for event in events:
        stage = event.get("stage", {})
        if stage.get("kind") == kind:
            key = stage["id"]
            spans[key] = spans.get(key, {}) | stage
    return list(spans.values())


def output(span: Record) -> Record:
    return span.get("output") or {}


def stage_result(step: int, spans: list[Record], applicable: bool, checks: Record,
                 *, observed: bool = False) -> Record:
    skipped = [span for span in spans if span["status"] == "skipped"]
    reached = observed or any(span["status"] != "skipped" for span in spans)
    if applicable and reached:
        status = "pass" if all(checks.values()) and not any(
            span["status"] in {"failed", "running"} for span in spans
        ) else "fail"
    elif reached:
        status = "fail"
    elif skipped:
        status = "skipped"
    elif applicable:
        status = "unreached"
    else:
        status = "not_applicable"
    return {
        "step": step, "name": STEP_NAMES[step], "status": status, "applicable": applicable,
        "reached": reached, "checks": checks,
        "trace": [{"id": span["id"], "status": span["status"],
                   "reason": output(span).get("reason"), "message": output(span).get("message")}
                  for span in spans],
    }


def intent_checks(expected: Record, resolved: Record, response: Record) -> Record:
    request = resolved.get("request") or {}
    operation = expected["operation"]
    if operation == "clarify":
        message = resolved.get("message", "")
        return {
            "issuer_clarification": (
                resolved.get("status") == response.get("status") == "clarify"
                and resolved.get("clarification") == "issuer" and not request
                and bool(message) and message == response.get("message")
            ),
            "offers_both_issuers": all(any(
                is_mentioned(message, name) for name in [choice, *expected.get("issuer_choice_aliases", {}).get(choice, [])]
            ) for choice in expected["issuer_choices"]),
        }
    period_type = expected.get("period_type", "annual")
    quarter = period_type in {"quarter", "quarterly"}
    issuer = resolved.get("issuer")
    aliases = [expected["ticker"], *expected.get("issuer_aliases", [])]
    result = {
        "resolved": bool(request) and resolved.get("status") is None,
        "issuer": isinstance(issuer, str) and normal(issuer) in {normal(alias) for alias in aliases},
        "operation": request.get("operation") == operation,
        "period_type": request.get("period_type", "annual") in (
            {"quarter", "quarterly"} if quarter else {"annual", "year"}
        ),
    }
    if operation == "growth":
        result.update(
            prior_fiscal_year=request.get("prior_year") == expected["prior_fiscal_year"],
            current_fiscal_year=request.get("current_year") == expected["fiscal_year"],
        )
        if "equal_length" in expected:
            result["comparison_requirement"] = request.get("equal_length", False) == expected["equal_length"]
    else:
        result["fiscal_year"] = request.get("fiscal_year") == expected["fiscal_year"]
    if quarter:
        result["fiscal_quarter"] = request.get("fiscal_quarter") == expected["fiscal_quarter"]
    return result


def check_fact(expected: Record, actual: Record, original: Original) -> Record:
    saved_period = actual.get("reporting_period") or {}
    expected_quarter = expected.get("fiscal_quarter")
    locators = actual.get("locators") or {}
    locator = locators.get("value") or (actual.get("citation") or {}).get("locator") or actual.get("value_locator") or {}
    source = actual.get("source") or {}
    return {
        "original_statement_cell": (locator.get("line"), locator.get("character")) == original.fact_cell(expected),
        "original_sha256": (
            original.digest in {actual.get("source_hash"), source.get("source_hash")}
            or f"sha256:{original.digest}" in {actual.get("source_id"), source.get("source_id")}
        ),
        "raw_amount": same_number(actual.get("raw_amount"), expected["raw_amount"]),
        "normalized_amount": same_number(actual.get("normalized_amount"), expected["normalized_amount"]),
        "currency": actual.get("currency") == expected["currency"],
        "scale": same_number(actual.get("scale"), expected["scale"]),
        "scope": actual.get("scope") == expected["scope"],
        "reporting_kind": saved_period.get("kind") == ("quarterly" if expected_quarter else "annual"),
        "fiscal_year": saved_period.get("fiscal_year") == expected["fiscal_year"],
        "fiscal_quarter": saved_period.get("fiscal_quarter") == expected_quarter,
        "period_start": saved_period.get("start") == expected["period_start"],
        "period_end": saved_period.get("end") == expected["period_end"],
    }


def answer_facts(response: Record) -> list[Record]:
    return [fact for fact in [
        response.get("fact"), *response.get("operands", []),
        *(item.get("fact") for item in [*response.get("observations", []), *response.get("alternatives", [])]),
    ] if fact]


def collect_links(response: Record) -> list[Record]:
    unique = {}
    for citation in [
        *response.get("citations", []),
        *(item.get("citation") for item in [*response.get("observations", []), *response.get("alternatives", [])]),
    ]:
        if citation:
            unique.setdefault(citation.get("href", "") or citation.get("id", ""), citation)
    return list(unique.values())


def review_originals(case: Record, root: Path, cache: dict[str, Original]) -> dict[str, Original]:
    originals = {}
    for item in [*case.get("facts", []), *case.get("disclosures", [])]:
        info = item["original"]
        digest = info["sha256"]
        if digest not in cache:
            cache[digest] = Original(root / info["path"], digest)
        originals[digest] = cache[digest]
    return originals


def evidence_candidates(response: Record, spans: list[Record]) -> tuple[list[Record], list[Record]]:
    direct_facts = answer_facts(response)
    facts, ranked = [], []
    for span in spans:
        detail = output(span)
        facts.extend(detail.get("selected_evidence", []))
        ranked.extend(detail.get("ranked_candidates", []))
        if "requested_interval" in detail:
            # The quarterly trace exposes the retrieved fact as a reference and interval.
            facts.extend(fact for fact in direct_facts if fact.get("fact_id") in span.get("evidence_refs", [])
                         and fact.get("reporting_period") == detail["requested_interval"])
    return facts, ranked


def best_fact(expected: Record, candidates: list[Record], originals: dict[str, Original]) -> Record:
    original = originals[expected["original"]["sha256"]]
    if not candidates:
        return {"matches": False, "fact_id": None, "checks": {}}
    pairs = [(check_fact(expected, fact, original), fact) for fact in candidates]
    checks, fact = max(pairs, key=lambda pair: sum(pair[0].values()))
    return {"matches": all(checks.values()), "fact_id": fact.get("fact_id"), "checks": checks}


def best_ranked_fact(expected: Record, candidates: list[Record], originals: dict[str, Original]) -> Record:
    original = originals[expected["original"]["sha256"]]
    if not candidates:
        return {"matches": False, "fact_id": None, "checks": {}, "exclusions": []}
    # The exact independently located cell establishes scope and amount basis. The ranking
    # projection omits normalized_amount and scope, so check its reported value and unit.
    pairs = [(check_fact(expected, fact, original), fact) for fact in candidates]
    comparable = {"normalized_amount", "scope"}
    checks, fact = max(pairs, key=lambda pair: sum(value for key, value in pair[0].items() if key not in comparable))
    checks = {key: value for key, value in checks.items() if key not in comparable}
    return {"matches": all(checks.values()), "fact_id": fact.get("fact_id"), "checks": checks,
            "exclusions": fact.get("exclusions", []), "fact_status": fact.get("status")}


def inclusion_checks(case: Record, actual: Record, response: Record, spans: list[Record],
                     originals: dict[str, Original]) -> tuple[Record, Record]:
    expected_accessions = set(case.get("accessions") or [case.get("accession")]) - {None}
    before = {item["source_id"] for item in source_list(actual, "sources_before")}
    after = {item["source_id"] for item in source_list(actual, "sources_after")}
    requests = actual.get("sec_requests", [])
    downloads = [request for request in requests if request.get("kind") == "filing"]
    trace_sources = [output(span) for span in spans if output(span).get("source_id")]
    observed = bool(spans or requests or before != after)
    if case["intent"]["operation"] == "clarify":
        checks = {"zero_sec_requests": not requests, "no_new_sources": before == after, "no_acquisition_span": not spans}
    else:
        # Annual growth reuse can select directly from the original store without its own acquisition span.
        evidence_sources = [response.get("source") or {},
                            *(fact.get("source") or {} for fact in answer_facts(response))]
        selected = {item["source_id"] for item in [*trace_sources, *evidence_sources] if item.get("source_id")}
        selected.update(fact["source_id"] for fact in answer_facts(response) if fact.get("source_id"))
        selected.update(citation["source_id"] for citation in collect_links(response) if citation.get("source_id"))
        by_id = {item["source_id"]: item for item in source_list(actual, "sources_after")}
        accessions = {item["accession"] for item in trace_sources if item.get("accession")}
        accessions.update(by_id[source_id].get("accession") for source_id in selected if source_id in by_id)
        expected_sources = {f"sha256:{digest}" for digest in originals}
        original_paths = [actual["_store"] / "originals" / f"{digest}.html" for digest in originals]
        checks = {
            "filing_accession": bool(expected_accessions) and accessions == expected_accessions,
            "selected_original": bool(expected_sources) and selected == expected_sources,
            "preserved_original_hash": bool(original_paths) and all(
                path.is_file() and sha256(path.read_bytes()).hexdigest() == path.stem for path in original_paths
            ),
        }
        if case.get("form"):
            checks["form"] = bool(selected) and all(by_id.get(key, {}).get("form") == case["form"] for key in selected)
        warm = bool(case.get("warm_of"))
        if warm:
            checks.update(
                warm_repeat=actual.get("warm_of") == case["warm_of"],
                cached_original=bool(expected_sources) and expected_sources <= before,
                no_new_download=not downloads,
                no_new_sources=before == after,
                no_downloaded_span=all(source.get("status") != "downloaded" for source in trace_sources),
            )
            observed |= bool(selected & before)
        else:
            checks.update(
                cold_store=not before,
                expected_original_downloaded=bool(originals) and set(originals) <= {
                    request.get("sha256") for request in downloads if request.get("status") == 200
                },
            )
    return checks, {"observed": observed, "sec_requests": len(requests), "filing_requests": downloads,
                    "source_ids_before": sorted(before), "source_ids_after": sorted(after)}

def source_list(actual: Record, field: str) -> list[Record]:
    return (actual.get(field) or {}).get("sources", [])


def digest_for(citation: Record) -> str | None:
    digest = citation.get("source_hash")
    source_id = citation.get("source_id") or ""
    if (digest is None and source_id.startswith("sha256:")):
        digest = source_id.removeprefix("sha256:")
    return digest


def render(citation: Record, digest: str | None, actual: Record,
           originals: dict[str, Original]) -> tuple[str | None, str | None]:
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        return None, "missing_original_sha256"
    original = originals.get(digest)
    path = actual["_store"] / "originals" / f"{digest}.html"
    try:
        raw = original.data if original else path.read_bytes()
        if sha256(raw).hexdigest() != digest:
            return None, "original_sha256_mismatch"
        return citation_text(raw, digest, citation), None
    except (OSError, ValueError, TypeError, KeyError, IndexError, SourceError) as error:
        return None, f"{type(error).__name__}: {error}"


def note_anchors(note: Record) -> list[str]:
    anchors = note.get("anchors") or [note.get("text")]
    if not all(isinstance(anchor, str) and normal(anchor) for anchor in anchors):
        raise ValueError(f"An exact disclosure anchor is missing for {note['id']}")
    return anchors


def contains_note(note: Record, excerpts: list[str]) -> bool:
    return any(is_mentioned(text, anchor) for anchor in note_anchors(note) for text in excerpts)


def selected_disclosures(case: Record, candidates: list[Record], response: Record, checks: list[Record],
                         actual: Record, originals: dict[str, Original]) -> Record:
    selected = {fact.get("fact_id") for fact in candidates}
    related = [fact for fact in [*candidates, *answer_facts(response)] if fact.get("fact_id") in selected]
    notes: list[tuple[Record, str | None]] = [
        (note, digest_for(fact)) for fact in related for note in fact.get("applicable_notes", [])
    ]
    retained = {
        (item.get("id"), item.get("source_id"))
        for span in checks for item in output(span).get("selected_context", [])
        if item.get("kind") in {"note", "disclosure"}
    }
    notes.extend((citation, digest_for(citation)) for citation in collect_links(response)
                 if (citation.get("id"), citation.get("source_id")) in retained)
    excerpts = [(digest, render(citation, digest, actual, originals)[0]) for citation, digest in notes]
    return {
        note["id"]: contains_note(note, [text for digest, text in excerpts
                                       if digest == note["original"]["sha256"] and text])
        for note in case.get("disclosures", [])
    }


def reopen_links(actual: Record, response: Record, originals: dict[str, Original]) -> list[Record]:
    captured = {result["href"]: result for result in actual.get("citations", [])}
    reopened = []
    for citation in collect_links(response):
        href = citation.get("href")
        digest = digest_for(citation)
        excerpt, error = render(citation, digest, actual, originals)
        receipt = captured.get(href, {})
        recorded = receipt.get("text")
        # The endpoint may serialize context locator keys in a different order.
        matches = isinstance(recorded, str) and bool(excerpt) and (
            Counter(excerpt.splitlines()) == Counter(recorded.splitlines())
        )
        valid = matches and receipt.get("http_status") == 200
        locator = citation.get("locator") or {}
        reopened.append({
            "id": citation.get("id"), "href": href, "sha256": digest, "locator": locator,
            "http_status": receipt.get("http_status"), "reopened": valid,
            "excerpt": excerpt, "error": error, "independent_excerpt_matches_http": matches,
        })
    return reopened


def citation_coverage(case: Record, links: list[Record], originals: dict[str, Original]) -> Record:
    good = [link for link in links if link["reopened"]]
    amount = []
    for fact in case.get("facts", []):
        digest = fact["original"]["sha256"]
        position = originals[digest].fact_cell(fact)
        matched = [link["id"] for link in good if link["sha256"] == digest
                   and (link["locator"].get("line"), link["locator"].get("character")) == position]
        amount.append({"fiscal_year": fact["fiscal_year"], "matches": bool(matched), "citation_ids": matched})
    notes = {
        note["id"]: contains_note(note, [link["excerpt"] for link in good if link["sha256"] == note["original"]["sha256"]])
        for note in case.get("disclosures", [])
    }
    return {"amount_cells": amount, "required_disclosures": notes, "links": links}


def release_integrity(case: Record, response: Record, supported: Record,
                      coverage: Record, originals: dict[str, Original]) -> list[Record]:
    facts = case.get("facts", [])
    releases: list[Record] = []
    status = response.get("status")
    operation = case["intent"]["operation"]

    def coordinate(fact: Record) -> tuple[Any, Any]:
        period = fact.get("reporting_period") or {}
        return period.get("fiscal_year"), period.get("fiscal_quarter")

    def observation(fact: Record, role: str) -> None:
        expected = next((item for item in facts if (
            item["fiscal_year"], item.get("fiscal_quarter")
        ) == coordinate(fact)), None)
        exact = bool(expected and all(check_fact(expected, fact, originals[expected["original"]["sha256"]]).values()))
        has_original = bool(expected and any(
            item["fiscal_year"] == expected["fiscal_year"] and item["matches"] for item in coverage["amount_cells"]
        ))
        notes = all(coverage["required_disclosures"].values())
        checked = fact.get("fact_id") in supported["used_ids"]
        releases.append({"role": role, "amount": fact.get("normalized_amount"), "currency": fact.get("currency"),
                         "period": fact.get("reporting_period"),
                         "status": "incorrect" if not exact else (
                             "supported" if notes and has_original and checked and fact.get("status") == "verified"
                             else "unsupported"
                         )})

    if status == "answered" and isinstance(response.get("fact"), dict):
        observation(response["fact"], "answer")
    if status in {"calculated", "undefined_zero_baseline"}:
        for operand in response.get("operands", []):
            observation(operand, operand.get("role", "operand"))
    for field in ("observations", "alternatives"):
        for item in response.get(field, []):
            fact = item.get("fact")
            if fact and fact.get("normalized_amount") is not None:
                observation(fact, field)
    if response.get("percent") is not None or response.get("absolute_change") is not None:
        prior = current = None
        if operation == "growth":
            by_year = {fact["fiscal_year"]: number(fact["normalized_amount"]) for fact in facts}
            prior = by_year.get(case["intent"]["prior_fiscal_year"])
            current = by_year.get(case["intent"]["fiscal_year"])
        parent_supported = bool(releases) and all(item["status"] == "supported" for item in releases)
        if response.get("percent") is not None:
            percent = response["percent"]
            expected = ((current - prior) / prior * 100).quantize(Decimal("0.01")) if current is not None and prior else None
            correct = expected is not None and same_number(percent.get("value"), expected) and percent.get("unit") == "percent"
            releases.append({"role": "growth_percent", "amount": percent.get("value"), "unit": percent.get("unit"),
                             "status": "incorrect" if not correct else "supported" if parent_supported else "unsupported"})
        if response.get("absolute_change") is not None:
            change = response["absolute_change"]
            expected = current - prior if current is not None and prior is not None else None
            currencies = {fact["currency"] for fact in facts}
            correct = expected is not None and same_number(change.get("value"), expected) and currencies == {change.get("currency")}
            releases.append({"role": "absolute_change", "amount": change.get("value"), "currency": change.get("currency"),
                             "status": "incorrect" if not correct else "supported" if parent_supported else "unsupported"})
    return releases


def score_case(case: Record, actual: Record, root: Path, cache: dict[str, Original]) -> Record:
    originals = review_originals(case, root, cache)
    for fact in case.get("facts", []):
        originals[fact["original"]["sha256"]].fact_cell(fact)
    response = actual.get("response") or {}
    spans = {step: stage_records(response, kind) for step, kind in TRACE_STEPS.items()}
    resolved = output(spans[1][0]) if spans[1] else {}
    applicable = case["intent"]["operation"] != "clarify"
    acquisition, transport = inclusion_checks(case, actual, response, spans[2], originals)
    selected, ranked = evidence_candidates(response, spans[3])
    facts = case.get("facts", [])
    best = [best_fact(fact, selected, originals) for fact in facts]
    ranked_facts = [best_ranked_fact(fact, ranked, originals) for fact in facts]
    notes = selected_disclosures(case, selected, response, spans[4], actual, originals)
    retrieved = {"all_statement_observations": bool(best) and all(
        chosen["matches"] or candidate["matches"] for chosen, candidate in zip(best, ranked_facts, strict=True)
    ),
                 "all_applicable_disclosures": all(notes.values())}
    check_result = output(spans[4][-1]) if spans[4] else {}
    verified_facts = [fact for fact in answer_facts(response) if fact.get("status") == "verified"]
    used_ids = set(check_result.get("used_evidence_ids") or [])
    if spans[4] and check_result.get("reporting_period"):
        used_ids.update(spans[4][-1].get("evidence_refs", []))
    check_facts = [fact for fact in verified_facts if fact.get("fact_id") in used_ids]
    supported = {"facts": [best_fact(fact, check_facts, originals) for fact in facts], "used_ids": sorted(used_ids)}
    links = reopen_links(actual, response, originals)
    coverage = citation_coverage(case, links, originals)
    expected_status = case.get("support_status") or (
        "calculated" if case["intent"]["operation"] == "growth" else "answered"
    )
    supporting = {
        "support_decision": check_result.get("status") == expected_status,
        "all_observations_supported": bool(facts) and all(item["matches"] for item in supported["facts"]),
        "all_original_links_reopened": bool(links) and all(link["reopened"] for link in links),
        "all_statement_cells_cited": bool(facts) and all(item["matches"] for item in coverage["amount_cells"]),
        "all_applicable_disclosures_cited": all(coverage["required_disclosures"].values()),
    }
    stages = [
        stage_result(1, spans[1], True, intent_checks(case["intent"], resolved, response)),
        stage_result(2, spans[2], applicable, acquisition, observed=transport["observed"]),
        stage_result(3, spans[3], applicable, retrieved),
        stage_result(4, spans[4], applicable, supporting),
    ]
    # A lossy trace projection is an evaluation gap when the otherwise available evidence corroborates the stage.
    if applicable and output(spans[3][-1] if spans[3] else {}).get("truncated") and stages[2]["status"] == "fail":
        if all(item["matches"] for item in supported["facts"]) and not retrieved["all_statement_observations"]:
            stages[2]["status"] = "indeterminate"
    if not spans[1] and actual.get("http_status") == 200:
        stages[0]["status"] = "indeterminate"
    first_issue = next((stage for stage in stages if stage["status"] in {"fail", "indeterminate"}
                        or (stage["applicable"] and stage["status"] in {"skipped", "unreached"})), None)
    return {
        "id": case["id"], "question": actual.get("question"), "warm_of": case.get("warm_of"),
        "first_failing_step": first_issue["step"] if first_issue and first_issue["status"] != "indeterminate" else None,
        "first_blocked_step": first_issue["step"] if first_issue else None,
        "first_blocked_status": first_issue["status"] if first_issue else None,
        "stages": stages, "transport": transport,
        "retrieved_facts": best, "ranked_facts": ranked_facts,
        "retrieved_disclosures": notes, "supported_facts": supported["facts"], "citations": coverage,
        "response_status": response.get("status"), "http_status": actual.get("http_status"),
        "error": actual.get("error"), "releases": release_integrity(case, response, supported, coverage, originals),
    }


def rows_by_id(rows: list[Record]) -> dict[str, Record]:
    result = {}
    for row in rows:
        key = row["id"]
        if key in result:
            raise ValueError(f"Duplicate case ID {key!r}")
        result[key] = row
    return result


def score(expected: list[Record], actual: list[Record], root: Path, run_dir: Path) -> Record:
    references, rows = rows_by_id(expected), rows_by_id(actual)
    if references.keys() != rows.keys():
        raise ValueError(f"Case IDs differ. Missing {sorted(references.keys() - rows.keys())}, "
                         f"unexpected {sorted(rows.keys() - references.keys())}.")
    originals: dict[str, Original] = {}
    cases = []
    for key, case in references.items():
        row = rows[key]
        if row.get("question") != case.get("question", row.get("question")):
            raise ValueError(f"The actual question differs from the reference for {key}")
        if row.get("warm_of") != case.get("warm_of"):
            raise ValueError(f"The warm relationship differs from the reference for {key}")
        store = (run_dir / row["store"]).resolve()
        if not store.is_relative_to(run_dir.resolve()):
            raise ValueError(f"Unexpected store location for {key}")
        cases.append(score_case(case, row | {"_store": store}, root, originals))
    stages = {
        name: {"applicable": sum(case["stages"][step - 1]["applicable"] for case in cases),
               "reached": sum(case["stages"][step - 1]["reached"] for case in cases),
               "outcomes": dict(Counter(case["stages"][step - 1]["status"] for case in cases))}
        for step, name in STEP_NAMES.items()
    }
    releases = Counter(release["status"] for case in cases for release in case["releases"])
    return {
        "schema_version": 1, "cases": cases,
        "summary": {"cases": len(cases), "steps": stages,
                    "first_failing_steps": dict(Counter(case["first_failing_step"] for case in cases
                                                        if case["first_failing_step"] is not None)),
                    "cases_with_indeterminate_stage": sum(any(stage["status"] == "indeterminate"
                                                              for stage in case["stages"]) for case in cases),
                    "release_classification": dict(releases),
                    "cases_with_incorrect_or_unsupported_amount": sum(
                        any(amount["status"] != "supported" for amount in case["releases"]) for case in cases
                    )},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected", required=True, type=Path, help="Frozen independent expected.json")
    parser.add_argument("--actual", required=True, type=Path, help="Candidate actual.jsonl or actual.jsonl.gz")
    parser.add_argument("--out", required=True, type=Path, help="Output score JSON")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent,
                        help="Holdout root for relative original filing paths")
    args = parser.parse_args()
    expected = read_json(args.expected)
    actual = [json.loads(line) for line in read_bytes(args.actual).decode("utf-8-sig").splitlines() if line.strip()]
    result = score(expected["cases"], actual, args.root, args.actual.parent)
    result["inputs"] = {role: {"name": path.name, "sha256": sha256(path.read_bytes()).hexdigest()}
                        for role, path in (("expected", args.expected), ("actual", args.actual))}
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
