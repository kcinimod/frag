"""Same-origin localhost API and built browser assets for the source inspector."""

import os
import sqlite3
from collections.abc import Callable, Iterator
from dataclasses import asdict
from functools import partial
from pathlib import Path
from queue import SimpleQueue
from threading import Thread
from time import perf_counter
from typing import Any, Literal, cast

from flask import Flask, Response, jsonify, request
from werkzeug.exceptions import RequestEntityTooLarge

from frag.citations import FISCAL_CALENDAR_CITATION, citation_text
from frag.collection import annual_lookup_gap_excerpt, ask_collection, collection_excerpt, quarterly_excerpt
from frag.filing_claims import Model
from frag.filing_acquisition import acquire_annual_filing
from frag.growth import calculate_growth
from frag.local_model import propose_lookup, propose_question
from frag.lookup import Planner, ask_revenue, lookup_citation
from frag.quarterly_acquisition import acquire_quarterly_filing
from frag.revenue_intent import read_clarification_context
from frag.sec import download_edgar_filing, download_microsoft_filing, search_edgar_filings
from frag.store import (
    SourceConflict,
    SourceError,
    SourceMetadata,
    SourceNotFound,
    SourceStore,
    StoreMissing,
)
from frag.trace import VERSION, QuestionTrace, result_details


TraceMode = Literal["stream", "completed"]


def _trace_mode(value: object) -> TraceMode | None:
    if value is None:
        return None
    if value in ("stream", "completed"):
        return value
    raise SourceError("Choose a streamed or completed question trace.")


def _question_response(
    app: Flask, run: Callable[[QuestionTrace | None], dict[str, Any]], trace_mode: TraceMode | None, *,
    clock: Callable[[], float], question: str, scope: str, mode: str, source_id: str | None = None,
) -> Response:
    def execute(trace: QuestionTrace) -> tuple[dict[str, Any], int]:
        try:
            result = run(trace)
            stage = trace.start("return_outcome", {"status": result["status"]})
            details, references = result_details(result)
            trace.finish(stage, details, evidence_refs=references)
        except (StoreMissing, SourceNotFound):
            message, status = "The preserved source is unavailable.", 404
        except SourceConflict:
            message, status = "The preserved evidence has a source conflict.", 409
        except SourceError:
            message, status = "FRAG could not read the preserved evidence for this question.", 400
        except Exception:
            app.logger.exception("Question execution failed")
            message, status = "FRAG could not complete the question.", 500
        else:
            trace.end(outcome=result)
            return result, 200
        trace.end(error=message)
        return {"error": message}, status

    def recorder(emit: Callable[[dict[str, Any]], None]) -> QuestionTrace:
        return QuestionTrace(emit, clock, question=question, scope=scope, mode=mode, source_id=source_id)

    if trace_mode == "stream":
        events: SimpleQueue[dict[str, Any] | None] = SimpleQueue()
        trace = recorder(events.put)

        def produce() -> None:
            try:
                execute(trace)
            finally:
                events.put(None)

        def stream() -> Iterator[str]:
            # The producer can wait on the local model while WSGI flushes earlier records.
            Thread(target=produce, name="frag-question", daemon=True).start()
            while (event := events.get()) is not None:
                yield app.json.dumps(event, separators=(",", ":"), sort_keys=False) + "\n"
                if event["type"] == "terminal":
                    return

        return Response(stream(), mimetype="application/x-ndjson", headers={
            "Cache-Control": "no-store", "X-Accel-Buffering": "no", "X-Content-Type-Options": "nosniff",
        })
    if trace_mode == "completed":
        completed: list[dict[str, Any]] = []
        result, status = execute(recorder(completed.append))
        response = jsonify({**result, "explorer_trace": {"version": VERSION, "events": completed}})
        response.status_code = status
    else:
        response = jsonify(run(None))
    response.headers["Cache-Control"] = "no-store"
    return response


def create_app(
    store: SourceStore, assets: Path, *, planner: Planner = propose_lookup,
    intent_model: Planner | None = propose_question,
    trace_clock: Callable[[], float] = perf_counter,
    recognition_model: Model | None = None, recognition_model_id: str = "",
    annual_review_model: Model | None = None,
    discovery_agents: bool = False,
) -> Flask:
    if recognition_model is not None or annual_review_model is not None or discovery_agents:
        store = SourceStore(store.root, recognition_model=recognition_model, recognition_model_id=recognition_model_id,
                            annual_review_model=annual_review_model, discovery_agents=discovery_agents)
    app = Flask(__name__, static_folder=str(assets.resolve()), static_url_path="")
    app.config.update(TRUSTED_HOSTS=["localhost", "127.0.0.1"], MAX_CONTENT_LENGTH=32 * 1024 * 1024)

    @app.get("/")
    @app.get("/sources")
    @app.get("/traces")
    def index() -> Response:
        return app.send_static_file("index.html")

    @app.get("/api/sources")
    def list_sources() -> Response:
        try:
            return jsonify(store.inspect())
        except StoreMissing:
            return jsonify(source_count=0, sources=[])

    @app.get("/api/sources/<source_id>")
    def inspect_source(source_id: str) -> Response:
        return jsonify(store.inspect(source_id))

    @app.post("/api/collection/lookup")
    def collection_lookup() -> Response | tuple[Response, int]:
        if request.headers.get("X-Frag-Ask") != "1":
            return jsonify(error="Search requires the local FRAG workspace."), 403
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not isinstance(data.get("question"), str):
            raise SourceError("Enter a question about the preserved collection.")
        question, mode = data["question"], data.get("mode", "one-pass")
        trace_mode = _trace_mode(data.get("trace"))
        try:
            clarification_context = read_clarification_context(data.get("clarification_context", []))
        except ValueError as exc:
            raise SourceError(str(exc)) from exc
        if clarification_context and intent_model is None:
            raise SourceError("A local question model is required to continue a clarification.")
        if trace_mode and mode not in ("one-pass", "bounded", "auto"):
            raise SourceError("Choose one-pass or bounded collection retrieval.")

        user_agent = os.environ.get("SEC_USER_AGENT")

        def run(trace: QuestionTrace | None) -> dict[str, Any]:
            return ask_collection(
                store, question, mode=mode, trace=trace, intent_model=intent_model,
                acquire=partial(acquire_annual_filing, user_agent=user_agent, trace=trace),
                acquire_quarter=partial(acquire_quarterly_filing, user_agent=user_agent, trace=trace),
                clarification_context=clarification_context,
            )

        return _question_response(app, run, trace_mode, clock=trace_clock, question=question,
                                  scope="collection", mode=mode)

    @app.get("/api/collection/citations/<source_id>/<fact_id>/<fingerprint>")
    @app.get("/api/collection/citations/<source_id>/<fact_id>/<fingerprint>/<citation_id>/<citation_hash>")
    def collection_citation(
        source_id: str, fact_id: str, fingerprint: str,
        citation_id: str | None = None, citation_hash: str | None = None,
    ) -> Response:
        return Response(
            collection_excerpt(store, source_id, fact_id, fingerprint, citation_id, citation_hash),
            mimetype="text/plain",
            headers={"X-Content-Type-Options": "nosniff"},
        )

    @app.get("/api/collection/citations/annual-gap/<source_id>/<int:year>/<gap_key>/<citation_id>")
    def annual_gap_citation(source_id: str, year: int, gap_key: str, citation_id: str) -> Response:
        return Response(
            annual_lookup_gap_excerpt(store, source_id, year, gap_key, citation_id),
            mimetype="text/plain",
            headers={"X-Content-Type-Options": "nosniff"},
        )

    @app.get("/api/collection/citations/quarterly/<source_id>/<int:year>/<int:quarter>/<cik>/<citation_id>/<citation_hash>")
    def quarterly_citation(
        source_id: str, year: int, quarter: int, cik: str, citation_id: str, citation_hash: str,
    ) -> Response:
        return Response(
            quarterly_excerpt(store, source_id, year, quarter, cik, citation_id, citation_hash),
            mimetype="text/plain",
            headers={"X-Content-Type-Options": "nosniff"},
        )

    def fiscal_years() -> tuple[int, int]:
        prior = request.args.get("prior", type=int)
        current = request.args.get("current", type=int)
        if prior is None or current is None:
            raise SourceError("Enter a prior and current fiscal year.")
        return prior, current

    @app.get("/api/sources/<source_id>/growth")
    def growth(source_id: str) -> Response:
        years = fiscal_years()
        return jsonify(calculate_growth(store.inspect(source_id), *years, include_statement_context=True))

    @app.get("/api/sources/<source_id>/growth/citations/<citation_id>")
    def growth_citation(source_id: str, citation_id: str) -> Response:
        years = fiscal_years()
        source, original = store.inspect_with_original(source_id)
        result = calculate_growth(
            source, *years, equal_length=citation_id == FISCAL_CALENDAR_CITATION, include_statement_context=True,
        )
        for citation in result["citations"]:
            if citation["id"] == citation_id:
                return Response(
                    citation_text(original, result["source_hash"], citation),
                    mimetype="text/plain",
                    headers={"X-Content-Type-Options": "nosniff"},
                )
        raise SourceNotFound("Citation is unavailable for this calculation.")

    @app.post("/api/sources/<source_id>/lookup")
    def lookup(source_id: str) -> Response | tuple[Response, int]:
        if request.headers.get("X-Frag-Ask") != "1":
            return jsonify(error="Chat requires the local FRAG workspace."), 403
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not isinstance(data.get("question"), str):
            raise SourceError("Enter a question about the selected filing.")
        question = data["question"]
        trace_mode = _trace_mode(data.get("trace"))

        def run(trace: QuestionTrace | None) -> dict[str, Any]:
            source_stage = trace.start("load_scope", {"source_id": source_id}) if trace is not None else ""
            source, original = store.inspect_with_original(source_id)
            identity_fields = ("source_id", "source_hash", "company", "accession", "form", "filing_date",
                               "parser_version", "evidence_version", "real_source_acceptance")
            if trace is not None:
                trace.finish(source_stage, {**{field: source.get(field) for field in identity_fields},
                                            "provenance": source["provenance"]["kind"],
                                            "fact_count": len(source["facts"])})
            return ask_revenue(source, question, planner, trace=trace, intent_model=intent_model, original=original)

        return _question_response(app, run, trace_mode, clock=trace_clock, question=question,
                                  scope="filing", mode="filing", source_id=source_id)

    @app.get("/api/sources/<source_id>/lookup/citations/<int:year>/<citation_id>")
    def lookup_excerpt(source_id: str, year: int, citation_id: str) -> Response:
        source, original = store.inspect_with_original(source_id)
        citation = lookup_citation(source, year, citation_id)
        if citation is None:
            raise SourceNotFound("Citation is unavailable for this revenue lookup.")
        return Response(
            citation_text(original, source["source_hash"], citation),
            mimetype="text/plain",
            headers={"X-Content-Type-Options": "nosniff"},
        )

    def filing_query(data: object) -> tuple[str, str, str]:
        if isinstance(data, dict):
            company, year, form = (data.get(field) for field in ("company", "year", "form"))
            if isinstance(company, str) and isinstance(year, str) and isinstance(form, str):
                return company, year, form
        raise SourceError("Enter a company ticker or SEC CIK, a filing year, and a form.")

    @app.post("/api/filings/search")
    def search_filings() -> Response | tuple[Response, int]:
        if request.headers.get("X-Frag-Download") != "1":
            return jsonify(error="Filing search requires the local FRAG workspace."), 403
        company, year, form = filing_query(request.get_json(silent=True))
        matches = search_edgar_filings(company, year, form, os.environ.get("SEC_USER_AGENT"))
        return jsonify(filings=[asdict(match) for match in matches])

    @app.post("/api/sources/download")
    def download_source() -> Response | tuple[Response, int]:
        if request.headers.get("X-Frag-Download") != "1":
            return jsonify(error="Download requires the local FRAG workspace."), 403
        user_agent = os.environ.get("SEC_USER_AGENT")
        if request.is_json:
            data = request.get_json(silent=True)
            company, year, form = filing_query(data)
            if not isinstance(data, dict) or not isinstance(data.get("accession"), str):
                raise SourceError("Choose a filing from the search results.")
            matches = search_edgar_filings(company, year, form, user_agent)
            for match in matches:
                if match.accession == data["accession"]:
                    return jsonify(download_edgar_filing(store, match, user_agent))
            raise SourceNotFound("This filing was not found. Search again to refresh the results.")
        return jsonify(download_microsoft_filing(store, user_agent))

    @app.post("/api/sources")
    def ingest_source() -> Response | tuple[Response, int]:
        # A cross-origin HTML form cannot supply this header. The API enables no CORS.
        if request.headers.get("X-Frag-Upload") != "1":
            return jsonify(error="Upload requires the local FRAG workspace."), 403
        upload = request.files.get("file")
        if not upload or not upload.filename:
            raise SourceError("Choose an HTML file to upload.")
        provenance = request.form.get("provenance")
        if provenance != "local_original" and provenance != "synthetic":
            raise SourceError("Choose local original or synthetic provenance.")
        metadata = SourceMetadata(
            company=request.form.get("company") or None,
            accession=request.form.get("accession") or None,
            form=request.form.get("form") or None,
            filing_date=request.form.get("filing_date") or None,
            source_url=request.form.get("source_url") or None,
        )
        return jsonify(store.ingest_bytes(
            upload.read(), provenance=cast(Literal["local_original", "synthetic"], provenance),
            metadata=metadata, upload_name=upload.filename,
        ))

    @app.errorhandler(SourceError)
    def source_error(error: SourceError) -> tuple[Response, int]:
        if isinstance(error, (StoreMissing, SourceNotFound)):
            return jsonify(error=str(error)), 404
        if isinstance(error, SourceConflict):
            return jsonify(error=str(error)), 409
        return jsonify(error=str(error)), 400

    @app.errorhandler(RequestEntityTooLarge)
    def upload_too_large(error: RequestEntityTooLarge) -> tuple[Response, int]:
        return jsonify(error="The upload request exceeds the 32 MiB limit."), 413

    @app.errorhandler(OSError)
    @app.errorhandler(sqlite3.Error)
    def storage_error(error: Exception) -> tuple[Response, int]:
        app.logger.error("Source store operation failed: %s", error)
        return jsonify(error="Could not access the local source store. Check the server output."), 500

    return app
