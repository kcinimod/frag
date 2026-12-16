"""Resolve a requested fiscal quarter to a preserved original SEC filing."""

import re
from typing import Any

from frag.dated_revenue import _cover
from frag.filing_acquisition import FilingAcquisitionError, review_filing_selection
from frag.income_html import StatementHTML
from frag.quarterly_revenue import quarterly_cover_period_end_document
from frag.sec import (
    EdgarIssuerAmbiguous, FilingMatch, fetch_edgar_original, filing_metadata, issuer_name_key,
    resolve_edgar_issuer, search_edgar_quarterly_filings,
)
from frag.store import SourceError, SourceStore, StoreMissing
from frag.trace import QuestionTrace


def acquire_quarterly_filing(
    store: SourceStore, issuer: str, fiscal_year: int, fiscal_quarter: int, *,
    user_agent: str | None = None, trace: QuestionTrace | None = None,
) -> dict[str, Any]:
    """Reuse or preserve the original that establishes the requested fiscal quarter."""
    stage = trace.start("acquire_filing", {
        "issuer": issuer, "fiscal_year": fiscal_year, "fiscal_quarter": fiscal_quarter,
    }) if trace is not None else ""
    try:
        source, reused = _acquire(store, issuer.strip(), fiscal_year, fiscal_quarter, user_agent)
        review_filing_selection(
            store, source, reused, {"issuer": issuer, "fiscal_year": fiscal_year, "fiscal_quarter": fiscal_quarter},
            trace, stage,
        )
    except FilingAcquisitionError as error:
        if trace is not None:
            trace.finish(stage, {"status": error.status, "message": str(error)}, failed=True)
        raise
    if trace is not None:
        identity = ("source_id", "source_hash", "source_url", "accession", "company", "filing_date", "form", "cik")
        trace.finish(stage, {
            "status": "reused" if reused else "downloaded",
            **{field: source.get(field) for field in identity},
        }, evidence_refs=[source["source_id"]])
    return source


def _acquire(
    store: SourceStore, issuer: str, fiscal_year: int, fiscal_quarter: int, user_agent: str | None,
) -> tuple[dict[str, Any], bool]:
    if (not issuer_name_key(issuer) or type(fiscal_year) is not int or not 1000 <= fiscal_year <= 9999
            or type(fiscal_quarter) is not int or not 1 <= fiscal_quarter <= 4):
        raise FilingAcquisitionError("clarify", "Provide one issuer, a four-digit fiscal year, and a quarter from Q1 to Q4.")
    period = f"{issuer} Q{fiscal_quarter} FY{fiscal_year}"
    try:
        ciks, saved_quarters = _saved_candidates(store, issuer, fiscal_year, fiscal_quarter)
        if len(ciks) > 1:
            raise FilingAcquisitionError("clarify", f"More than one preserved issuer matches {issuer}. Provide a ticker or CIK.")
        cik = next(iter(ciks)) if ciks else resolve_edgar_issuer(issuer, user_agent).zfill(10)
        saved = saved_quarters.get(cik, [])
        if len(saved) > 1:
            raise FilingAcquisitionError("clarify", f"More than one preserved filing covers {period}. Open the intended filing.")
        if saved:
            return saved[0] | {"cik": cik}, True
        source, reused = _fetch_quarter(store, cik, fiscal_year, fiscal_quarter, period, user_agent)
        return source | {"cik": cik}, reused
    except FilingAcquisitionError:
        raise
    except EdgarIssuerAmbiguous as error:
        raise FilingAcquisitionError("clarify", str(error)) from error
    except (OSError, SourceError) as error:
        raise FilingAcquisitionError("evidence_unavailable", str(error)) from error


def _cover_document(original: bytes) -> StatementHTML | None:
    try:
        html = original.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None
    document = StatementHTML(inventory=True)
    document.feed(html)
    document.close()
    return document


def _issuer_matches(document: StatementHTML, cik: str, issuer: str) -> bool:
    name = _cover(document, "entityregistrantname")
    symbols = {fact.text.casefold() for fact in document.cover_facts.get("dei:tradingsymbol", ())}
    return bool(name) and (
        issuer_name_key(issuer) == issuer_name_key(name)
        or issuer.casefold() in (symbols - {"none", "n/a"})
        or bool(re.fullmatch(r"[0-9]{1,10}", issuer) and issuer.zfill(10) == cik)
    )


def _saved_candidates(
    store: SourceStore, issuer: str, fiscal_year: int, fiscal_quarter: int,
) -> tuple[set[str], dict[str, list[dict[str, Any]]]]:
    try:
        sources = store.inspect_sources()
    except StoreMissing:
        return set(), {}
    ciks: set[str] = set()
    quarters: dict[str, list[dict[str, Any]]] = {}
    for source in sources:
        if source["provenance"]["kind"] == "synthetic" or source["form"] not in (None, "10-K", "10-Q"):
            continue
        _, original = store.inspect_with_original(source["source_id"])
        document = _cover_document(original)
        if document is None:
            continue
        form = _cover(document, "documenttype")
        cik = _cover(document, "entitycentralindexkey")
        if (form not in ("10-K", "10-Q") or source["form"] not in (None, form)
                or not re.fullmatch(r"[0-9]{10}", cik) or not int(cik)):
            continue
        if _issuer_matches(document, cik, issuer):
            ciks.add(cik)
        if quarterly_cover_period_end_document(document, fiscal_year=fiscal_year, fiscal_quarter=fiscal_quarter, cik=cik):
            quarters.setdefault(cik, []).append(source)
    return ciks, quarters


def _fetch_quarter(
    store: SourceStore, cik: str, fiscal_year: int, fiscal_quarter: int, period: str, user_agent: str | None,
) -> tuple[dict[str, Any], bool]:
    matched: list[tuple[FilingMatch, bytes, dict[str, Any] | None]] = []
    candidates = search_edgar_quarterly_filings(cik, fiscal_year, fiscal_quarter, user_agent)
    for candidate in candidates:
        cached = store.inspect_download(candidate.source_url)
        if cached is None:
            original = fetch_edgar_original(candidate.source_url, user_agent)
        else:
            _, original = store.inspect_with_original(cached["source_id"])
        document = _cover_document(original)
        if document is None:
            continue
        end = quarterly_cover_period_end_document(document, fiscal_year=fiscal_year, fiscal_quarter=fiscal_quarter, cik=cik)
        if end is not None and (candidate.report_date is None or candidate.report_date == end.isoformat()):
            matched.append((candidate, original, cached))
    if len(matched) > 1:
        raise FilingAcquisitionError("clarify", f"More than one SEC filing covers {period}. Open the intended filing.")
    if not matched:
        form = "10-K" if fiscal_quarter == 4 else "10-Q"
        raise FilingAcquisitionError("evidence_unavailable", f"Could not verify an original SEC {form} for {period}.")
    candidate, original, cached = matched[0]
    if cached is not None:
        return cached, True
    return store.ingest_bytes(original, provenance="sec_download", metadata=filing_metadata(candidate)), False
