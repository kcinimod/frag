"""One-pass revenue retrieval over a content-addressed local catalogue view."""

import hashlib
import json
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass, field, replace
from functools import partial
from time import perf_counter_ns
from typing import Any, Literal, cast
from urllib.parse import quote

from frag import store as source_store
from frag.ask_agents import AgentResult, AgentStep, choose_reference, run_agents, skip_agents
from frag.citations import citation_lines, citation_text, has_citable_amount, revenue_cell_citation
from frag.dated_revenue import ORIGINAL_EVIDENCE_PARSERS, legacy_comparison
from frag.dated_revenue import PARSER_VERSION as DATED_PARSER_VERSION
from frag.filing_acquisition import FilingAcquisitionError, saved_growth_filings, validate_acquired_filing
from frag.growth import (
    annual_revenue_facts, assess_growth, calculate_growth, disclosure_citations, note_citation_id, observation_gap,
    reviewed_annual_comparison,
)
from frag.lookup import METRIC, Planner, filing_lookup_gap, resolve_request
from frag.quarterly_acquisition import acquire_quarterly_filing
from frag.quarterly_revenue import verify_quarterly_revenue
from frag.revenue_intent import (
    FOLLOW_UP_REASONS, ClarificationTurn, QuestionIntent, filing_issuer_aliases, interpret_question, replay_question,
)
from frag.sec import issuer_name_key
from frag.store import SourceError, SourceNotFound, SourceStore, StoreMissing
from frag.trace import MAX_ITEMS, QuestionTrace

INDEX_VERSION = "collection-index-v2"
LEGACY_LOOKUP_VERSION = "annual-revenue-search-v1"
PREVIOUS_LOOKUP_VERSION = "annual-revenue-search-v2"
LOOKUP_SEARCH_VERSION = "annual-revenue-search-v3"
QUARTERLY_SEARCH_VERSION = "quarterly-revenue-search-v1"
RECORD_VERSION = "collection-run-v1"
LEGACY_GROWTH_VERSION = "revenue-growth-search-v1"
LEGACY_BOUNDED_VERSION = "bounded-revenue-search-v1"
PREVIOUS_GROWTH_VERSION = "revenue-growth-search-v2"
PREVIOUS_BOUNDED_VERSION = "bounded-revenue-search-v2"
GROWTH_SEARCH_VERSION = "revenue-growth-search-v3"
GROWTH_CONTEXT_LIMIT = 16
REVIEWED_GROWTH_CONTEXT_LIMIT = 64
MAX_REVIEWED_GROWTH_CONTEXT = 128
BOUNDED_SEARCH_VERSION = "bounded-revenue-search-v3"
GROWTH_SEARCH_VERSIONS = (LEGACY_GROWTH_VERSION, PREVIOUS_GROWTH_VERSION, GROWTH_SEARCH_VERSION)
BOUNDED_SEARCH_VERSIONS = (LEGACY_BOUNDED_VERSION, PREVIOUS_BOUNDED_VERSION, BOUNDED_SEARCH_VERSION)
DEFAULT_MAX_CALLS = 4
DEFAULT_MAX_SECONDS = 1.0
LOOKUP_CLARIFICATION = "Ask for annual reported consolidated revenue for one fiscal year."
MICROSOFT = "microsoft corporation"
MICROSOFT_ALIASES = {"microsoft", "microsoft corp", "msft", "0000789019", "789019"}
TRACE_CANDIDATE_LIMIT = 12
TRACE_DISCLOSURE_OBSERVATION_LIMIT = 4
TRACE_DISCLOSURE_LIMIT = 4
AcquireFiling = Callable[[SourceStore, str, int], dict[str, Any]]
AcquireQuarter = Callable[[SourceStore, str, int, int], dict[str, Any]]


def _fingerprint(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _normalize_company_name(value: str) -> str:
    return " ".join(value.casefold().split()).removesuffix(".")


def _company_key(value: str) -> str:
    name = _normalize_company_name(value)
    return MICROSOFT if name in MICROSOFT_ALIASES else name


def _words(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", text.casefold()))


def _source_identity(source: dict[str, Any]) -> dict[str, Any]:
    keys = ("source_id", "source_hash", "company", "accession", "form", "filing_date",
            "source_url", "parser_version", "evidence_version")
    return {key: source[key] for key in keys} | {"provenance": source["provenance"]["kind"]}


@dataclass(frozen=True)
class IndexedFact:
    fact: dict[str, Any]
    source: dict[str, Any]
    terms: set[str]

    @property
    def company(self) -> str:
        return _company_key(self.fact["company"] or self.source["company"] or "")

    @property
    def fingerprint(self) -> str:
        return _fingerprint({"fact": self.fact, "source": self.source})


@dataclass(frozen=True)
class CollectionIndex:
    manifest: dict[str, Any]
    companies: dict[str, str]
    facts: tuple[IndexedFact, ...]
    comparisons: dict[str, dict[str, Any]]
    store: SourceStore
    legacy_dated_comparison: bool = False
    disclosure_metadata: dict[str, dict[str, Any]] = field(default_factory=dict)

    @classmethod
    def build(
        cls, store: SourceStore, source_ids: set[str] | None = None, *, legacy_dated_comparison: bool = False,
        legacy_original_comparison: bool = False,
    ) -> "CollectionIndex":
        try:
            sources = store.inspect_sources(source_ids)
        except StoreMissing:
            if source_ids:
                raise
            sources = []
        companies: dict[str, str] = {}
        parents: dict[str, Any] = {}
        entries: dict[str, IndexedFact] = {}
        comparisons = {}
        disclosure_metadata = {}
        inputs = []
        for source in sources:
            identity = _source_identity(source)
            if identity["source_id"] != "sha256:" + identity["source_hash"]:
                raise SourceError("Collection source identifier does not match its preserved hash.")
            inputs.append(identity | {"evidence_hash": _fingerprint(source["facts"])} | (
                {"annual_disclosure_review_keys": source["annual_disclosure_review_keys"]}
                if "annual_disclosure_review_keys" in source else {}
            ))
            disclosure_metadata[identity["source_id"]] = {
                "reviews": source.get("disclosure_reviews", {}),
                "comparison": source.get("comparison_disclosure_candidates"),
            }
            parser = identity["parser_version"]
            legacy = ((legacy_dated_comparison and parser == DATED_PARSER_VERSION)
                      or (legacy_original_comparison and parser in ORIGINAL_EVIDENCE_PARSERS))
            comparison = legacy_comparison() if legacy else source["comparison"]
            comparisons[identity["source_id"]] = {
                "comparison": comparison,
                "fact_ids": comparison.get("fact_ids", [fact["fact_id"] for fact in source["facts"]]),
            }
            # A verified observation can supply the company when ingestion omitted metadata.
            names = [source["company"], *(fact["company"] for fact in source["facts"])]
            for name in filter(None, names):
                key = _company_key(name)
                display = "Microsoft Corporation" if key == MICROSOFT else name
                companies.setdefault(key, display)
            for fact in source["facts"]:
                locators = fact["locators"]
                table = locators["table"]
                parent_id = fact["parent_table_id"]
                if (fact["source_id"] != identity["source_id"]
                        or parent_id != f'{identity["source_id"]}#table-{table["table"]}'):
                    raise SourceError("Collection fact has an invalid source or parent reference.")
                parent = {
                    "source_id": identity["source_id"],
                    "table": table,
                    "statement_heading": locators["statement_heading"],
                    "annual_header": locators["annual_header"],
                    "unit_header": locators["unit_header"],
                }
                previous_parent = parents.setdefault(parent_id, parent)
                # Parser and model-backed locators can carry different table metadata for the same visible caption.
                if previous_parent != parent and (
                    previous_parent["table"] != table or any(
                        (previous_parent[key] or {}).get(axis) != (parent[key] or {}).get(axis)
                        for key in ("statement_heading", "annual_header", "unit_header")
                        for axis in ("line", "character")
                    )
                ):
                    raise SourceError("Collection facts disagree on their parent table context.")
                terms = _words(" ".join((
                    fact["company"] or identity["company"] or "", "income statement",
                    fact["metric"], fact["scope"], fact["metric_label"], fact["basis"],
                    f'FY{fact["reporting_period"]["fiscal_year"]}',
                    *(note["title"] + " " + note.get("interpretation", "") for note in fact["applicable_notes"]),
                )))
                entry = IndexedFact(fact, identity, terms)
                existing = entries.setdefault(fact["fact_id"], entry)
                if existing != entry:
                    raise SourceError("Collection contains conflicting records for one fact identifier.")

        manifest = {
            "index_version": INDEX_VERSION,
            "extraction_version": source_store.RESULT_VERSION,
            "sources": inputs,
            "parents": parents,
            "fact_ids": sorted(entries),
            "comparison_hash": _fingerprint(comparisons),
        }
        return cls({"snapshot_id": "sha256:" + _fingerprint(manifest), **manifest},
                   companies, tuple(entries[key] for key in sorted(entries)), comparisons, store,
                   legacy_dated_comparison, disclosure_metadata)


def _resolve(index: CollectionIndex, question: str) -> tuple[dict[str, Any] | None, str]:
    if len(question) > 300:
        return None, "Enter a question of 300 characters or fewer."
    aliases = {_normalize_company_name(name): key for key, name in index.companies.items()}
    if MICROSOFT in index.companies:
        aliases.update({name: MICROSOFT for name in MICROSOFT_ALIASES})
    if not aliases:
        return None, "Preserve a filing with a company name before searching the collection."
    normalized = " ".join(question.casefold().replace("\u2019", "'").split())
    alternatives = "|".join(re.escape(alias) for alias in sorted(aliases, key=lambda alias: (-len(alias), alias)))
    company_pattern = re.compile(
        rf"(?<!\w)(?:(?:for|of) )?(?:\(({alternatives})\)|({alternatives})\.?(?:'s)?)(?!\w)"
    )
    company_keys = {aliases[match[1] or match[2]] for match in company_pattern.finditer(normalized)}
    if len(company_keys) != 1:
        return None, "Name one company from the preserved collection."
    company_key = company_keys.pop()
    ordinary_question = re.sub(r"\s+([?.])$", r"\1", company_pattern.sub(" ", normalized).strip())
    request = resolve_request(ordinary_question, filing_scope=False)
    if request is None:
        return None, LOOKUP_CLARIFICATION + " For growth, name an earlier and a later fiscal year in order."
    return {**request, "company": index.companies[company_key], "company_key": company_key}, ""


def _intent_company(index: CollectionIndex, issuer: str) -> str | None:
    key = issuer_name_key(issuer)
    matches = {company for company, name in index.companies.items() if key == issuer_name_key(name)}
    if MICROSOFT in index.companies and _company_key(issuer) == MICROSOFT:
        matches.add(MICROSOFT)
    if not matches:
        for identity in index.manifest["sources"]:
            if identity["provenance"] == "synthetic":
                continue
            source, original = index.store.inspect_with_original(identity["source_id"])
            if key in filing_issuer_aliases(original):
                names = {fact["company"] for fact in source["facts"] if fact["company"]}
                if source["company"]:
                    names.add(source["company"])
                matches.update(_company_key(name) for name in names)
    return next(iter(matches)) if len(matches) == 1 else None


def _collection_issuer_aliases(collection: CollectionIndex | SourceStore) -> dict[str, set[str]]:
    # Issuer corroboration uses saved original covers, independent of annual verification.
    store = SourceStore((collection if isinstance(collection, SourceStore) else collection.store).root)
    try:
        sources = (store.inspect_sources() if isinstance(collection, SourceStore) else collection.manifest["sources"])
    except StoreMissing:
        return {}
    groups: dict[str, set[str]] = {}
    for source in sources:
        if source["form"] not in (None, "10-K", "10-Q"):
            continue
        provenance = source["provenance"]
        if (provenance if isinstance(provenance, str) else provenance["kind"]) == "synthetic":
            continue
        _, original = store.inspect_with_original(source["source_id"])
        aliases = filing_issuer_aliases(original)
        ciks = {alias for alias in aliases if re.fullmatch(r"[0-9]{10}", alias) and int(alias)}
        if len(ciks) == 1:
            groups.setdefault(next(iter(ciks)), set()).update(aliases)
    return groups


def _interpreted_request(
    index: CollectionIndex, intent: QuestionIntent, selected_source: dict[str, Any] | None,
) -> tuple[dict[str, Any] | None, dict[str, str] | None]:
    if intent.outcome is not None:
        return None, intent.outcome
    assert intent.request is not None and intent.issuer is not None
    if selected_source is not None:
        company = selected_source.get("company") or next(
            (fact["company"] for fact in selected_source["facts"] if fact["company"]), intent.issuer,
        )
        return {**intent.request, "company": company, "company_key": _company_key(company)}, None
    key = _intent_company(index, intent.issuer)
    if key is None:
        return None, {"status": "clarify", "message": "Name one company that can be identified in the preserved filings."}
    return {**intent.request, "company": index.companies[key], "company_key": key}, None


def _ineligible(entry: IndexedFact) -> list[str]:
    fact = entry.fact
    exclusions = []
    if fact["metric"] != METRIC or fact["scope"] != "consolidated" or fact.get("value_kind", "actual") != "actual":
        exclusions.append("metric_or_scope")
    if fact["status"] != "verified" or entry.source["provenance"] == "synthetic":
        exclusions.append("unverified")
    locators = fact["locators"]
    if not has_citable_amount(fact) or not all(
        locators.get(key) for key in ("metric_label", "year_header", "unit_header")
    ):
        exclusions.append("incomplete_evidence")
    return exclusions


def _citation(entry: IndexedFact, item: dict[str, Any] | None = None) -> dict[str, Any]:
    source_id = entry.source["source_id"]
    fact_id = entry.fact["fact_id"]
    components = "/".join(quote(part, safe="") for part in (source_id, fact_id, entry.fingerprint))
    if item is None:
        item = revenue_cell_citation(entry.fact, "revenue")
    elif "context_locators" not in item:
        components += "/" + quote(item["id"], safe="") + "/" + _fingerprint(item)
    return {
        **item,
        "source_id": source_id,
        "source_hash": entry.source["source_hash"],
        "href": "/api/collection/citations/" + components,
    }


def _parent_citation(fact: dict[str, Any]) -> dict[str, Any]:
    locators = fact["locators"]
    return {
        "id": f'statement-table-{locators["table"]["table"]}',
        "title": "Consolidated income statement context",
        "locator": locators["table"],
        "table_locators": {key: locators[key] for key in ("statement_heading", "annual_header", "unit_header")},
        **({"allow_scoped_headers": True} if fact["parser_version"] == "model-annual-period-v1"
           and any("table" not in locators[key] for key in ("annual_header", "unit_header")) else {}),
    }


def _fiscal_year_discrepancy_citations(fact: dict[str, Any]) -> dict[str, dict[str, Any]]:
    discrepancy = fact.get("cover_discrepancy")
    if discrepancy is None:
        return {}
    return {
        f"fiscal-year-definition-{number}": {
            "id": f"fiscal-year-definition-{number}",
            "title": f'Issuer definition of FY{discrepancy["fiscal_year"]}',
            "locator": locator,
            **({"original_element": True} if locator.get("fiscal_year_focus") else {}),
        }
        for number, locator in enumerate(discrepancy["sources"], 1)
    }


def collection_excerpt(
    store: SourceStore, source_id: str, fact_id: str, fingerprint: str,
    citation_id: str | None = None, citation_hash: str | None = None,
) -> str:
    def reopen(review_keys: frozenset[str] | None) -> str | None:
        source, original = store.with_annual_reviews(review_keys).inspect_with_original(source_id)
        identity = _source_identity(source)
        for fact in source["facts"]:
            entry = IndexedFact(fact, identity, set())
            if (fact["fact_id"] == fact_id and fact["source_id"] == source_id
                    and fact["reporting_period"]["kind"] == "annual" and not _ineligible(entry)
                    and entry.fingerprint == fingerprint):
                if citation_id is None:
                    return citation_text(original, source["source_hash"], _citation(entry))
                parent = _parent_citation(fact)
                item = (parent if citation_id == parent["id"]
                        else (disclosure_citations([fact], source["comparison"])
                              | _fiscal_year_discrepancy_citations(fact)).get(citation_id))
                if item and _fingerprint(item) == citation_hash:
                    return citation_text(original, source["source_hash"], item)
        return None

    if text := reopen(None):
        return text
    for keys in store.annual_review_generations(source_id):
        if text := reopen(keys):
            return text
    for key in store.annual_review_history(source_id):
        if text := reopen(frozenset({key})):
            return text
    raise SourceNotFound("The pinned revenue citation is unavailable in this store.")


def annual_lookup_gap_excerpt(
    store: SourceStore, source_id: str, fiscal_year: int, gap_key: str, citation_id: str,
) -> str:
    gap = store.annual_lookup_gap(source_id, fiscal_year, gap_key)
    for citation in gap["citations"]:
        if citation["id"] == citation_id:
            source, original = SourceStore(store.root).inspect_with_original(source_id)
            return citation_text(original, source["source_hash"], citation)
    raise SourceNotFound("The pinned annual lookup gap citation is unavailable in this store.")


def _annual_gap_citations(
    source_id: str, source_hash: str, year: int, gap_key: str, gap_receipt: dict[str, Any],
) -> list[dict[str, Any]]:
    citation_path = f'/api/collection/citations/annual-gap/{quote(source_id, safe="")}/{year}/{gap_key}'
    return [citation | {
        "source_id": source_id, "source_hash": source_hash,
        "href": f'{citation_path}/{quote(citation["id"], safe="")}',
    } for citation in gap_receipt["citations"]]


def _observation_signature(entry: IndexedFact) -> str:
    return _fingerprint({key: entry.fact[key] for key in (
        "reporting_period", "normalized_amount", "currency", "basis",
    )})


def _trace_evidence(entry: IndexedFact) -> dict[str, Any]:
    fact = entry.fact
    citation = _citation(entry)
    return {
        **{key: fact[key] for key in (
            "fact_id", "source_id", "company", "scope", "status", "reporting_period",
            "raw_amount", "normalized_amount", "currency", "scale", "basis", "parent_table_id",
        )},
        "verification": "preserved",
        "source": {key: entry.source[key] for key in ("source_id", "source_hash", "accession", "provenance")},
        "citation": {key: citation[key] for key in ("id", "title", "href", "locator")},
    }


def _trace_disclosures(
    index: CollectionIndex, ranked: list[tuple[dict[str, Any], IndexedFact]], years: tuple[int, ...],
) -> dict[str, Any]:
    relevant = [entry for candidate, entry in ranked if entry.source["provenance"] != "synthetic"
                and set(candidate["exclusions"]) <= {"unverified", "incomplete_evidence"}]
    reviews = []
    comparisons = {}
    for entry in relevant[:TRACE_DISCLOSURE_OBSERVATION_LIMIT]:
        fact, source = entry.fact, entry.source
        metadata = index.disclosure_metadata.get(source["source_id"], {})
        recorded = metadata.get("reviews", {}).get(fact["fact_id"])
        notes = list(disclosure_citations([fact], {}).values())
        notes_verified = fact["status"] == "verified" and "applicable_notes" not in fact["unresolved_requirements"]
        candidates = {item["id"]: item for item in (recorded or [])}
        for note in notes:
            if not any(candidate["locator"] == note["locator"] for candidate in candidates.values()):
                candidates[note["id"]] = note
        reviewed = list(candidates.values())
        reviews.append({
            "source_id": source["source_id"], "fact_id": fact["fact_id"],
            "fiscal_year": fact["reporting_period"]["fiscal_year"],
            "status": ("candidates_located" if reviewed else "no_candidates_reviewed" if recorded is not None
                       else "candidate_evidence_unavailable"),
            "applicability": "verified" if notes_verified and notes else "unresolved",
            "candidates_considered": reviewed[:TRACE_DISCLOSURE_LIMIT],
            "candidates_omitted": max(0, len(reviewed) - TRACE_DISCLOSURE_LIMIT),
            "verified_applicable_notes": notes[:TRACE_DISCLOSURE_LIMIT] if notes_verified else [],
            "verified_notes_omitted": max(0, len(notes) - TRACE_DISCLOSURE_LIMIT) if notes_verified else 0,
        })
        comparison = metadata.get("comparison")
        if comparison and tuple(comparison["fiscal_years"]) == years:
            found = comparison["candidates"]
            comparisons[source["source_id"]] = {
                "source_id": source["source_id"], "fiscal_years": years,
                "candidates_considered": found[:TRACE_DISCLOSURE_LIMIT],
                "candidates_omitted": max(0, len(found) - TRACE_DISCLOSURE_LIMIT),
            }
    return {
        "status": "observations_available" if reviews else "no_original_observation",
        "observation_reviews": reviews,
        "observations_omitted": max(0, len(relevant) - len(reviews)),
        **({"comparison_candidates": list(comparisons.values())} if comparisons else {}),
    }


def _trace_retrieval(
    trace: QuestionTrace, stage: str, ranked: list[tuple[dict[str, Any], IndexedFact]],
    selected: list[IndexedFact], index: CollectionIndex, years: tuple[int, ...],
) -> None:
    selected_ids = [entry.fact["fact_id"] for entry in selected]
    candidates = []
    for candidate, entry in ranked[:TRACE_CANDIDATE_LIMIT]:
        if set(candidate["exclusions"]) <= {"unverified", "incomplete_evidence"}:
            fact = entry.fact
            candidate = candidate | {
                "source_hash": entry.source["source_hash"], "normalized_amount": fact["normalized_amount"],
                "period_locators": {key: fact["locators"][key] for key in
                                    ("annual_header", "year_header", "date_prefix", "inline_fact", "inline_context")
                                    if key in fact["locators"]},
                **({"additional_annual_headers": fact["additional_annual_headers"]}
                   if "additional_annual_headers" in fact else {}),
            }
        candidates.append(candidate)
    omitted = len(ranked) - len(candidates)
    trace.finish(stage, {
        "selected_evidence_ids": selected_ids,
        "total_candidates": len(ranked),
        "omitted_candidates": omitted,
        "truncated": bool(omitted),
        "selected_evidence": [_trace_evidence(entry) for entry in selected],
        "disclosure_evidence": _trace_disclosures(index, ranked, years),
        "ranked_candidates": candidates,
    }, evidence_refs=selected_ids)


def _trace_checks(
    trace: QuestionTrace, stage: str, result: dict[str, Any], eligible: list[IndexedFact],
    selected: list[str], context: list[dict[str, Any]] | None, lookup_notes: list[str],
) -> None:
    selected_set = set(selected)
    evidence = [entry for entry in eligible if entry.fact["fact_id"] in selected_set]
    selected_context = [
        {key: item[key] for key in ("kind", "id", "source_id")}
        for item in (context or []) if item["kind"] != "fact"
    ]
    comparisons = [
        {key: item["value"].get(key) for key in ("status", "basis", "detail", "fact_ids", "unresolved_requirements")}
        | {"source_id": item["source_id"], "verification": item.get("verification", "preserved")}
        for item in (context or []) if item["kind"] == "comparison"
    ]
    citations = [
        {key: item[key] for key in ("id", "title", "source_id", "href") if key in item}
        for item in result.get("citations", [])
    ]
    trace.finish(stage, {
        "status": result["status"],
        "message": result.get("message"),
        "stop_reason": result.get("stop_reason"),
        "used_evidence_ids": selected,
        "comparison_basis": result.get("comparison_basis"),
        "comparison_checks": result.get("comparisons", []),
        "scope_caveats": result.get("scope_caveats", []),
        "issues": result.get("issues", []),
        "unresolved_requirements": result.get("unresolved_requirements", []),
        "selected_evidence": [_trace_evidence(entry) for entry in evidence],
        "preserved_comparisons": comparisons,
        "selected_context": selected_context,
        "note_ids": lookup_notes + [item["id"] for item in selected_context if item["kind"] == "note"],
        "citations": citations,
    }, evidence_refs=[*selected, *(item["id"] for item in selected_context), *(item["id"] for item in citations)])


@dataclass(frozen=True)
class SearchAction:
    snapshot_id: str
    company_key: str
    fiscal_year: int


@dataclass(frozen=True)
class SearchPairAction:
    snapshot_id: str
    company_key: str
    prior_year: int
    current_year: int


@dataclass(frozen=True)
class GetParentAction:
    snapshot_id: str
    fact_id: str
    parent_id: str


@dataclass(frozen=True)
class GetSourceAction:
    snapshot_id: str
    source_id: str
    fact_ids: tuple[str, ...]
    citation_ids: tuple[str, ...]


@dataclass(frozen=True)
class CalculateAction:
    snapshot_id: str
    source_id: str
    prior_year: int
    current_year: int
    fact_ids: tuple[str, ...]


@dataclass(frozen=True)
class RecoveryBudget:
    max_calls: int = DEFAULT_MAX_CALLS
    max_seconds: float = DEFAULT_MAX_SECONDS

    def __post_init__(self) -> None:
        if type(self.max_calls) is not int or self.max_calls < 0:
            raise SourceError("The bounded call limit must be a nonnegative integer.")
        if type(self.max_seconds) not in (int, float) or not 0 <= self.max_seconds < float("inf"):
            raise SourceError("The bounded time limit must be finite and nonnegative.")


class _PinnedCitations:
    def __init__(self, store: SourceStore, *, legacy_dated_comparison: bool = False) -> None:
        self.store = store
        self.original_lines: dict[str, list[str] | None] = {}
        self.legacy_dated_comparison = legacy_dated_comparison
        self.legacy_dated_sources: set[str] = set()

    def valid_ids(self, source_id: str, citations: dict[str, dict[str, Any]]) -> list[str]:
        if not citations:
            return []
        if source_id not in self.original_lines:
            self.original_lines[source_id] = None
            try:
                source, original = self.store.inspect_with_original(source_id)
                if source["source_id"] == source_id == "sha256:" + source["source_hash"]:
                    self.original_lines[source_id] = original.decode("utf-8-sig").split("\n")
                    if self.legacy_dated_comparison and source["parser_version"] == DATED_PARSER_VERSION:
                        self.legacy_dated_sources.add(source_id)
            except (SourceError, OSError, UnicodeError):
                pass
        lines = self.original_lines[source_id]
        if lines is None:
            return []
        valid = []
        for citation_id, citation in citations.items():
            if source_id in self.legacy_dated_sources and "table_locators" in citation:
                # The former heading reader rejected the archived one-line Apple statement.
                continue
            try:
                citation_lines(lines, source_id.removeprefix("sha256:"), citation)
            except (SourceError, KeyError, TypeError):
                continue
            valid.append(citation_id)
        return valid


class _GrowthActions:
    def __init__(
        self, index: CollectionIndex, request: dict[str, Any], eligible: list[IndexedFact],
        budget: RecoveryBudget, elapsed: Callable[[], int], citations: _PinnedCitations,
        *, trace: QuestionTrace | None = None,
    ) -> None:
        self.index = index
        self.request = request
        self.eligible = {entry.fact["fact_id"]: entry for entry in eligible}
        self.budget = budget
        self.elapsed = elapsed
        self.actions: list[dict[str, Any]] = []
        self.elapsed_ns: list[int] = []
        self.limit: str | None = None
        self.context_stalled = False
        self.citations = citations
        self.trace = trace
        self.trace_parent_id: str | None = None

    def _within_time(self) -> bool:
        elapsed = self.elapsed()
        self.elapsed_ns.append(elapsed)
        if elapsed >= self.budget.max_seconds * 1_000_000_000:
            self.limit = "time"
        return self.limit is None

    def _start(self) -> bool:
        if len(self.actions) >= self.budget.max_calls:
            self.limit = "calls"
            return False
        return self._within_time()

    def _start_span(
        self, operation: str,
        action: SearchAction | SearchPairAction | GetParentAction | GetSourceAction | CalculateAction,
        reason: str,
    ) -> str | None:
        if self.trace is None:
            return None
        with self.trace.instrumentation():
            arguments = asdict(action)
            return self.trace.start(
                "recovery_" + operation,
                {"operation": operation, "arguments": arguments, "reason": reason},
                parent_id=self.trace_parent_id, evidence_refs=_recovery_refs(arguments),
            )

    def _finish(
        self, operation: str,
        action: SearchAction | SearchPairAction | GetParentAction | GetSourceAction | CalculateAction,
        result: dict[str, Any], span: str | None,
    ) -> bool:
        accepted = self._within_time()
        arguments = asdict(action)
        self.actions.append({
            "operation": operation, "arguments": arguments,
            "result": result, "accepted": accepted,
        })
        if self.trace is not None and span is not None:
            with self.trace.instrumentation():
                details = result.copy()
                for key in ("fact_ids", "context_ids"):
                    ids = details.get(key, ())
                    if len(ids) > MAX_ITEMS:
                        details[key] = ids[:MAX_ITEMS]
                        details[f"{key}_omitted"] = len(ids) - MAX_ITEMS
                        details["truncated"] = True
                output = {"accepted": accepted, "result": details}
                if not accepted:
                    output["budget_limit"] = self.limit
                self.trace.finish(span, output, evidence_refs=_recovery_refs(arguments) + _recovery_refs(details))
        return accepted

    def search(self, action: SearchAction, selected: list[IndexedFact]) -> list[IndexedFact]:
        selected_years = {entry.fact["reporting_period"]["fiscal_year"] for entry in selected}
        years = {self.request["prior_year"], self.request["current_year"]}
        if (action.snapshot_id != self.index.manifest["snapshot_id"]
                or action.company_key != self.request["company_key"]
                or action.fiscal_year not in years - selected_years):
            raise SourceError("The bounded search does not match the missing fiscal year in the pinned request.")
        if not self._start():
            return []
        span = self._start_span("search", action, "Find verified revenue for the missing fiscal year.")
        matches = [
            entry for entry in self.eligible.values()
            if entry.fact["reporting_period"]["fiscal_year"] == action.fiscal_year
        ]
        accepted = self._finish("search", action, {"fact_ids": [entry.fact["fact_id"] for entry in matches]}, span)
        return matches if accepted else []

    def search_pair(self, action: SearchPairAction) -> list[IndexedFact]:
        years = (action.prior_year, action.current_year)
        if (action.snapshot_id != self.index.manifest["snapshot_id"]
                or action.company_key != self.request["company_key"]
                or years != (self.request["prior_year"], self.request["current_year"])):
            raise SourceError("The pair search does not match the pinned request.")
        if not self._start():
            return []
        span = self._start_span("search", action, "Find a compatible pair from one filing.")
        matches = []
        for source_id, entries in _facts_by_source(self.eligible.values()).items():
            verification = self.index.comparisons[source_id]
            if (verification["comparison"]["status"] == "compatible"
                    and {entry.fact["reporting_period"]["fiscal_year"] for entry in entries} == set(years)
                    and {entry.fact["fact_id"] for entry in entries} == set(verification["fact_ids"])):
                matches.extend(entries)
        accepted = self._finish("search", action, {"fact_ids": [entry.fact["fact_id"] for entry in matches]}, span)
        return matches if accepted else []

    def get_parent(self, action: GetParentAction) -> bool:
        entry = self.eligible.get(action.fact_id)
        parent = self.index.manifest["parents"].get(action.parent_id)
        if (action.snapshot_id != self.index.manifest["snapshot_id"] or entry is None or parent is None
                or action.parent_id != entry.fact["parent_table_id"]
                or parent["source_id"] != entry.source["source_id"]):
            raise SourceError("The parent action does not match a table reference in the pinned request.")
        if not self._start():
            return False
        span = self._start_span("get_parent", action, "Retrieve the omitted statement table excerpt.")
        found = self.citations.valid_ids(parent["source_id"], {action.parent_id: _parent_citation(entry.fact)})
        accepted = self._finish("get_parent", action, {"context_ids": found}, span)
        self.context_stalled = accepted and not found
        return accepted and bool(found)

    def get_source(self, action: GetSourceAction) -> list[str]:
        entries = [self.eligible[fact_id] for fact_id in action.fact_ids if fact_id in self.eligible]
        if (action.snapshot_id != self.index.manifest["snapshot_id"] or not entries
                or action.fact_ids != _calculation_ids([entry.fact for entry in entries])
                or any(entry.source["source_id"] != action.source_id for entry in entries)):
            raise SourceError("The source action does not match eligible facts in the pinned request.")
        citations = disclosure_citations([entry.fact for entry in entries],
                                         self.index.comparisons[action.source_id]["comparison"])
        if len(set(action.citation_ids)) != len(action.citation_ids) or not set(action.citation_ids) <= citations.keys():
            raise SourceError("The source action requires known disclosure references from the pinned source.")
        if not self._start():
            return []
        span = self._start_span("get_source", action, "Retrieve omitted applicable notes and comparison disclosures.")
        found = self.citations.valid_ids(action.source_id, {key: citations[key] for key in action.citation_ids})
        accepted = self._finish("get_source", action, {"context_ids": found}, span)
        self.context_stalled = accepted and not found
        return found if accepted else []

    def calculate(
        self, action: CalculateAction, facts: list[dict[str, Any]], selected_comparison: dict[str, Any],
    ) -> dict[str, Any] | None:
        comparison = self.index.comparisons.get(action.source_id)
        operands = [self.eligible[fact_id] for fact_id in action.fact_ids if fact_id in self.eligible]
        if (action.snapshot_id != self.index.manifest["snapshot_id"]
                or (action.prior_year, action.current_year) != (self.request["prior_year"], self.request["current_year"])
                or {fact["reporting_period"]["fiscal_year"] for fact in facts} != {action.prior_year, action.current_year}
                or action.fact_ids != _calculation_ids(facts)
                or comparison is None or set(action.fact_ids) != set(comparison["fact_ids"])
                or any(entry.source["source_id"] != action.source_id for entry in operands)):
            raise SourceError("The bounded calculation does not match eligible evidence for the pinned request.")
        evidence = operands[0].source | {"facts": facts, "comparison": selected_comparison}
        return self.execute_calculation(action, evidence)

    def execute_calculation(
        self, action: CalculateAction, evidence: dict[str, Any],
        *, provisional_ids: frozenset[str] = frozenset(),
    ) -> dict[str, Any] | None:
        if not self._start():
            return None
        reason = ("Check the provisional pair and calculate reported revenue growth." if provisional_ids
                  else "Check the verified pair and calculate reported revenue growth.")
        span = self._start_span("calculate", action, reason)
        growth = calculate_growth(evidence, action.prior_year, action.current_year,
                                  equal_length=self.request.get("equal_length", False), provisional_ids=provisional_ids)
        result = {key: growth[key] for key in ("status", "percent", "absolute_change", "trace", "issues")}
        return growth if self._finish("calculate", action, result, span) else None


def _recovery_refs(payload: dict[str, Any]) -> list[str]:
    refs: list[str] = [payload[key] for key in ("fact_id", "parent_id") if key in payload]
    for key in ("fact_ids", "citation_ids", "context_ids"):
        refs.extend(payload.get(key, ()))
    return refs


def _calculation_ids(facts: list[dict[str, Any]]) -> tuple[str, ...]:
    return tuple(fact["fact_id"] for fact in sorted(facts, key=lambda fact: (
        fact["reporting_period"]["fiscal_year"], fact["fact_id"],
    )))


def _facts_by_source(entries: Iterable[IndexedFact]) -> dict[str, list[IndexedFact]]:
    sources: dict[str, list[IndexedFact]] = {}
    for entry in entries:
        sources.setdefault(entry.source["source_id"], []).append(entry)
    return sources


def _recover_context(
    actions: _GrowthActions, entries: list[IndexedFact], missing: list[dict[str, Any]], space: int,
) -> list[dict[str, Any]]:
    if not space or not missing or actions.limit or actions.context_stalled:
        return []
    snapshot_id = actions.index.manifest["snapshot_id"]
    parents = {entry.fact["parent_table_id"]: entry for entry in entries}
    recovered: list[dict[str, Any]] = []
    for item in (item for item in missing if item["kind"] == "parent"):
        action = GetParentAction(snapshot_id, parents[item["id"]].fact["fact_id"], item["id"])
        if not actions.get_parent(action):
            return recovered
        recovered.append(item)
        if len(recovered) == space:
            return recovered
    references = [item for item in missing if item["kind"] in ("note", "disclosure")]
    if references:
        action_source = GetSourceAction(
            snapshot_id, entries[0].source["source_id"], _calculation_ids([operand.fact for operand in entries]),
            tuple(item["id"] for item in references),
        )
        found = actions.get_source(action_source)
        recovered.extend(item for item in references if item["id"] in found)
    if recovered:
        recovered.extend(item for item in missing if item["kind"] == "comparison")
    return recovered[:space]


def _answer_growth(
    index: CollectionIndex, request: dict[str, Any], selected: list[IndexedFact], context_limit: int,
    actions: _GrowthActions | None = None, *, initial_context_limit: int | None = None,
    citations: _PinnedCitations | None, retain_partial_context: bool, trace: QuestionTrace | None = None,
    parent_id: str | None = None,
) -> tuple[dict[str, Any], list[str], list[dict[str, Any]]]:
    prior, current = request["prior_year"], request["current_year"]
    fact_ids = [entry.fact["fact_id"] for entry in selected]
    context = [{"kind": "fact", "id": entry.fact["fact_id"], "source_id": entry.source["source_id"],
                "value": {key: value for key, value in entry.fact.items() if key != "applicable_notes"}}
               for entry in selected]
    observations = [{"fact": item["value"], "citation": _citation(entry)}
                    for entry, item in zip(selected, context, strict=True)]
    context_citations: list[dict[str, Any]] = []
    supported_comparisons: list[dict[str, Any]] = []
    sources = _facts_by_source(selected)

    issues = [
        {"code": "missing_fiscal_year", "fiscal_year": year,
         "detail": f"Selected evidence lacks verified FY{year} revenue."}
        for year in (prior, current)
        if not any(entry.fact["reporting_period"]["fiscal_year"] == year for entry in selected)
    ]
    partial = bool(issues)
    missing_years = {issue["fiscal_year"] for issue in issues}
    recover_partial = actions is not None and partial and not any(
        entry.fact["reporting_period"]["fiscal_year"] in missing_years
        for entry in actions.eligible.values()
    )
    calculations: list[tuple[str, dict[str, Any]]] = []
    attempted_calculation = False
    deferred = False
    if not partial or retain_partial_context:
        def has_both_years(entries: list[IndexedFact]) -> bool:
            return {entry.fact["reporting_period"]["fiscal_year"] for entry in entries} == {prior, current}

        pairs = [entries for entries in sources.values() if has_both_years(entries)]
        if not pairs and not partial:
            issues.append({"code": "incompatible", "detail": "A verified pair from one filing is required."})
        for entries in sorted(sources.values(), key=lambda entries: not has_both_years(entries)):
            entry = entries[0]
            source_id = entry.source["source_id"]
            verification = index.comparisons[source_id]
            comparison = verification["comparison"]
            notes = {note_citation_id(note): note for operand in entries for note in operand.fact["applicable_notes"]}
            disclosures = {} if partial else {item["id"]: item for item in comparison.get("evidence", [])}
            comparison_context = {"kind": "comparison", "id": source_id, "source_id": source_id, "value": {
                key: value for key, value in comparison.items() if key != "evidence"
            } | {"fact_ids": verification["fact_ids"]}}
            required = [] if partial else [comparison_context]
            parent_owners = {operand.fact["parent_table_id"]: operand for operand in entries}
            if citations is not None:
                required.extend({"kind": "parent", "id": parent_id, "source_id": source_id,
                                 "value": index.manifest["parents"][parent_id]} for parent_id in parent_owners)
            required.extend(
                {"kind": kind, "id": key, "source_id": source_id, "value": value}
                for kind, items in (("note", notes), ("disclosure", disclosures)) for key, value in items.items()
            )
            first_limit = initial_context_limit if initial_context_limit is not None else context_limit
            offered = max(0, first_limit - len(context))
            retained = required[:offered]
            if citations is not None:
                pointers = disclosure_citations([operand.fact for operand in entries], comparison)
                pointers.update({key: _parent_citation(owner.fact) for key, owner in parent_owners.items()})
                valid = set(citations.valid_ids(source_id, {
                    item["id"]: pointers[item["id"]] for item in retained if item["kind"] != "comparison"
                }))
                retained = [item for item in retained if item["kind"] == "comparison" or item["id"] in valid]
            paired = has_both_years(entries)
            if actions and citations is not None and (paired or recover_partial):
                retained.extend(_recover_context(actions, entries, required[offered:],
                                                 context_limit - len(context) - len(retained)))
            context.extend(retained)
            retained_ids = {item["id"] for item in retained}
            facts = [
                operand.fact | {"applicable_notes": [
                    note for note in operand.fact["applicable_notes"] if note_citation_id(note) in retained_ids
                ]}
                for operand in entries
            ]
            selected_comparison = comparison_context["value"] | {"evidence": [
                item["value"] for item in retained if item["kind"] == "disclosure"
            ]}
            note_owners: dict[str, IndexedFact] = {}
            for operand in entries:
                for note in operand.fact["applicable_notes"]:
                    note_id = note_citation_id(note)
                    if notes[note_id] == note:
                        note_owners.setdefault(note_id, operand)
            selected_citations = [
                _citation(note_owners.get(citation_id, entry), citation)
                for citation_id, citation in disclosure_citations(facts, selected_comparison).items()
            ]
            selected_citations.extend(
                _citation(parent_owners[item["id"]], _parent_citation(parent_owners[item["id"]].fact))
                for item in retained if item["kind"] == "parent"
            )
            context_citations.extend(selected_citations)
            complete_pair = (paired and len(retained) == len(required)
                             and comparison["status"] == "compatible"
                             and set(verification["fact_ids"]) == {operand.fact["fact_id"] for operand in entries})
            caveats = (comparison.get("scope_caveats", []) if complete_pair else list(dict.fromkeys(
                item["value"]["scope_caveat"] for item in retained if "scope_caveat" in item["value"]
            )))
            if complete_pair or caveats:
                supported_comparisons.append({
                    "source_id": source_id, "basis": comparison.get("basis") if complete_pair else None,
                    "scope_caveats": caveats,
                })
            if (paired or partial) and len(retained) < len(required):
                issues.append({"code": "missing_context", "source_id": source_id,
                               "requirements": [item["id"] for item in required if item["id"] not in retained_ids],
                               "detail": ("The context limit omitted required comparison evidence or applicable notes."
                                          if citations is None else
                                          "Selected evidence lacks required statement or comparison context.")})
                continue
            if not paired:
                continue
            if set(verification["fact_ids"]) != {operand.fact["fact_id"] for operand in entries}:
                issues.append({"code": "incompatible", "source_id": source_id,
                               "detail": "The selected observations do not match the filing's verified pair."})
                continue
            if actions is not None and actions.context_stalled:
                deferred = True
                issues.append({"code": "calculation_deferred", "detail": "Evidence recovery returned no new context."})
                break
            if actions is None:
                evidence = entry.source | {"facts": facts, "comparison": selected_comparison}
                if trace is not None:
                    operand_ids = _calculation_ids(facts)
                    calculation_stage = trace.start("validate_execute", {
                        "request": request, "source_id": source_id,
                        "operand_ids": operand_ids, "comparison_basis": selected_comparison.get("basis"),
                    }, evidence_refs=operand_ids, parent_id=parent_id)
                attempted_calculation = True
                growth = calculate_growth(evidence, prior, current, equal_length=request.get("equal_length", False))
                if trace is not None:
                    trace.finish(calculation_stage, {
                        "status": growth["status"], "issues": growth.get("issues", []),
                        "percent": growth["percent"], "absolute_change": growth["absolute_change"],
                        "calculation": growth["trace"],
                        "operands": [
                            {key: operand[key] for key in ("fact_id", "role", "currency", "scale")}
                            for operand in growth["operands"]
                        ],
                    })
            else:
                action = CalculateAction(index.manifest["snapshot_id"], source_id, prior, current,
                                         _calculation_ids(facts))
                calculated = actions.calculate(action, facts, selected_comparison)
                if calculated is None:
                    deferred = True
                    issues.append({"code": "calculation_deferred", "detail": "The calculation budget was exhausted."})
                    break
                growth = calculated
            if growth["status"] == "unavailable":
                issues.extend(issue | {"source_id": source_id} for issue in growth["issues"])
                continue
            by_role = {operand["role"]: next(item for item in entries if item.fact["fact_id"] == operand["fact_id"])
                       for operand in growth["operands"]}
            growth["citations"] = [
                _citation(by_role[citation["id"]], citation) for citation in growth["citations"]
                if citation["id"] in by_role
            ] + selected_citations
            signature = _fingerprint({
                "observations": sorted(_observation_signature(operand) for operand in entries),
                "comparison_basis": growth["comparison_basis"],
            })
            calculations.append((signature, growth))

    if trace is not None and actions is None and not attempted_calculation:
        trace.skip("validate_execute", "The selected evidence did not establish a usable fiscal-year pair.",
                   parent_id=parent_id)
    if not deferred and len({signature for signature, _ in calculations}) == 1:
        return calculations[0][1] | {"stop_reason": "sufficient_evidence"}, fact_ids, context
    if calculations and not deferred:
        issues.insert(0, {"code": "incompatible", "detail": "Selected filing pairs use conflicting amounts or reporting bases."})
    growth = {
        "status": "evidence_unavailable", "percent": None, "absolute_change": None,
        "message": "The selected evidence cannot support reported consolidated revenue growth.",
        "stop_reason": issues[0]["code"], "issues": issues,
        "observations": observations,
        "citations": context_citations,
    }
    if retain_partial_context:
        growth["comparisons"] = supported_comparisons
    return growth, fact_ids, context


def _answer_bounded_growth(
    index: CollectionIndex, request: dict[str, Any], initial: list[IndexedFact], context_limit: int,
    actions: _GrowthActions, *, initial_context_limit: int | None, citations: _PinnedCitations | None,
    retain_partial_context: bool, parent_id: str | None = None, repeat_initial_check: bool = False,
) -> tuple[dict[str, Any], list[str], list[dict[str, Any]]]:
    trace = actions.trace
    if trace is not None:
        with trace.instrumentation():
            actions.trace_parent_id = trace.start(
                "recover_context", {
                    "snapshot_id": index.manifest["snapshot_id"], "budget": asdict(actions.budget),
                    "prior_year": request["prior_year"], "current_year": request["current_year"],
                    "initial_evidence_ids": [entry.fact["fact_id"] for entry in initial],
                },
                parent_id=parent_id, evidence_refs=[entry.fact["fact_id"] for entry in initial],
            )
    def check(
        entries: list[IndexedFact], *, repeating: bool,
    ) -> tuple[dict[str, Any], list[str], list[dict[str, Any]]]:
        recheck = ""
        if repeating and trace is not None and parent_id:
            with trace.instrumentation():
                recheck = trace.start(
                    "recovery_recheck", {"return_to_stage": parent_id},
                    parent_id=actions.trace_parent_id, evidence_refs=[entry.fact["fact_id"] for entry in entries],
                )
        answer, ids, context = _answer_growth(index, request, entries, context_limit, actions,
                                             initial_context_limit=initial_context_limit, citations=citations,
                                             retain_partial_context=retain_partial_context)
        if trace is not None and recheck:
            with trace.instrumentation():
                trace.finish(recheck, {"status": answer["status"]}, evidence_refs=ids)
        return answer, ids, context

    answer, ids, context = check(initial, repeating=repeat_initial_check)
    missing = [issue["fiscal_year"] for issue in answer["issues"] if issue["code"] == "missing_fiscal_year"]
    selected: list[IndexedFact] = []
    if len(missing) == 1 and context_limit >= 2 and not actions.context_stalled:
        action = SearchAction(index.manifest["snapshot_id"], request["company_key"], missing[0])
        matches = actions.search(action, initial)
        if matches:
            recovered_sources = {entry.source["source_id"] for entry in matches}
            ranked_by_source = _facts_by_source(actions.eligible.values())
            source_order = dict.fromkeys(entry.source["source_id"] for entry in initial + matches)
            paired = [entry for source_id in source_order if source_id in recovered_sources
                      and len({entry.fact["reporting_period"]["fiscal_year"]
                               for entry in ranked_by_source[source_id]}) == 2
                      for entry in ranked_by_source[source_id]]
            # Preserve both fiscal years in the partial context even across different sources.
            selected = paired or [initial[0], matches[0], *initial[1:], *matches[1:]]
    elif (retain_partial_context and not actions.context_stalled and answer["stop_reason"] == "incompatible"
          and actions.eligible.keys() - set(ids)
          and not any(comparison["basis"] for comparison in answer["comparisons"])):
        selected = actions.search_pair(SearchPairAction(
            index.manifest["snapshot_id"], request["company_key"], request["prior_year"], request["current_year"],
        ))
    if selected:
        answer, ids, context = check(selected[:context_limit], repeating=True)
    if actions.limit:
        answer.update(stop_reason="budget_exhausted", budget_limit=actions.limit)
    elif answer["stop_reason"] != "sufficient_evidence":
        answer["stop_reason"] = "no_progress"
    return answer, ids, context


def _finish_bounded_growth_trace(
    actions: _GrowthActions, answer: dict[str, Any], context: list[dict[str, Any]],
) -> None:
    trace = actions.trace
    if trace is not None and actions.trace_parent_id is not None:
        if not any(action["operation"] == "calculate" for action in actions.actions):
            reason = (f"Recovery reached the {actions.limit} limit." if actions.limit
                      else "Recovery did not establish a compatible pair with the required filing context.")
            trace.skip("recovery_calculate", reason, parent_id=actions.trace_parent_id)
        trace.finish(
            actions.trace_parent_id,
            {"stop_reason": answer["stop_reason"], "budget_limit": actions.limit, "calls_used": len(actions.actions)},
            evidence_refs=[item["id"] for item in context],
        )


def _recovery_clock(trace: QuestionTrace | None) -> Callable[[], int]:
    started = perf_counter_ns()
    initial_overhead = trace.overhead_ns if trace is not None else 0

    def elapsed() -> int:
        overhead = trace.overhead_ns - initial_overhead if trace is not None else 0
        return perf_counter_ns() - started - overhead

    return elapsed


def _quarterly_citation(
    source: dict[str, Any], result: dict[str, Any], citation: dict[str, Any],
) -> dict[str, Any]:
    parts = (source["source_id"], str(result["fiscal_year"]), str(result["fiscal_quarter"]),
             result["cik"], citation["id"], _fingerprint(citation))
    return {
        **citation, "source_id": source["source_id"], "source_hash": source["source_hash"],
        "href": "/api/collection/citations/quarterly/" + "/".join(quote(part, safe="") for part in parts),
    }


def quarterly_excerpt(
    store: SourceStore, source_id: str, fiscal_year: int, fiscal_quarter: int,
    cik: str, citation_id: str, citation_hash: str,
) -> str:
    source, original = SourceStore(store.root).inspect_with_original(source_id)
    if source["provenance"]["kind"] != "synthetic" and source_id == "sha256:" + source["source_hash"]:
        verdict = verify_quarterly_revenue(
            original, source_hash=source["source_hash"], issuer=cik, cik=cik,
            fiscal_year=fiscal_year, fiscal_quarter=fiscal_quarter,
        )
        for citation in verdict["citations"]:
            if citation["id"] == citation_id and _fingerprint(citation) == citation_hash:
                return citation_text(original, source["source_hash"], citation)
    raise SourceNotFound("The pinned quarterly revenue citation is unavailable in this store.")


def _ask_quarter(
    store: SourceStore, question: str, intent: QuestionIntent, acquire: AcquireQuarter,
    record: dict[str, Any] | None, trace: QuestionTrace | None, *, replay: bool = False,
) -> dict[str, Any]:
    assert intent.request is not None and intent.issuer is not None
    year, quarter = intent.request["fiscal_year"], intent.request["fiscal_quarter"]
    request = {**intent.request, "company": intent.issuer}
    result: dict[str, Any] = {"request": request, "fiscal_year": year, "fiscal_quarter": quarter}
    acquisition: dict[str, Any]
    # Quarterly originals are verified independently of the annual recognition preview.
    original_store = SourceStore(
        store.root, annual_review_model=store.annual_review_model,
        discovery_agents=store.discovery_agents and not replay,
    )
    try:
        selected = acquire(original_store, intent.issuer, year, quarter)
    except FilingAcquisitionError as exc:
        outcome = {"status": exc.status, "message": str(exc)}
        result.update(outcome)
        acquisition = {"outcome": outcome}
        if trace is not None:
            trace.skip("retrieve_evidence", str(exc))
            trace.skip("check_evidence", str(exc))
    else:
        source_id = selected["source_id"]
        source, original = original_store.inspect_with_original(source_id)
        source_hash = source["source_hash"]
        cik = selected.get("cik")
        if source["provenance"]["kind"] == "synthetic" or source_id != "sha256:" + source_hash:
            raise SourceError("Quarterly revenue requires a preserved original with its recorded identity.")
        acquisition = {"source_id": source_id, "source_hash": source_hash, "cik": cik}
        retrieval_stage = trace.start("retrieve_evidence", {"request": request, "source_id": source_id}) if trace else ""
        # Live acquisition checks SEC alias-to-CIK resolution. Offline replay can only corroborate the request from the cover.
        original_issuer = intent.issuer if replay else cik or intent.issuer
        verdict = verify_quarterly_revenue(
            original, source_hash=source_hash, issuer=original_issuer, fiscal_year=year,
            fiscal_quarter=quarter, cik=cik,
        )
        gap = selected.get("discovery_gap") if replay else None
        if original_store.discovery_agents and original_store.annual_review_model is not None:
            gap = _quarter_discovery(original_store, verdict, request, trace, retrieval_stage)
        if gap == "quarter_original_selection":
            acquisition["discovery_gap"] = gap
            verdict = {**verdict, "status": "evidence_unavailable", "reason": gap, "citations": [],
                       "message": "Quarterly discovery could not ground the reported revenue in original evidence."}
            verdict.pop("fact", None)
        result.update(verdict, source=_source_identity(source))
        if "issuer" in verdict:
            result["request"] = {**request, "company": verdict["issuer"], "cik": verdict["cik"]}
        result["citations"] = [_quarterly_citation(source, verdict, citation) for citation in verdict["citations"]]
        if fact := result.get("fact"):
            result["fact"] = {**fact, "source_id": source_id, "company": verdict["issuer"]}
        if trace is not None:
            refs = [source_id] + ([fact["fact_id"]] if fact else [])
            cell = result["citations"][0] if fact and result["citations"] else {}
            trace.finish(retrieval_stage, {
                "source_id": source_id, "requested_interval": fact.get("reporting_period") if fact else None,
                **({"retrieved_observation": {
                    **{key: fact[key] for key in ("fact_id", "status", "raw_amount", "normalized_amount",
                                                "currency", "scale", "reporting_period")},
                    "value_locator": fact["locators"]["value"],
                    "period_header_locators": [locator for key, locator in cell.get("context_locators", {}).items()
                                               if key.startswith("period_header_")],
                }} if fact else {}),
                "statement_periods": verdict["periods"],
            }, evidence_refs=refs)
            check_stage = trace.start("check_evidence", {"source_id": source_id}, evidence_refs=refs)
            trace.finish(check_stage, {
                "status": verdict["status"], "reason": verdict.get("reason"), "message": verdict.get("message"),
                "reporting_period": fact.get("reporting_period") if fact else None,
                "normalized_amount": fact.get("normalized_amount") if fact else None,
                "currency": fact.get("currency") if fact else None, "scale": fact.get("scale") if fact else None,
                "citations": [{key: citation[key] for key in ("title", "href")} for citation in result["citations"]],
            })
    if record is not None:
        record.update(record_version=RECORD_VERSION, search_version=QUARTERLY_SEARCH_VERSION, question=question,
                      question_interpretation=intent.receipt, filing_acquisition=acquisition, outcome=result)
    return result


def _quarter_discovery(
    store: SourceStore, verdict: dict[str, Any], request: dict[str, Any],
    trace: QuestionTrace | None, parent_id: str,
) -> str | None:
    roles = ("statement", "period", "monetary", "revenue_qualification")
    if verdict["status"] != "answered":
        skip_agents(roles, "Quarterly verification found no eligible original cell.", trace=trace, parent_id=parent_id)
        return None
    model = store.annual_review_model
    assert model is not None
    cell, *notes = verdict["citations"]
    fact = verdict["fact"]
    locators = cell["context_locators"]
    catalogues = {
        "statement": {fact["fact_id"]: {"title": cell["title"], "locator": cell["locator"],
                                       "raw_amount": fact["raw_amount"]}},
        "period": {fact["fact_id"]: {"period": fact["reporting_period"], "locators": {
            key: value for key, value in locators.items()
            if key.startswith("period_header_") or key == "inline_context"
        }}},
        "monetary": {fact["fact_id"]: {"currency": fact["currency"], "scale": fact["scale"], "locators": {
            key: value for key, value in locators.items()
            if key in ("currency_measure", "currency_symbol", "unit_header")
        }}},
        "revenue_qualification": {note["id"]: {"title": note["title"], "locator": note["locator"]}
                                  for note in notes},
    }
    instructions = {
        "statement": "Identify the original statement revenue cell for the requested quarter.",
        "period": "Identify the original evidence for the requested distinct fiscal quarter.",
        "monetary": "Identify the original evidence for the currency and scale on this revenue cell.",
        "revenue_qualification": "Identify a provided applicable original disclosure for this quarter.",
    }

    def step(role: str) -> AgentStep:
        return AgentStep(role, lambda _: choose_reference(
            model, f"ask-discover-quarter-{role}", instructions[role], request, catalogues[role],
        ))

    values = run_agents([step(role) for role in roles], trace=trace, parent_id=parent_id)
    if any(catalogues[role] and values[role] is None for role in roles):
        return "quarter_original_selection"
    return None


def _growth_acquisition(
    store: SourceStore, issuer: str, years: tuple[int, int], acquire: AcquireFiling, source_ids: set[str],
) -> tuple[dict[str, Any], dict[int, dict[str, Any]], set[str] | None, dict[str, str] | None]:
    attempts: list[dict[str, Any]] = []
    receipt = {"initial_source_ids": sorted(source_ids), "attempts": attempts}
    covered: dict[int, dict[str, Any]] = {}
    issuer_sources = None
    try:
        covered, issuer_sources = saved_growth_filings(store, issuer, years, source_ids)
        for year in reversed(years):
            if year in covered:
                continue
            try:
                source = acquire(store, issuer, year)
            except FilingAcquisitionError as exc:
                outcome = {"status": exc.status, "message": str(exc)}
                attempts.append({"fiscal_year": year, "outcome": outcome})
                if exc.status == "clarify":
                    return receipt, covered, issuer_sources, outcome
            else:
                source_id = source["source_id"]
                attempts.append({"fiscal_year": year, "source_id": source_id,
                                 "status": "reused" if source_id in source_ids else "acquired"})
                source_ids.add(source_id)
                covered, issuer_sources = saved_growth_filings(store, issuer, years, source_ids)
                if covered.get(year) is None:
                    raise SourceError("The acquired filing does not establish the requested issuer and fiscal year.")
    except FilingAcquisitionError as exc:
        return receipt, covered, issuer_sources, {"status": exc.status, "message": str(exc)}
    return receipt, covered, issuer_sources, None


def _answer_provisional_growth(
    store: SourceStore, request: dict[str, Any], answer: dict[str, Any],
    receipts: list[dict[str, Any]], covered: dict[int, dict[str, Any]], eligible: list[IndexedFact],
    context_limit: int, citations: _PinnedCitations, *, replay: bool, actions: _GrowthActions | None,
) -> tuple[dict[str, Any], list[str], list[dict[str, Any]]]:
    prior, current = request["prior_year"], request["current_year"]
    current_source = covered.get(current, {}).get("source_id")
    observations = {item["fact"]["fact_id"]: item for item in answer["observations"]}
    gaps = []
    gap_links: list[dict[str, Any]] = []
    for item in receipts:
        source_id, year, key = item["source_id"], item["fiscal_year"], item["gap_key"]
        receipt = store.annual_lookup_gap(source_id, year, key)
        links = _annual_gap_citations(source_id, source_id.removeprefix("sha256:"), year, key, receipt)
        gap_links.extend(link for link in links if link["id"] != "revenue")
        gap = {"fiscal_year": year, "source_id": source_id, "message": receipt["message"]}
        if "disclosure_stop" in receipt:
            gap["disclosure_stop"] = receipt["disclosure_stop"]
        gaps.append(gap)
        if observation := receipt.get("provisional_observation"):
            statement = next((link for link in links if link["id"] == "revenue"), None)
            if statement is not None:
                observations[observation["fact_id"]] = {
                    "fact": observation, "citation": statement, "disclosure_gap": gap["message"],
                    **({"disclosure_stop": gap["disclosure_stop"]} if "disclosure_stop" in gap else {}),
                }
    if current_source:
        for entry in eligible:
            if entry.source["source_id"] == current_source:
                observations.setdefault(entry.fact["fact_id"], {"fact": entry.fact, "citation": _citation(entry)})
    pair = [item for item in observations.values() if item["fact"]["source_id"] == current_source]
    provisional_ids = frozenset(item["fact"]["fact_id"] for item in pair if "disclosure_gap" in item)
    facts = [item["fact"] for item in pair]
    context = [{"kind": "fact", "id": fact["fact_id"], "source_id": fact["source_id"],
                "value": {key: value for key, value in fact.items() if key != "applicable_notes"}}
               for fact in facts]
    comparison = None
    if (current_source and provisional_ids and len(facts) == 2
            and {fact["reporting_period"]["fiscal_year"] for fact in facts} == {prior, current}):
        source, original = store.inspect_with_original(current_source)
        comparison = reviewed_annual_comparison(
            original, facts, {fact["fact_id"] for fact in facts}, provisional_ids=provisional_ids,
        )
        candidates = source.get("comparison_disclosure_candidates") or {}
        if comparison is not None and candidates.get("fiscal_years") == [prior, current] and candidates["candidates"]:
            if comparison["status"] == "compatible":
                comparison = comparison | {
                    "status": "unresolved", "basis": None,
                    "detail": "The filing discloses a qualification of comparability for these fiscal years.",
                    "evidence": candidates["candidates"] + comparison["evidence"],
                }
    evidence_links = gap_links.copy()
    if comparison is not None:
        context.append({"kind": "comparison", "id": current_source, "source_id": current_source,
                        "verification": "original",
                        "value": {key: value for key, value in comparison.items() if key != "evidence"}})
        parents = {fact["parent_table_id"]: _parent_citation(fact) for fact in facts}
        notes = {note_citation_id(note): note for fact in facts for note in fact["applicable_notes"]}
        disclosures = {item["id"]: item for item in comparison.get("evidence", [])}
        pointers = parents | disclosure_citations(facts, comparison)
        if (len(context) + len(pointers) <= context_limit
                and set(citations.valid_ids(source["source_id"], pointers)) == set(pointers)):
            context.extend({"kind": kind, "id": key, "source_id": current_source, "value": value}
                           for kind, items in (("parent", parents), ("note", notes), ("disclosure", disclosures))
                           for key, value in items.items())
            comparison_links = [pointers[key] for key in disclosures]
            if comparison_links:
                evidence = {"source_id": source["source_id"], "fiscal_year": current,
                            "kind": "growth_comparison", "citations": comparison_links}
                key = store._pin_annual_gap_receipt(evidence, replay=replay)
                evidence_links.extend(_annual_gap_citations(
                    source["source_id"], source["source_hash"], current, key, evidence,
                ))
            evidence = _source_identity(source) | {"facts": facts, "comparison": comparison}
            calculation = None
            if actions is None:
                calculation = calculate_growth(
                    evidence, prior, current, equal_length=request.get("equal_length", False),
                    provisional_ids=provisional_ids,
                )
            elif actions.limit is None:
                action = CalculateAction(actions.index.manifest["snapshot_id"], source["source_id"], prior,
                                         current, _calculation_ids(facts))
                calculation = actions.execute_calculation(action, evidence, provisional_ids=provisional_ids)
                if actions.limit:
                    answer["budget_limit"] = actions.limit
            if calculation is not None and calculation["status"] == "provisional_growth":
                return calculation | {
                    "citations": [item["citation"] for item in sorted(
                        pair, key=lambda item: item["fact"]["reporting_period"]["fiscal_year"],
                    )] + [link for link in evidence_links if link["source_id"] == current_source],
                    "disclosure_gaps": [gap for gap in gaps if gap["source_id"] == current_source],
                    "unresolved_requirements": ["applicable_notes"],
                    "stop_reason": "applicable_notes",
                    "observations": list(observations.values()),
                }, [fact["fact_id"] for fact in facts], context
            if calculation is not None and calculation["issues"]:
                answer["issues"].extend(calculation["issues"])
        else:
            answer["issues"].append({"code": "missing_context",
                                     "detail": "Selected evidence lacks required statement or comparison context."})
    observed_years = {item["fact"]["reporting_period"]["fiscal_year"] for item in observations.values()}
    answer["issues"] = [issue for issue in answer["issues"] if not (
        issue["code"] == "missing_fiscal_year" and issue.get("fiscal_year") in observed_years
    )]
    if not answer["issues"] and not answer.get("budget_limit"):
        answer["issues"] = [{"code": "incompatible",
                             "detail": "A compatible pair from one original filing is required."}]
    return answer | {
        "observations": list(observations.values()), "disclosure_gaps": gaps,
        "citations": answer["citations"] + evidence_links,
        "issues": answer["issues"],
        "stop_reason": "budget_exhausted" if answer.get("budget_limit") else answer["issues"][0]["code"],
    }, [item["fact"]["fact_id"] for item in observations.values()], context[:context_limit]


def _growth_filing_gaps(
    result: dict[str, Any], acquisition: dict[str, Any], covered: dict[int, dict[str, Any]],
    eligible: list[IndexedFact],
) -> None:
    attempted = {attempt["fiscal_year"]: attempt["outcome"] for attempt in acquisition["attempts"]
                 if "outcome" in attempt}
    verified_years = {entry.fact["reporting_period"]["fiscal_year"] for entry in eligible}
    for issue in result["issues"]:
        year = issue.get("fiscal_year")
        if issue["code"] != "missing_fiscal_year" or year in verified_years:
            continue
        if year in covered:
            source = covered[year]
            candidates = [fact for fact in annual_revenue_facts(source)
                          if fact["reporting_period"]["fiscal_year"] == year]
            _, issue["detail"] = observation_gap(source, year, candidates)
        elif year in attempted:
            issue["detail"] = f'FY{year} original SEC 10-K unavailable. {attempted[year]["message"]}'


def _reviewed_growth_context_limit(index: CollectionIndex, issuer_sources: set[str]) -> int:
    limit = GROWTH_CONTEXT_LIMIT
    for source_id in issuer_sources:
        selected = index.comparisons[source_id]
        comparison = selected["comparison"]
        if not comparison.get("reviewed_annual_pair"):
            continue
        facts = [entry.fact for entry in index.facts if entry.fact["fact_id"] in selected["fact_ids"]]
        parents = {fact["parent_table_id"] for fact in facts}
        required = len(facts) + len(parents) + 1 + len(disclosure_citations(facts, comparison))
        limit = max(limit, REVIEWED_GROWTH_CONTEXT_LIMIT, min(required, MAX_REVIEWED_GROWTH_CONTEXT))
    return limit


def ask_collection(
    index: CollectionIndex | SourceStore, question: str, *, record: dict[str, Any] | None = None,
    context_limit: int | None = None,
    initial_fact_limit: int | None = None, initial_context_limit: int | None = None,
    mode: Literal["one-pass", "bounded", "auto"] = "one-pass",
    budget: RecoveryBudget | None = None, trace: QuestionTrace | None = None,
    intent_model: Planner | None = None, acquire: AcquireFiling | None = None,
    acquire_quarter: AcquireQuarter | None = None,
    clarification_context: Sequence[ClarificationTurn] = (),
) -> dict[str, Any]:
    if isinstance(index, SourceStore):
        index = index.with_annual_reviews()
    discovery_agents = (index if isinstance(index, SourceStore) else index.store).discovery_agents
    resolution_stage = (
        trace.start("resolve_request", {
            "question": question, "scope": "collection",
            **({"clarification_context": clarification_context} if clarification_context else {}),
        })
        if trace is not None and intent_model is not None else ""
    )
    def resolve() -> QuestionIntent | None:
        return interpret_question(
            question, intent_model, filing_scope=False, clarification_context=clarification_context,
            issuer_aliases=_collection_issuer_aliases(index),
        ) if intent_model is not None else None

    intent: QuestionIntent | None
    if discovery_agents and intent_model is not None:
        def discover_request(_: dict[str, Any]) -> AgentResult:
            resolved = resolve()
            assert resolved is not None
            details = {"issuer": resolved.issuer, "request": resolved.request}
            return AgentResult(resolved, "selected" if resolved.request else "unresolved", details=details)

        intent = cast(QuestionIntent, run_agents(
            (AgentStep("request", discover_request),), trace=trace, parent_id=resolution_stage,
        )["request"])
    else:
        intent = resolve()
    if trace is not None and intent is not None:
        payload = intent.receipt.get("request") or {}
        trace.finish(resolution_stage, {
            "model": payload.get("model"), "issuer": intent.issuer,
            "request": intent.request, **(intent.outcome or {}),
            **({"clarification": intent.clarification} if intent.clarification in FOLLOW_UP_REASONS else {}),
        }, failed=intent.outcome is not None and intent.outcome["status"] not in ("clarify", "question_too_long"))
    return _ask_collection(
        index, question, record, GROWTH_CONTEXT_LIMIT if context_limit is None else context_limit,
        initial_fact_limit, mode,
        budget or RecoveryBudget(), None,
        initial_context_limit=initial_context_limit, intent=intent, acquire=acquire, trace=trace,
        acquire_quarter=acquire_quarter, use_default_context=context_limit is None,
    )


def _ask_collection(
    collection: CollectionIndex | SourceStore, question: str, record: dict[str, Any] | None,
    context_limit: int, initial_fact_limit: int | None, mode: str,
    budget: RecoveryBudget, elapsed: Callable[[], int] | None, *,
    initial_context_limit: int | None = None, search_version: str | None = None,
    trace: QuestionTrace | None = None,
    intent: QuestionIntent | None = None, acquire: AcquireFiling | None = None,
    acquire_quarter: AcquireQuarter | None = None,
    growth_initial_source_ids: set[str] | None = None,
    growth_discovery_gap: str | None = None,
    growth_acquisition_review_keys: frozenset[str] | None = None,
    growth_provisional_receipts: list[dict[str, Any]] | None = None,
    use_default_context: bool = False,
) -> dict[str, Any]:
    if type(context_limit) is not int or context_limit < 1:
        raise SourceError("The collection context limit must be a positive integer.")
    if initial_fact_limit is not None and (type(initial_fact_limit) is not int
                                           or not 1 <= initial_fact_limit <= context_limit):
        raise SourceError("The initial fact limit must be between one and the collection context limit.")
    if initial_context_limit is not None and (type(initial_context_limit) is not int
                                              or not 1 <= initial_context_limit <= context_limit):
        raise SourceError("The initial context limit must be between one and the collection context limit.")
    if mode not in ("one-pass", "bounded", "auto"):
        raise SourceError("Choose one-pass or bounded collection retrieval.")
    selected_source = None
    interpretation_outcome: dict[str, Any] | None = None
    acquisition: dict[str, Any] | None = None
    growth_acquisition = None
    growth_source_ids = None
    covered_growth_years: dict[int, dict[str, Any]] = {}
    growth_issuer_sources = None
    store = collection if isinstance(collection, SourceStore) else collection.store
    if intent is not None and intent.request and intent.request.get("period_type") == "quarter":
        return _ask_quarter(store, question, intent, acquire_quarter or partial(acquire_quarterly_filing, trace=trace),
                            record, trace)
    if acquire is not None and intent is not None and intent.request and intent.request["operation"] == "lookup":
        assert intent.issuer is not None
        try:
            selected_source = acquire(store, intent.issuer, intent.request["fiscal_year"])
        except FilingAcquisitionError as exc:
            interpretation_outcome = {"status": exc.status, "message": str(exc)}
            acquisition = {"outcome": interpretation_outcome}
        else:
            year = intent.request["fiscal_year"]
            # Replaying a saved search uses its pinned disclosures and the historical naming allowance.
            selected_source = (store.prepare_annual_evidence(selected_source, year, trace=trace)
                               if search_version is None else store.prepare_recognition_lookup(selected_source, year))
            acquisition = {"source_id": selected_source["source_id"]}
            if gap_key := selected_source.get("annual_lookup_gap_key"):
                source_id = selected_source["source_id"]
                gap_receipt = store.annual_lookup_gap(source_id, year, gap_key)
                acquisition["annual_lookup_gap_key"] = gap_key
                observation = gap_receipt.get("provisional_observation")
                interpretation_outcome = {
                    "status": "provisional" if observation else "evidence_unavailable",
                    "fiscal_year": year, "message": gap_receipt["message"],
                    "citations": _annual_gap_citations(source_id, selected_source["source_hash"], year, gap_key,
                                                        gap_receipt),
                    **({"provisional_observation": observation} if observation else {}),
                    **({"disclosure_stop": gap_receipt["disclosure_stop"]} if "disclosure_stop" in gap_receipt else {}),
                }
            elif gap := selected_source.get("ask_discovery_gap"):
                acquisition["discovery_gap"] = gap
                interpretation_outcome = {"status": "evidence_unavailable", "message": gap}
    if acquire is not None and intent is not None and intent.request and intent.request["operation"] == "growth":
        assert intent.issuer is not None
        if growth_initial_source_ids is not None:
            growth_source_ids = set(growth_initial_source_ids)
        elif isinstance(collection, CollectionIndex):
            growth_source_ids = {source["source_id"] for source in collection.manifest["sources"]}
        else:
            try:
                growth_source_ids = {source["source_id"] for source in store.inspect_sources()}
            except StoreMissing:
                growth_source_ids = set()
        growth_years = (intent.request["prior_year"], intent.request["current_year"])
        acquisition_store = (store if growth_acquisition_review_keys is None
                             else store.with_annual_reviews(growth_acquisition_review_keys))
        growth_acquisition, covered_growth_years, growth_issuer_sources, interpretation_outcome = _growth_acquisition(
            acquisition_store, intent.issuer, growth_years, acquire, growth_source_ids,
        )
        if (search_version is None and store.discovery_agents and interpretation_outcome is None):
            # Review the comparative cell in the current 10-K as well as the current
            # cell. An older filing cannot establish the newer filing's reporting basis.
            prior, current = growth_years
            current_source = covered_growth_years.get(current)
            targets = [(current_source, year) for year in (current, prior)] if current_source else []
            if prior in covered_growth_years:
                targets.append((covered_growth_years[prior], prior))
            prepared = set()
            original_keys = {
                key for source in store.inspect_sources(growth_source_ids)
                for key in source.get("annual_disclosure_review_keys", ())
            } if targets else set()
            for source, year in targets:
                preparation_target = (source["source_id"], year)
                if preparation_target in prepared:
                    continue
                if current_source is not None and current_source["source_id"] != source["source_id"]:
                    comparison = assess_growth(
                        store.inspect(current_source["source_id"]), prior, current,
                        equal_length=intent.request.get("equal_length", False),
                    )
                    if comparison["status"] == "ready":
                        continue
                prepared.add(preparation_target)
                source = store.inspect(source["source_id"])
                if any(fact["reporting_period"]["fiscal_year"] == year
                       and fact["status"] == "verified" and has_citable_amount(fact)
                       for fact in annual_revenue_facts(source)):
                    continue
                updated = store.prepare_annual_evidence(source, year, trace=trace)
                if gap_key := updated.get("annual_lookup_gap_key"):
                    if growth_provisional_receipts is None:
                        growth_provisional_receipts = []
                    growth_provisional_receipts.append(
                        {"source_id": source["source_id"], "fiscal_year": year, "gap_key": gap_key},
                    )
                if set(updated.get("annual_disclosure_review_keys", ())) - original_keys:
                    growth_acquisition_review_keys = frozenset(original_keys)
        if growth_acquisition_review_keys is not None:
            growth_acquisition["preparation_input_review_keys"] = sorted(growth_acquisition_review_keys)
            covered_growth_years = {year: store.inspect(source["source_id"])
                                    for year, source in covered_growth_years.items()}
        if growth_provisional_receipts is not None:
            receipt_targets = {
                (covered_growth_years[year]["source_id"], target_year)
                for year in growth_years if year in covered_growth_years
                for target_year in (growth_years if year == growth_years[-1] else (year,))
            }
            for receipt in growth_provisional_receipts:
                if (receipt["source_id"], receipt["fiscal_year"]) not in receipt_targets:
                    raise SourceError("The saved provisional observation does not match the requested growth filings.")
            growth_acquisition["provisional_receipts"] = growth_provisional_receipts
        if growth_initial_source_ids is not None and isinstance(collection, CollectionIndex):
            if growth_source_ids != {source["source_id"] for source in collection.manifest["sources"]}:
                raise SourceError("The saved growth acquisition does not match the collection snapshot.")
    should_build_index = (isinstance(collection, SourceStore)
                          or (search_version is None and (selected_source is not None or growth_acquisition is not None)))
    if should_build_index:
        scope_stage = trace.start("load_scope", {"scope": "collection"}) if trace is not None else ""
        index = CollectionIndex.build(store, growth_source_ids)
        if trace is not None:
            with trace.instrumentation():
                trace.finish(scope_stage, {
                    "snapshot_id": index.manifest["snapshot_id"], "index_version": index.manifest["index_version"],
                    "source_count": len(index.manifest["sources"]), "fact_count": len(index.facts),
                    "parent_count": len(index.manifest["parents"]), "company_count": len(index.companies),
                })
    else:
        assert isinstance(collection, CollectionIndex)
        index = collection
    if use_default_context and growth_issuer_sources:
        context_limit = _reviewed_growth_context_limit(index, growth_issuer_sources)
        if growth_provisional_receipts:
            context_limit = max(context_limit, REVIEWED_GROWTH_CONTEXT_LIMIT)
    if elapsed is None:
        elapsed = _recovery_clock(trace)

    resolve_stage = ""
    if intent is None:
        if trace is not None:
            with trace.instrumentation():
                resolve_stage = trace.start("resolve_request", {"question": question, "scope": "collection"})
        request, clarification = _resolve(index, question)
    else:
        clarification = ""
        if growth_acquisition is not None and interpretation_outcome is None:
            assert intent.issuer is not None and intent.request is not None
            key = _intent_company(index, intent.issuer) or _company_key(intent.issuer)
            request = {**intent.request, "company": index.companies.get(key, intent.issuer), "company_key": key}
        elif interpretation_outcome is None:
            request, interpretation_outcome = _interpreted_request(index, intent, selected_source)
        else:
            request = None
    if index.manifest["index_version"] == "collection-index-v1":
        if request and request["operation"] == "growth":
            request = None
            clarification = LOOKUP_CLARIFICATION
        elif clarification.startswith(LOOKUP_CLARIFICATION):
            clarification = LOOKUP_CLARIFICATION
    if trace is not None:
        with trace.instrumentation():
            trace.finish(resolve_stage, {"request": request, "message": clarification} if request is None
                         else {"request": request})
    result: dict[str, Any] = {"snapshot_id": index.manifest["snapshot_id"], "request": request}
    ranked = []
    selected: list[str] = []
    context: list[dict[str, Any]] | None = None
    lookup_notes: list[str] = []
    actions = None
    initial: list[IndexedFact] = []
    if request is None:
        result.update(interpretation_outcome or {"status": "clarify", "message": clarification})
        if trace is not None:
            reason = result["message"]
            trace.skip("retrieve_evidence", reason)
            trace.skip("check_evidence", reason)
            trace.skip("validate_execute", reason)
    else:
        if trace is not None:
            with trace.instrumentation():
                retrieval_stage = trace.start("retrieve_evidence", {"request": request, "context_limit": context_limit})
        growth = request["operation"] == "growth"
        years = (request["prior_year"], request["current_year"]) if growth else (request["fiscal_year"],)
        words = _words(question)
        for entry in index.facts:
            fact = entry.fact
            reasons = _ineligible(entry)
            if selected_source is not None and entry.source["source_id"] != selected_source["source_id"]:
                reasons.append("different_filing")
            elif selected_source is None and (
                entry.source["source_id"] not in growth_issuer_sources if growth_issuer_sources is not None
                else entry.company != request["company_key"]
            ):
                reasons.append("different_company")
            period = fact["reporting_period"]
            if period["kind"] != "annual" or period["fiscal_year"] not in years:
                reasons.append("different_reporting_period")
            ranked.append((
                {
                    "fact_id": fact["fact_id"], "source_id": fact["source_id"],
                    "parent_table_id": fact["parent_table_id"], "company": fact["company"],
                    "reporting_period": period, "basis": fact["basis"],
                    "raw_amount": fact["raw_amount"], "currency": fact["currency"],
                    "scale": fact["scale"], "status": fact["status"],
                    "value_locator": fact["locators"]["value"],
                    "keyword_score": len(words & entry.terms), "exclusions": reasons,
                },
                entry,
            ))
        ranked.sort(key=lambda item: (
            bool(item[0]["exclusions"]), -item[0]["keyword_score"],
            item[1].fact["comparative"], item[0]["fact_id"],
        ))
        eligible = [entry for candidate, entry in ranked if not candidate["exclusions"]]
        bases = set() if growth else {_observation_signature(entry) for entry in eligible}
        if growth:
            initial = eligible[:min(initial_fact_limit or context_limit, initial_context_limit or context_limit)]
        if trace is not None:
            with trace.instrumentation():
                initial_selection = initial if growth else eligible if len(bases) > 1 else eligible[:1]
                _trace_retrieval(trace, retrieval_stage, ranked, initial_selection, index, years)
                check_stage = trace.start("check_evidence", {
                    "request": request, "checks_requested": "Pinned filing excerpts and comparison requirements",
                }, evidence_refs=[entry.fact["fact_id"] for entry in initial_selection])
        else:
            check_stage = None
        if growth:
            pinned_citations = _PinnedCitations(index.store, legacy_dated_comparison=index.legacy_dated_comparison)
            citations = None if search_version in (LEGACY_GROWTH_VERSION, LEGACY_BOUNDED_VERSION) else pinned_citations
            retain_partial_context = search_version in (None, GROWTH_SEARCH_VERSION, BOUNDED_SEARCH_VERSION)
            repeat_initial_check = False
            if mode != "bounded":
                answer, selected, context = _answer_growth(index, request, initial, context_limit,
                                                           initial_context_limit=initial_context_limit, citations=citations,
                                                           retain_partial_context=retain_partial_context,
                                                           trace=trace, parent_id=check_stage)
                if mode == "auto" and answer["status"] == "evidence_unavailable":
                    mode = "bounded"
                    repeat_initial_check = True
                    elapsed = _recovery_clock(trace)
            if mode == "bounded":
                actions = _GrowthActions(index, request, eligible, budget, elapsed, pinned_citations, trace=trace)
                answer, selected, context = _answer_bounded_growth(
                    index, request, initial, context_limit, actions,
                    initial_context_limit=initial_context_limit, citations=citations,
                    retain_partial_context=retain_partial_context, parent_id=check_stage,
                    repeat_initial_check=repeat_initial_check,
                )
            fallback = None
            if growth_provisional_receipts and answer["status"] == "evidence_unavailable":
                fallback = answer
                provisional_stage = trace.start("validate_execute", {
                    "request": request, "checks_requested": "Original statement observations and comparison basis",
                }, parent_id=actions.trace_parent_id if actions is not None else check_stage) if trace is not None else ""
                provisional_context_limit = context_limit
                if mode != "bounded" and initial_context_limit is not None:
                    provisional_context_limit = min(provisional_context_limit, initial_context_limit)
                if mode != "bounded" and initial_fact_limit == 1:
                    provisional_context_limit = 1
                answer, selected, context = _answer_provisional_growth(
                    store, request, answer, growth_provisional_receipts, covered_growth_years, eligible,
                    provisional_context_limit, pinned_citations, replay=search_version is not None, actions=actions,
                )
                if trace is not None:
                    trace.finish(provisional_stage, {
                        "status": answer["status"], "percent": answer["percent"], "issues": answer["issues"],
                        "disclosure_gaps": answer["disclosure_gaps"],
                    }, evidence_refs=selected)
            if actions is not None:
                assert context is not None
                _finish_bounded_growth_trace(actions, answer, context)
            if store.discovery_agents and store.annual_review_model is not None and search_version is None:
                growth_discovery_gap = _compare_discovery(
                    store, request, answer, trace, check_stage,
                )
            if growth_discovery_gap == "growth_comparable_selection":
                message = "Comparable-period discovery could not ground both calculation operands."
                if fallback is not None:
                    result.update(fallback | {
                        "message": message, "observations": answer["observations"], "issues": [],
                        "disclosure_gaps": answer["disclosure_gaps"], "stop_reason": "growth_comparable_selection",
                        "citations": answer["citations"],
                    })
                else:
                    result.update(status="evidence_unavailable", message=message)
            else:
                result.update(answer)
            if growth_acquisition is not None and result["status"] == "evidence_unavailable" and "issues" in result:
                _growth_filing_gaps(result, growth_acquisition, covered_growth_years, eligible)
        elif not eligible:
            result.update(status="evidence_unavailable", message=(
                f'No verified annual consolidated revenue for {request["company"]} FY{request["fiscal_year"]}.'
            ))
            if selected_source is not None:
                checked_facts = {entry.fact["fact_id"]: entry.fact for entry in index.facts
                                 if entry.source["source_id"] == selected_source["source_id"]
                                 and entry.fact.get("recognition_coverage")}
                selected_source = selected_source | {"facts": [checked_facts.get(fact["fact_id"], fact)
                                                                for fact in selected_source["facts"]]}
            if selected_source is not None and (gap := filing_lookup_gap(selected_source, request["fiscal_year"])):
                source_path = quote(selected_source["source_id"], safe="")
                year = request["fiscal_year"]
                result.update(gap)
                result["citations"] = [
                    citation | {"href": f'/api/sources/{source_path}/lookup/citations/{year}/{quote(citation["id"], safe="")}'}
                    for citation in gap["citations"]
                ]
        else:
            if len(bases) > 1:
                selected = [entry.fact["fact_id"] for entry in eligible]
                result.update(status="conflicting_evidence", message=(
                    "Verified observations disagree on the amount, reporting period, or basis."
                ), alternatives=[{"fact": entry.fact, "citation": _citation(entry)} for entry in eligible])
            else:
                entry = eligible[0]
                selected = [entry.fact["fact_id"]]
                result.update(status="answered", fact=entry.fact, source=entry.source,
                              citations=[_citation(entry)])
                if search_version in (None, LOOKUP_SEARCH_VERSION, PREVIOUS_LOOKUP_VERSION, BOUNDED_SEARCH_VERSION):
                    notes = disclosure_citations([entry.fact], {})
                    if search_version in (None, LOOKUP_SEARCH_VERSION):
                        notes.update(_fiscal_year_discrepancy_citations(entry.fact))
                    lookup_notes = _PinnedCitations(index.store).valid_ids(entry.source["source_id"], notes)
                    result["citations"].extend(_citation(entry, notes[key]) for key in lookup_notes)
                    if missing_notes := notes.keys() - set(lookup_notes):
                        result["unresolved_requirements"] = sorted(missing_notes)
        if trace is not None and check_stage is not None:
            _trace_checks(trace, check_stage, result, eligible, selected, context, lookup_notes)
    if record is not None:
        record.update(
            record_version=RECORD_VERSION,
            search_version=search_version if search_version in (LEGACY_LOOKUP_VERSION, PREVIOUS_LOOKUP_VERSION)
            else LOOKUP_SEARCH_VERSION,
            question=question,
            snapshot=index.manifest, ranked_candidates=[candidate for candidate, _ in ranked],
            selected_evidence_ids=selected, outcome=result,
        )
        if lookup_notes:
            record["selected_note_ids"] = lookup_notes
        if context is not None:
            version = search_version if search_version in GROWTH_SEARCH_VERSIONS else GROWTH_SEARCH_VERSION
            record.update(search_version=version, context_limit=context_limit, selected_context=context)
            if initial_fact_limit is not None:
                record["initial_fact_limit"] = initial_fact_limit
        if mode == "bounded":
            version = search_version if search_version in BOUNDED_SEARCH_VERSIONS else BOUNDED_SEARCH_VERSION
            record.update(search_version=version,
                          context_limit=context_limit,
                          initial_fact_limit=initial_fact_limit, budget=asdict(budget),
                          initial_evidence_ids=[entry.fact["fact_id"] for entry in initial],
                          actions=actions.actions if actions else [], elapsed_ns=actions.elapsed_ns if actions else [])
        if initial_context_limit is not None:
            record["initial_context_limit"] = initial_context_limit
        if intent is not None:
            record["question_interpretation"] = intent.receipt
        if acquisition is not None:
            record["filing_acquisition"] = acquisition
        if growth_acquisition is not None:
            record["growth_filing_acquisition"] = growth_acquisition
        if growth_discovery_gap == "growth_comparable_selection":
            record["growth_discovery_gap"] = growth_discovery_gap
    return result


def _compare_discovery(
    store: SourceStore, request: dict[str, Any], answer: dict[str, Any],
    trace: QuestionTrace | None, parent_id: str | None,
) -> str | None:
    operands = answer.get("operands", [])
    if answer["status"] not in ("calculated", "undefined_zero_baseline", "provisional_growth") or len(operands) != 2:
        skip_agents(("comparable",), "No compatible pair reopened in original filings.",
                    trace=trace, parent_id=parent_id)
        return None
    model = store.annual_review_model
    assert model is not None
    pair = "pair-1"
    references = tuple(operand["fact_id"] for operand in operands)
    candidates = {pair: {"operands": [{
        "fact_id": operand["fact_id"], "period": operand["reporting_period"],
        "basis": operand["basis"], "currency": operand["currency"],
        "locator": operand["locators"]["value"],
    } for operand in operands]}}
    def nominate(_: dict[str, Any]) -> AgentResult:
        selection = choose_reference(
            model, "ask-discover-comparable",
            "Identify the offered pair whose prior and current fiscal years match the requested comparison. "
            "Use the short pair ID in claims. Both operands must use the same currency and reporting basis.",
            request, candidates,
        )
        return replace(selection, references=references) if selection.value == pair else selection

    selected = run_agents([AgentStep("comparable", nominate)], trace=trace, parent_id=parent_id)
    return None if selected["comparable"] == pair else "growth_comparable_selection"


def _replay_quarter(store: SourceStore, record: dict[str, Any]) -> dict[str, Any]:
    question = record["question"]
    try:
        intent = replay_question(question, record.get("question_interpretation"), filing_scope=False)
    except ValueError as exc:
        raise SourceError(str(exc)) from exc
    if not intent.request or intent.request.get("period_type") != "quarter" or intent.issuer is None:
        raise SourceError("The saved collection record must identify a resolved fiscal quarter.")
    saved = record.get("filing_acquisition")
    if not isinstance(saved, dict):
        raise SourceError("The saved collection record has invalid quarterly acquisition evidence.")

    def acquire(store: SourceStore, issuer: str, year: int, quarter: int) -> dict[str, Any]:
        source_hash, cik = saved.get("source_hash"), saved.get("cik")
        if (isinstance(source_hash, str) and re.fullmatch(r"[0-9a-f]{64}", source_hash)
                and saved.get("source_id") == "sha256:" + source_hash
                and (cik is None or (isinstance(cik, str) and re.fullmatch(r"[0-9]{1,10}", cik)))):
            return saved
        outcome = saved.get("outcome")
        if isinstance(outcome, dict) and isinstance(outcome.get("message"), str):
            if outcome.get("status") == "clarify":
                raise FilingAcquisitionError("clarify", outcome["message"])
            if outcome.get("status") == "evidence_unavailable":
                raise FilingAcquisitionError("evidence_unavailable", outcome["message"])
        raise SourceError("The saved collection record has invalid quarterly acquisition evidence.")

    reproduced: dict[str, Any] = {}
    result = _ask_quarter(store, question, intent, acquire, reproduced, None, replay=True)
    if _fingerprint(reproduced) != _fingerprint(record):
        raise SourceError("The saved collection validation record does not match the replayed run.")
    return result


def _replay_growth_acquisition(
    saved: object, source_ids: set[str],
) -> tuple[set[str], AcquireFiling]:
    invalid = "The saved collection record has invalid growth acquisition evidence."
    if not isinstance(saved, dict) or not isinstance(saved.get("initial_source_ids"), list):
        raise SourceError(invalid)
    initial = saved["initial_source_ids"]
    if any(not isinstance(source_id, str) or source_id not in source_ids for source_id in initial):
        raise SourceError(invalid)
    attempts = saved.get("attempts")
    if not isinstance(attempts, list) or len(attempts) > 2:
        raise SourceError(invalid)
    recorded = iter(attempts)

    def acquire(store: SourceStore, issuer: str, fiscal_year: int) -> dict[str, Any]:
        attempt = next(recorded, None)
        if not isinstance(attempt, dict) or attempt.get("fiscal_year") != fiscal_year:
            raise SourceError(invalid)
        source_id = attempt.get("source_id")
        if isinstance(source_id, str) and source_id in source_ids:
            if source := validate_acquired_filing(store, source_id, issuer, fiscal_year):
                return source
            raise SourceError("The saved growth filing does not match the replayed issuer and fiscal year.")
        outcome = attempt.get("outcome")
        if isinstance(outcome, dict) and isinstance(outcome.get("message"), str):
            if outcome.get("status") == "clarify":
                raise FilingAcquisitionError("clarify", outcome["message"])
            if outcome.get("status") == "evidence_unavailable":
                raise FilingAcquisitionError("evidence_unavailable", outcome["message"])
        raise SourceError(invalid)

    return set(initial), acquire


def replay_collection(store: SourceStore, record: object) -> dict[str, Any]:
    if (not isinstance(record, dict) or record.get("record_version") != RECORD_VERSION
            or record.get("search_version") not in (LEGACY_LOOKUP_VERSION, PREVIOUS_LOOKUP_VERSION,
                                                   LOOKUP_SEARCH_VERSION, QUARTERLY_SEARCH_VERSION,
                                                    *GROWTH_SEARCH_VERSIONS, *BOUNDED_SEARCH_VERSIONS)
            or not isinstance(record.get("question"), str)):
        raise SourceError("Unsupported collection validation record.")
    if record["search_version"] == QUARTERLY_SEARCH_VERSION:
        return _replay_quarter(store, record)
    limit = record.get("context_limit", GROWTH_CONTEXT_LIMIT)
    manifest = record.get("snapshot")
    if not isinstance(manifest, dict) or not isinstance(manifest.get("sources"), list):
        raise SourceError("The collection validation record must identify its source snapshot.")
    source_ids = set()
    annual_review_keys: set[str] = set()
    for source in manifest["sources"]:
        if not isinstance(source, dict) or not isinstance(source.get("source_id"), str):
            raise SourceError("The collection validation record contains an invalid source identity.")
        source_ids.add(source["source_id"])
        keys = source.get("annual_disclosure_review_keys", [])
        if not isinstance(keys, list) or any(not isinstance(key, str) or not re.fullmatch(r"[a-f0-9]{64}", key)
                                             for key in keys):
            raise SourceError("The collection validation record contains an invalid disclosure review identity.")
        annual_review_keys.update(keys)
    store = store.with_annual_reviews(frozenset(annual_review_keys))
    index = CollectionIndex.build(store, source_ids)
    if manifest.get("index_version") == "collection-index-v1" and record["search_version"] == LEGACY_LOOKUP_VERSION:
        legacy_manifest = {
            key: value for key, value in index.manifest.items() if key not in ("snapshot_id", "comparison_hash")
        }
        legacy_manifest["index_version"] = "collection-index-v1"
        index = replace(index, manifest={"snapshot_id": "sha256:" + _fingerprint(legacy_manifest), **legacy_manifest})
    elif _fingerprint(index.manifest) != _fingerprint(manifest):
        index = CollectionIndex.build(store, source_ids, legacy_original_comparison=True)
        if _fingerprint(index.manifest) != _fingerprint(manifest):
            index = CollectionIndex.build(store, source_ids, legacy_dated_comparison=True,
                                          legacy_original_comparison=True)
    if _fingerprint(index.manifest) != _fingerprint(manifest):
        raise SourceError("The saved collection snapshot does not match the reproduced index or versions.")
    intent = None
    acquire: AcquireFiling | None = None
    growth_initial_source_ids = None
    growth_acquisition_review_keys = None
    growth_provisional_receipts = None
    if "question_interpretation" in record:
        try:
            intent = replay_question(record["question"], record["question_interpretation"], filing_scope=False)
        except ValueError as exc:
            raise SourceError(str(exc)) from exc
        if "filing_acquisition" in record:
            saved_acquisition = record["filing_acquisition"]

            def acquire_saved_lookup(store: SourceStore, issuer: str, fiscal_year: int) -> dict[str, Any]:
                if isinstance(saved_acquisition, dict):
                    source_id = saved_acquisition.get("source_id")
                    if isinstance(source_id, str) and source_id in source_ids:
                        if source := validate_acquired_filing(store, source_id, issuer, fiscal_year):
                            if "annual_lookup_gap_key" in saved_acquisition:
                                gap_key = saved_acquisition["annual_lookup_gap_key"]
                                if not isinstance(gap_key, str) or not re.fullmatch(r"[a-f0-9]{64}", gap_key):
                                    raise SourceError("The saved filing acquisition has an invalid annual lookup gap identity.")
                                return source | {"annual_lookup_gap_key": gap_key}
                            gap = saved_acquisition.get("discovery_gap")
                            return source | {"ask_discovery_gap": gap} if isinstance(gap, str) and gap else source
                        raise SourceError("The saved filing does not match the replayed issuer and fiscal year.")
                    outcome = saved_acquisition.get("outcome")
                    if isinstance(outcome, dict) and isinstance(outcome.get("message"), str):
                        if outcome.get("status") == "clarify":
                            raise FilingAcquisitionError("clarify", outcome["message"])
                        if outcome.get("status") == "evidence_unavailable":
                            raise FilingAcquisitionError("evidence_unavailable", outcome["message"])
                raise SourceError("The saved collection record has invalid filing acquisition evidence.")
            acquire = acquire_saved_lookup
    if "growth_filing_acquisition" in record:
        if (intent is None or intent.request is None or intent.request["operation"] != "growth"
                or "filing_acquisition" in record):
            raise SourceError("The saved growth acquisition must identify a resolved annual growth question.")
        saved_growth = record["growth_filing_acquisition"]
        growth_initial_source_ids, acquire = _replay_growth_acquisition(saved_growth, source_ids)
        if "provisional_receipts" in saved_growth:
            receipts = saved_growth["provisional_receipts"]
            if (not isinstance(receipts, list) or not 1 <= len(receipts) <= 3
                    or any(not isinstance(item, dict)
                           or set(item) != {"source_id", "fiscal_year", "gap_key"}
                           or not isinstance(item["source_id"], str) or item["source_id"] not in source_ids
                           or type(item["fiscal_year"]) is not int
                           or not isinstance(item["gap_key"], str) or not re.fullmatch(r"[a-f0-9]{64}", item["gap_key"])
                           for item in receipts)
                    or len({(item["source_id"], item["fiscal_year"]) for item in receipts}) != len(receipts)):
                raise SourceError("The saved growth acquisition has an invalid provisional observation identity.")
            growth_provisional_receipts = receipts
        if "preparation_input_review_keys" in saved_growth:
            keys = saved_growth["preparation_input_review_keys"]
            if not isinstance(keys, list) or any(not isinstance(key, str) or key not in annual_review_keys for key in keys):
                raise SourceError("The saved growth acquisition has an invalid disclosure review identity.")
            growth_acquisition_review_keys = frozenset(keys)

    reproduced: dict[str, Any] = {}
    initial_fact_limit = record.get("initial_fact_limit")
    initial_context_limit = record.get("initial_context_limit")
    version = record["search_version"]
    if version in BOUNDED_SEARCH_VERSIONS:
        budget_data = record.get("budget")
        checkpoints = record.get("elapsed_ns")
        if (not isinstance(budget_data, dict) or set(budget_data) != {"max_calls", "max_seconds"}
                or not isinstance(checkpoints, list)
                or any(type(value) is not int or value < 0 for value in checkpoints)
                or checkpoints != sorted(checkpoints)):
            raise SourceError("The saved collection budget or elapsed time checkpoints are invalid.")
        times = iter(checkpoints)

        def elapsed() -> int:
            try:
                value: int = next(times)
                return value
            except StopIteration as exc:
                raise SourceError("The saved collection validation record is missing an elapsed time checkpoint.") from exc

        budget = RecoveryBudget(budget_data["max_calls"], budget_data["max_seconds"])
        result = _ask_collection(index, record["question"], reproduced, limit, initial_fact_limit, "bounded", budget,
                                 elapsed, initial_context_limit=initial_context_limit, search_version=version,
                                 intent=intent, acquire=acquire, growth_initial_source_ids=growth_initial_source_ids,
                                 growth_discovery_gap=record.get("growth_discovery_gap"),
                                 growth_acquisition_review_keys=growth_acquisition_review_keys,
                                 growth_provisional_receipts=growth_provisional_receipts)
    else:
        result = _ask_collection(index, record["question"], reproduced, limit, initial_fact_limit, "one-pass",
                                 RecoveryBudget(), lambda: 0, initial_context_limit=initial_context_limit,
                                 search_version=version, intent=intent, acquire=acquire,
                                 growth_initial_source_ids=growth_initial_source_ids,
                                 growth_discovery_gap=record.get("growth_discovery_gap"),
                                 growth_acquisition_review_keys=growth_acquisition_review_keys,
                                 growth_provisional_receipts=growth_provisional_receipts)
    if _fingerprint(reproduced) != _fingerprint(record):
        raise SourceError("The saved collection validation record does not match the replayed run.")
    return result
