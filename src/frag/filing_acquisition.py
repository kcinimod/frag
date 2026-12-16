"""Resolve a requested annual period to a preserved original SEC filing."""

import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import date
from hashlib import sha256
from typing import Any, Literal

from frag.annual_periods import _direct_name_pairs, _prose_batches
from frag.dated_revenue import _cover, _original_cover_end, _statement_fiscal_focus
from frag.growth import annual_revenue_facts
from frag.income_html import UnsupportedLayout
from frag.revenue_selection import filing_inventory
from frag.sec import (
    EdgarIssuerAmbiguous, FilingMatch, fetch_edgar_original, filing_metadata, issuer_name_key,
    resolve_edgar_issuer, search_edgar_annual_filings,
)
from frag.store import SourceError, SourceStore, StoreMissing
from frag.trace import QuestionTrace
from frag.verification import inspect_revenue


class FilingAcquisitionError(SourceError):
    def __init__(self, status: Literal["clarify", "evidence_unavailable"], message: str) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class AnnualCover:
    cik: str
    issuer: str
    symbols: frozenset[str]
    period_end: date
    tagged_fiscal_year: int | None
    named_fiscal_years: frozenset[int]

    def matches(self, issuer: str) -> bool:
        return bool(
            (issuer.isascii() and issuer.isdecimal() and issuer.zfill(10) == self.cik)
            or issuer.casefold() in self.symbols
            or issuer_name_key(issuer) == issuer_name_key(self.issuer)
        )


def _annual_cover(original: bytes) -> AnnualCover | None:
    try:
        inventory = filing_inventory(original)
    except UnicodeDecodeError:
        return None
    document = inventory.document
    cik = _cover(document, "entitycentralindexkey")
    issuer = _cover(document, "entityregistrantname")
    period_end = _original_cover_end(document)
    if (
        _cover(document, "documenttype") != "10-K" or not re.fullmatch(r"[0-9]{10}", cik)
        or not int(cik) or not issuer or period_end is None
    ):
        return None
    try:
        focus = _statement_fiscal_focus(document, cik, period_end)
    except UnsupportedLayout:
        focus = None
    symbols = frozenset(value.text.casefold() for value in document.cover_facts.get("dei:tradingsymbol", ()))
    names: set[int] = set()
    for batch in _prose_batches(inventory, {period_end}):
        for reference in batch.values():
            if reference.other_entity_scope:
                continue
            names.update(year for end, year in _direct_name_pairs(reference.text) if end == period_end)
    return AnnualCover(cik, issuer, symbols, period_end, int(focus.text) if focus is not None else None, frozenset(names))


def _current_year(cover: AnnualCover, facts: list[dict[str, Any]]) -> int | None:
    named = cover.named_fiscal_years | {
        fact["reporting_period"]["fiscal_year"] for fact in facts
        if not fact["comparative"] and fact["status"] == "verified"
        and fact["reporting_period"]["end"] == cover.period_end.isoformat()
    }
    if named:
        return next(iter(named)) if len(named) == 1 else None
    return cover.tagged_fiscal_year


def _saved_annual_sources(store: SourceStore, source_ids: set[str] | None = None) -> list[dict[str, Any]]:
    try:
        sources = store.inspect_sources(source_ids)
    except StoreMissing:
        if source_ids:
            raise
        return []
    return [source for source in sources
            if source["provenance"]["kind"] != "synthetic" and source["form"] in (None, "10-K")]


def _cached_coverages(
    store: SourceStore, sources: list[dict[str, Any]],
) -> list[tuple[AnnualCover | None, dict[str, Any]]]:
    coverages = []
    for source in sources:
        _, original = store.inspect_with_original(source["source_id"])
        coverages.append((_annual_cover(original), source))
    return coverages


def _one_cached(
    candidates: Sequence[tuple[AnnualCover | None, dict[str, Any]]], issuer: str, fiscal_year: int,
    *, include_reporting_periods: bool = False,
) -> dict[str, Any] | None:
    if len({cover.cik for cover, _ in candidates if cover is not None}) > 1:
        raise FilingAcquisitionError("clarify", f"More than one preserved issuer matches {issuer}. Provide a ticker or CIK.")
    current = []
    comparative = []
    for cover, source in candidates:
        facts = annual_revenue_facts(source)
        current_year = _current_year(cover, facts) if cover is not None else next(
            (fact["reporting_period"]["fiscal_year"] for fact in facts if not fact["comparative"]), None,
        )
        if current_year == fiscal_year:
            current.append(source)
        elif (include_reporting_periods
              and str(fiscal_year) in (source.get("statement_periods") or {}).get("period_headers", {})) or any(
            (include_reporting_periods or (fact["comparative"] and fact["status"] == "verified"))
            and fact["reporting_period"]["fiscal_year"] == fiscal_year
            for fact in facts
        ):
            comparative.append(source)
    if len(current) > 1:
        raise FilingAcquisitionError(
            "clarify", f"More than one preserved 10-K reports {issuer} FY{fiscal_year}. Open the intended filing.",
        )
    if current:
        return current[0]
    if len(comparative) > 1:
        raise FilingAcquisitionError(
            "clarify", f"More than one preserved 10-K includes {issuer} FY{fiscal_year}. Open the intended filing.",
        )
    return comparative[0] if comparative else None


def saved_growth_filings(
    store: SourceStore, issuer: str, years: tuple[int, int], source_ids: set[str],
) -> tuple[dict[int, dict[str, Any]], set[str] | None]:
    """Check both annual periods against saved originals without an EDGAR request."""
    coverages = _cached_coverages(store, _saved_annual_sources(store, source_ids))
    matching_covers = [cover for cover, _ in coverages if cover is not None and cover.matches(issuer)]
    ciks = {cover.cik for cover in matching_covers}
    if len(ciks) > 1:
        raise FilingAcquisitionError("clarify", f"More than one preserved issuer matches {issuer}. Provide a ticker or CIK.")
    names = {issuer_name_key(issuer), *(issuer_name_key(cover.issuer) for cover in matching_covers)}
    candidates = [
        (cover, source) for cover, source in coverages
        if (cover.cik in ciks if cover is not None else any(
            issuer_name_key(fact["company"] or "") in names for fact in annual_revenue_facts(source)
        ))
    ]
    selected = {
        year: source for year in years
        if (source := _one_cached(candidates, issuer, year, include_reporting_periods=True)) is not None
    }
    if not candidates:
        return selected, None
    return selected, {source["source_id"] for _, source in candidates}


def _fetch_annual_filing(
    store: SourceStore, cik: str, issuer: str, fiscal_year: int, user_agent: str | None,
) -> tuple[dict[str, Any], bool, AnnualCover | None]:
    matched: list[tuple[FilingMatch, bytes, dict[str, Any] | None, AnnualCover]] = []
    for candidate in search_edgar_annual_filings(cik, fiscal_year, user_agent):
        cached = store.inspect_download(candidate.source_url)
        if cached is None:
            original = fetch_edgar_original(candidate.source_url, user_agent)
        else:
            _, original = store.inspect_with_original(cached["source_id"])
        cover = _annual_cover(original)
        if cover is None or cover.cik != cik.zfill(10) or (
            candidate.report_date is not None and candidate.report_date != cover.period_end.isoformat()
        ):
            continue
        if cached is None:
            digest = sha256(original).hexdigest()
            source = asdict(filing_metadata(candidate)) | {
                "source_id": f"sha256:{digest}", "source_hash": digest, "provenance": {"kind": "sec_download"},
            }
            facts = annual_revenue_facts(source | inspect_revenue(original, source))
        else:
            facts = annual_revenue_facts(cached)
        if _current_year(cover, facts) == fiscal_year:
            matched.append((candidate, original, cached, cover))
    if len(matched) > 1:
        raise FilingAcquisitionError(
            "clarify", f"More than one SEC 10-K reports {issuer} FY{fiscal_year}. Open the intended filing.",
        )
    if not matched:
        raise FilingAcquisitionError(
            "evidence_unavailable", f"Could not verify an original SEC 10-K for {issuer} FY{fiscal_year}.",
        )
    candidate, original, cached, cover = matched[0]
    if cached is not None:
        return cached, True, None
    source = store.ingest_bytes(original, provenance="sec_download", metadata=filing_metadata(candidate))
    return source, False, cover


def acquire_annual_filing(
    store: SourceStore, issuer: str, fiscal_year: int, user_agent: str | None, *, trace: QuestionTrace | None = None,
) -> dict[str, Any]:
    """Reuse a matching original or acquire the 10-K that covers the requested year."""
    stage = trace.start("acquire_filing", {"issuer": issuer, "fiscal_year": fiscal_year}) if trace else ""
    try:
        source, reused, cover = _acquire_annual_filing(store, issuer, fiscal_year, user_agent)
        review_filing_selection(
            store, source, reused, {"issuer": issuer, "fiscal_year": fiscal_year}, trace, stage, annual_cover=cover,
        )
    except FilingAcquisitionError as error:
        if trace is not None:
            trace.finish(stage, {"status": error.status, "message": str(error)}, failed=True)
        raise
    if trace is not None:
        identity = ("source_id", "source_hash", "accession", "company", "filing_date", "form")
        trace.finish(stage, {
            "status": "reused" if reused else "downloaded",
            **{field: source.get(field) for field in identity},
        })
    return source


def review_filing_selection(
    store: SourceStore, source: dict[str, Any], reused: bool, request: dict[str, Any],
    trace: QuestionTrace | None, parent_id: str, *, annual_cover: AnnualCover | None = None,
) -> None:
    """Have the filing agent identify the eligible original before downstream discovery."""
    if not store.discovery_agents:
        return
    from frag.ask_agents import AgentResult, AgentStep, choose_reference, run_agents

    source_id = source["source_id"]
    fields = ("accession", "company", "filing_date", "form", "source_hash", "cik")
    model = store.annual_review_model

    def choose(_: dict[str, Any]) -> AgentResult:
        if reused:
            return AgentResult(source_id, "reused", (source_id,))
        if model is None:
            return AgentResult(None, "failed", details={"reason": "local_model_unavailable"})
        candidate = {field: source.get(field) for field in fields}
        instructions = (
            "Choose the preserved original SEC filing for the requested reporting issuer and period. "
            "Issuer identity and fiscal coverage of the offered filing were checked against its original cover."
        )
        if annual_cover is not None:
            candidate.update({
                "cik": annual_cover.cik, "issuer": annual_cover.issuer,
                "trading_symbols": sorted(annual_cover.symbols),
                "period_end": annual_cover.period_end.isoformat(),
                "checked_fiscal_year": request["fiscal_year"],
            })
            instructions += " Nominate the offered original when the checked issuer and fiscal year support the request."
        candidates = {source_id: candidate}
        selection = choose_reference(model, "ask-discover-filing", instructions, request, candidates)
        if (selection.status == "no_evidence" and annual_cover is not None
                and annual_cover.matches(request["issuer"]) and annual_cover.period_end.year != request["fiscal_year"]):
            # Fiscal names and calendar dates can differ on an original 10-K cover.
            return choose_reference(
                model, "ask-discover-filing-fiscal-name",
                "Match the requested issuer to the original issuer name, CIK, or trading symbols. "
                "Match the requested fiscal year to checked_fiscal_year, the verified designation for this "
                "original filing. A fiscal year may end in the next calendar year. The period end and filing "
                "date are calendar dates and do not override that fiscal designation.",
                request, candidates,
            )
        return selection

    selected = run_agents((AgentStep("filing", choose),), trace=trace, parent_id=parent_id)
    if selected["filing"] != source_id:
        raise FilingAcquisitionError("evidence_unavailable", "The filing agent could not select the verified original.")


def _acquire_annual_filing(
    store: SourceStore, issuer: str, fiscal_year: int, user_agent: str | None,
) -> tuple[dict[str, Any], bool, AnnualCover | None]:
    issuer = issuer.strip()
    if not issuer or not issuer_name_key(issuer) or type(fiscal_year) is not int or not 1000 <= fiscal_year <= 9999:
        raise FilingAcquisitionError("clarify", "Provide one issuer and a four-digit fiscal year.")
    try:
        coverages = [(cover, source) for cover, source in _cached_coverages(store, _saved_annual_sources(store))
                     if cover is not None]
        identified = [(cover, source) for cover, source in coverages if cover.matches(issuer)]
        if cached := _one_cached(identified, issuer, fiscal_year):
            return cached, True, None
        if identified:
            cik = identified[0][0].cik
        else:
            cik = resolve_edgar_issuer(issuer, user_agent).zfill(10)
            if cached := _one_cached(
                [(cover, source) for cover, source in coverages if cover.cik == cik], issuer, fiscal_year,
            ):
                return cached, True, None
        return _fetch_annual_filing(store, cik, issuer, fiscal_year, user_agent)
    except FilingAcquisitionError:
        raise
    except EdgarIssuerAmbiguous as exc:
        raise FilingAcquisitionError("clarify", str(exc)) from exc
    except (OSError, SourceError) as exc:
        raise FilingAcquisitionError("evidence_unavailable", str(exc)) from exc


def validate_acquired_filing(
    store: SourceStore, source_id: str, issuer: str, fiscal_year: int,
) -> dict[str, Any] | None:
    """Recheck a saved selection against its original without contacting EDGAR."""
    source, original = store.inspect_with_original(source_id)
    if source["provenance"]["kind"] == "synthetic":
        return None
    cover = _annual_cover(original)
    if cover is None or not cover.matches(issuer.strip()):
        return None
    return _one_cached([(cover, source)], issuer, fiscal_year)
