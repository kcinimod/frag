"""Preserve original bytes separately from immutable source records."""

import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, TypedDict

from frag import dated_revenue
from frag.revenue import PARSER_VERSION, PRIOR_LAYOUT_VERSION
from frag.verification import EVIDENCE_VERSION, inspect_revenue

if TYPE_CHECKING:
    from frag.filing_claims import Model
    from frag.trace import QuestionTrace

RESULT_VERSION = f"{PARSER_VERSION}:{PRIOR_LAYOUT_VERSION}:{EVIDENCE_VERSION}"
ANNUAL_DISCLOSURE_REVIEW_VERSION = "parser-annual-disclosures-v2"
LEGACY_ANNUAL_DISCLOSURE_REVIEW_VERSION = "parser-annual-disclosures-v1"
EARLY_DISCOVERY_REVIEW_VERSION = "parser-annual-disclosures-v3"
PREVIOUS_DISCOVERY_REVIEW_VERSION = "parser-annual-disclosures-v4"
PRE_STREAM_REVIEW_VERSION = "parser-annual-disclosures-v5"
CURRENT_DISCOVERY_REVIEW_VERSION = "parser-annual-disclosures-v6"
GROWTH_REVIEW_VERSIONS = {PRE_STREAM_REVIEW_VERSION, CURRENT_DISCOVERY_REVIEW_VERSION}
LEGACY_SCOPE_REVIEW_VERSION = "annual-disclosure-scope-v1"
LEGACY_RECOGNITION_COVERAGE_VERSION = "revenue-recognition-coverage-v2"


class _DiscoveryOptions(TypedDict, total=False):
    discovery_agents: bool
    allow_rounded_breakdown: bool
    agent_trace: "QuestionTrace | None"
    agent_parent_id: str


def _extraction_cache_version() -> str:
    # Collection snapshots already pin each source's parser and evidence versions.
    return (f"{RESULT_VERSION}:{dated_revenue.PARSER_VERSION}:{dated_revenue.EVIDENCE_VERSION}"
            f":{dated_revenue.EXTRACTION_CACHE_REVISION}")


def _same_annual_slot(existing: dict[str, Any], recovered: dict[str, Any]) -> bool:
    period = existing["reporting_period"]
    if period["kind"] != "annual":
        return False
    if period["fiscal_year"] == recovered["reporting_period"]["fiscal_year"]:
        return True
    value = existing["locators"].get("value")
    original = recovered["locators"]["value"]
    return bool(value and (value.get("line"), value.get("character")) == (original["line"], original["character"]))


def _has_established_annual_observation(fact: dict[str, Any]) -> bool:
    return fact["status"] == "verified" or (
        bool(fact.get("inline_xbrl")) and set(fact["unresolved_requirements"]) <= {"applicable_notes"}
    )


class SourceError(ValueError):
    """The requested source cannot be preserved or inspected safely."""


class StoreMissing(SourceError):
    """No source catalogue exists yet."""


class SourceNotFound(SourceError):
    """The catalogue does not contain the requested source."""


class SourceConflict(SourceError):
    """Preserved bytes already have different claims."""


@dataclass(frozen=True)
class SourceMetadata:
    """Caller-supplied identity claims, never inferred from the filename or HTML."""

    company: str | None = None
    accession: str | None = None
    form: str | None = None
    filing_date: str | None = None
    source_url: str | None = None

    def __post_init__(self) -> None:
        for value in asdict(self).values():
            if value is not None and not value.strip():
                raise SourceError("Metadata must be nonempty or omitted (unknown).")
        if self.filing_date is not None:
            try:
                parsed = date.fromisoformat(self.filing_date)
            except ValueError as exc:
                raise SourceError("Filing date must be YYYY-MM-DD.") from exc
            if parsed.isoformat() != self.filing_date:
                raise SourceError("Filing date must be YYYY-MM-DD.")


class SourceStore:
    """A local byte archive and SQLite catalogue."""

    def __init__(
        self, root: Path, *, recognition_model: "Model | None" = None, recognition_model_id: str = "",
        annual_review_model: "Model | None" = None, annual_review_keys: frozenset[str] | None = frozenset(),
        discovery_agents: bool = False,
    ) -> None:
        self.root = root.resolve()
        self.annual_review_keys = annual_review_keys
        self.annual_review_model = annual_review_model if annual_review_model is not None else recognition_model
        self.recognition_model = recognition_model
        self.recognition_model_id = recognition_model_id
        self.discovery_agents = discovery_agents

    def with_annual_reviews(self, keys: frozenset[str] | None = None) -> "SourceStore":
        """Expose completed collection reviews, optionally limited to a saved snapshot."""
        return SourceStore(self.root, recognition_model=self.recognition_model,
                           recognition_model_id=self.recognition_model_id,
                           annual_review_model=self.annual_review_model, annual_review_keys=keys,
                           discovery_agents=self.discovery_agents)

    def ingest(
        self,
        path: Path,
        *,
        provenance: Literal["local_original", "synthetic"],
        metadata: SourceMetadata | None = None,
    ) -> dict[str, Any]:
        return self.ingest_bytes(
            path.read_bytes(), provenance=provenance, metadata=metadata,
            input_path=str(path.resolve()),
        )

    def ingest_bytes(
        self,
        original: bytes,
        *,
        provenance: Literal["local_original", "synthetic", "sec_download"],
        metadata: SourceMetadata | None = None,
        input_path: str | None = None,
        upload_name: str | None = None,
    ) -> dict[str, Any]:
        """Preserve bytes from a local path, browser upload, or SEC response."""
        if provenance not in ("local_original", "synthetic", "sec_download"):
            raise SourceError("Explicit local_original, synthetic, or sec_download provenance is required.")
        metadata = metadata or SourceMetadata()
        if provenance == "sec_download" and metadata.source_url is None:
            raise SourceError("Downloaded input requires a source URL.")
        if not original:
            raise SourceError("Input is empty; supply original HTML or a labeled synthetic fixture.")
        digest = hashlib.sha256(original).hexdigest()
        source_id = "sha256:" + digest
        raw_path = self.root / "originals" / (digest + ".html")
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        record: dict[str, Any] = {
            "schema_version": "source-v1",
            "source_id": source_id,
            "source_hash": digest,
            "hash_algorithm": "sha256",
            **asdict(metadata),
            "metadata_status": "supplied_unverified",
            "provenance": {
                "kind": provenance,
                "input_path": input_path,
                **({"upload_name": upload_name} if upload_name is not None else {}),
                "preserved_at": datetime.now(timezone.utc).isoformat(),
            },
            "original_path": str(raw_path),
            "byte_count": len(original),
            "status": "source_preserved",
            "real_source_acceptance": False,
        }
        with closing(sqlite3.connect(self.root / "sources.sqlite3")) as connection, connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS sources "
                "(source_id TEXT PRIMARY KEY, record TEXT NOT NULL)"
            )
            # Serialize writers so a retry cannot overwrite the first provenance record.
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT record FROM sources WHERE source_id = ?", (source_id,)
            ).fetchone()
            if existing is not None:
                saved: dict[str, Any] = json.loads(existing[0])
                if saved["provenance"]["kind"] != provenance or any(
                    saved[key] != value for key, value in asdict(metadata).items()
                ):
                    raise SourceConflict(
                        "Identical bytes already have different metadata or provenance; "
                        "existing evidence is unchanged. Replay with the original metadata."
                    )
                self._check_original(saved)
                record = saved
            else:
                try:
                    with raw_path.open("xb") as handle:
                        handle.write(original)
                except FileExistsError:
                    if raw_path.read_bytes() != original:
                        raise SourceError("Preserved original bytes have changed; refusing overwrite.")
                connection.execute(
                    "INSERT INTO sources (source_id, record) VALUES (?, ?)",
                    (source_id, json.dumps(record, sort_keys=True)),
                )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS extractions "
                "(source_id TEXT NOT NULL, parser_version TEXT NOT NULL, result TEXT NOT NULL, "
                "PRIMARY KEY (source_id, parser_version))"
            )
            result = self._read_extraction(connection, source_id)
            if result is None:
                result = inspect_revenue(original, record)
                connection.execute(
                    "INSERT INTO extractions VALUES (?, ?, ?)",
                    (source_id, _extraction_cache_version(), json.dumps(result, sort_keys=True)),
                )
        return record | result

    def inspect_download(self, source_url: str) -> dict[str, Any] | None:
        """Read a cached SEC response, checking original bytes as in inspect."""
        database = self.root / "sources.sqlite3"
        if not database.is_file():
            return None
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as connection:
            # A concurrent first ingest may have opened a new catalogue file.
            if connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'sources'"
            ).fetchone() is None:
                return None
            row = connection.execute(
                "SELECT record FROM sources "
                "WHERE json_extract(record, '$.provenance.kind') = 'sec_download' "
                "AND json_extract(record, '$.source_url') = ? ORDER BY rowid LIMIT 1",
                (source_url,),
            ).fetchone()
            return self._inspect_record(connection, json.loads(row[0]))[0] if row else None

    def inspect(self, source_id: str | None = None) -> dict[str, Any]:
        if source_id is not None:
            return self.inspect_with_original(source_id)[0]
        records = self.inspect_sources()
        return {"source_count": len(records), "sources": records}

    def inspect_sources(self, source_ids: set[str] | None = None) -> list[dict[str, Any]]:
        """Read a coherent catalogue view, optionally limited to replay inputs."""
        with closing(self._open_catalogue()) as connection:
            connection.execute("BEGIN")
            rows = connection.execute("SELECT source_id, record FROM sources ORDER BY source_id")
            records = []
            for source_id, saved in rows:
                if source_ids is None or source_id in source_ids:
                    record: dict[str, Any] = json.loads(saved)
                    if record["source_id"] != source_id:
                        raise SourceError("Source catalogue identity mismatch.")
                    records.append(self._inspect_record(connection, record)[0])
            if source_ids is not None and len(records) != len(source_ids):
                raise SourceNotFound("The saved collection snapshot requires missing originals.")
            return records

    def inspect_with_original(self, source_id: str) -> tuple[dict[str, Any], bytes]:
        """Read the evidence record and the exact hash-checked bytes supporting it."""
        with closing(self._open_catalogue()) as connection:
            row = connection.execute(
                "SELECT record FROM sources WHERE source_id = ?", (source_id,)
            ).fetchone()
            if row is None:
                raise SourceNotFound(f"Source not found: {source_id}")
            return self._inspect_record(connection, json.loads(row[0]))

    def _open_catalogue(self) -> sqlite3.Connection:
        database = self.root / "sources.sqlite3"
        if not database.is_file():
            raise StoreMissing("Store does not exist; ingest a local HTML file first.")
        return sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)

    def _inspect_record(
        self, connection: sqlite3.Connection, record: dict[str, Any],
    ) -> tuple[dict[str, Any], bytes]:
        original = self._check_original(record)
        result = self._read_extraction(connection, record["source_id"])
        if result is None:
            # Legacy stores and stores copied from earlier parser versions stay readable.
            result = inspect_revenue(original, record)
        if record["provenance"]["kind"] != "synthetic" and (
            self.discovery_agents or bool(self.annual_review_keys) or any(
                fact["status"] == "provisional" and "applicable_notes" in fact["unresolved_requirements"]
                for fact in result["facts"]
            )
        ):
            result = self._apply_annual_reviews(record["source_id"], result, original)
        if self.recognition_model is not None and result["parser_version"] in dated_revenue.ORIGINAL_EVIDENCE_PARSERS:
            result = self._check_recognition(original, result, self.recognition_model)
        if self.recognition_model is not None and not result["facts"]:
            prepared = self._prepared_recognition(record["source_id"])
            if prepared is not None:
                result = result | prepared
        return record | result, original

    @staticmethod
    def _annual_review_key(fact: dict[str, Any], version: str = ANNUAL_DISCLOSURE_REVIEW_VERSION) -> str:
        from frag.annual_disclosure_scope import VERSION as SCOPE_VERSION
        from frag.recognition_coverage import VERSION as COVERAGE_VERSION

        scope, coverage = ((SCOPE_VERSION, COVERAGE_VERSION) if version in GROWTH_REVIEW_VERSIONS
                           else (LEGACY_SCOPE_REVIEW_VERSION, LEGACY_RECOGNITION_COVERAGE_VERSION))
        identity = [version, scope, coverage, _extraction_cache_version(), fact]
        return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()

    def _saved_annual_reviews(self, source_id: str) -> dict[str, str]:
        database = self.root / "recognition-coverage.sqlite3"
        if not database.is_file():
            return {}
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as cache:
            if cache.execute("SELECT 1 FROM sqlite_master WHERE name = 'annual_disclosure_reviews'").fetchone() is None:
                return {}
            return dict(cache.execute(
                "SELECT review_key, result FROM annual_disclosure_reviews WHERE source_id = ?", (source_id,),
            ))

    def annual_review_history(self, source_id: str) -> tuple[str, ...]:
        """Return the receipts that can reproduce previously issued citations."""
        return tuple(sorted(self._saved_annual_reviews(source_id)))

    def annual_review_generations(self, source_id: str) -> tuple[frozenset[str], ...]:
        """Group saved annual receipts needed to reconstruct historical comparisons."""
        generations: dict[str, set[str]] = {}
        for key, value in sorted(self._saved_annual_reviews(source_id).items()):
            version = json.loads(value).get("review_version", LEGACY_ANNUAL_DISCLOSURE_REVIEW_VERSION)
            generations.setdefault(version, set()).add(key)
        return tuple(frozenset(keys) for keys in generations.values() if len(keys) > 1)

    def _apply_annual_reviews(self, source_id: str, result: dict[str, Any], original: bytes) -> dict[str, Any]:
        if self.annual_review_keys == frozenset():
            return result
        reviews = self._saved_annual_reviews(source_id)
        if not reviews:
            return result
        current_only = self.discovery_agents and self.annual_review_keys is None
        versions = (
            (CURRENT_DISCOVERY_REVIEW_VERSION,) if current_only else (
                CURRENT_DISCOVERY_REVIEW_VERSION, PRE_STREAM_REVIEW_VERSION, PREVIOUS_DISCOVERY_REVIEW_VERSION,
                EARLY_DISCOVERY_REVIEW_VERSION,
                ANNUAL_DISCLOSURE_REVIEW_VERSION, LEGACY_ANNUAL_DISCLOSURE_REVIEW_VERSION,
            )
        )
        facts, applied = [], []
        disclosures = {}
        comparable_reviews = set()
        for fact in result["facts"]:
            for version in versions:
                key = self._annual_review_key(fact, version)
                if key not in reviews or (self.annual_review_keys is not None and key not in self.annual_review_keys):
                    continue
                saved = json.loads(reviews[key])
                applied.append(key)
                fact = saved["fact"]
                if saved.get("review_version") in GROWTH_REVIEW_VERSIONS:
                    comparable_reviews.add(fact["fact_id"])
                disclosures[fact["fact_id"]] = saved["review"]["outcomes"][fact["fact_id"]]["candidates_considered"]
                break
            facts.append(fact)
        if self.discovery_agents or self.annual_review_keys:
            # A recovered observation is pinned by the same review key in saved collection lookups.
            for key, value in sorted(reviews.items()):
                if self.annual_review_keys is not None and key not in self.annual_review_keys:
                    continue
                saved = json.loads(value)
                if not saved.get("agent_observation") or (
                    current_only and saved.get("review_version") != CURRENT_DISCOVERY_REVIEW_VERSION
                ):
                    continue
                fact = saved["fact"]
                if fact["source_id"] != source_id or fact["status"] != "verified":
                    continue
                occupied = [existing for existing in facts if _same_annual_slot(existing, fact)]
                if any(_has_established_annual_observation(existing) for existing in occupied):
                    continue
                facts = [existing for existing in facts if existing not in occupied]
                facts.append(fact)
                applied.append(key)
                if saved.get("review_version") in GROWTH_REVIEW_VERSIONS:
                    comparable_reviews.add(fact["fact_id"])
                disclosures[fact["fact_id"]] = saved["review"]["outcomes"][fact["fact_id"]]["candidates_considered"]
        if not applied:
            return result
        requirements = [requirement for requirement in result["unresolved_requirements"]
                        if requirement != "applicable_notes" or any(
                            requirement in fact["unresolved_requirements"] for fact in facts)]
        comparison = result["comparison"]
        if comparison["status"] != "compatible" and not comparison.get("evidence") and len(comparable_reviews) >= 2:
            from frag.growth import reviewed_annual_comparison

            recovered = reviewed_annual_comparison(original, facts, comparable_reviews)
            if recovered is not None:
                comparison = recovered
                if comparison["status"] == "compatible":
                    requirements = [item for item in requirements
                                    if item not in result["comparison"]["unresolved_requirements"]]
        return result | {"facts": facts, "comparison": comparison,
                         "unresolved_requirements": requirements, "disclosure_reviews": disclosures,
                         "annual_disclosure_review_keys": sorted(applied),
                         "annual_disclosure_review_fact_ids": sorted(disclosures)}

    def _save_annual_lookup_gap(
        self, source: dict[str, Any], original: bytes, fact: dict[str, Any], candidates: list[dict[str, Any]],
        *, provisional_observation: bool = False, disclosure_stop: dict[str, Any] | None = None,
    ) -> str:
        from frag.citations import citation_lines, revenue_cell_citation
        from frag.growth import disclosure_citations

        statement = revenue_cell_citation(fact, "revenue", include_statement_context=True)
        reviewed = [{
            "id": f'reviewed-{candidate["id"]}',
            "title": f'Reviewed candidate for {candidate["topic"].replace("_", " ")}',
            "locator": candidate["locator"],
            **({"original_element": True} if candidate.get("original_element") else {}),
        } for candidate in candidates]
        lines = original.decode("utf-8-sig").split("\n")
        citations = {}
        locators = set()
        for citation in (statement, *disclosure_citations([fact], {}).values(), *reviewed):
            locator = json.dumps(citation["locator"], sort_keys=True)
            if locator in locators:
                continue
            try:
                citation_lines(lines, source["source_hash"], citation)
            except (SourceError, KeyError, TypeError):
                continue
            citations[citation["id"]] = citation
            locators.add(locator)
        # Keep provisional observations in the gap receipt so the fact catalogue still requires a full review.
        return self._pin_annual_gap_receipt({
            "source_id": source["source_id"],
            "fiscal_year": fact["reporting_period"]["fiscal_year"],
            "message": fact.get("applicable_notes_gap")
            or "The original disclosures did not verify the recovered revenue observation.",
            "citations": list(citations.values()),
            **({"provisional_observation": fact} if provisional_observation and "revenue" in citations else {}),
            **({"disclosure_stop": disclosure_stop} if disclosure_stop is not None else {}),
        })

    def _pin_annual_gap_receipt(self, evidence: dict[str, Any], *, replay: bool = False) -> str:
        receipt = json.dumps(evidence, sort_keys=True)
        key = hashlib.sha256(receipt.encode()).hexdigest()
        if replay:
            self.annual_lookup_gap(evidence["source_id"], evidence["fiscal_year"], key)
            return key
        database = self.root / "recognition-coverage.sqlite3"
        with closing(sqlite3.connect(database)) as cache, cache:
            cache.execute("CREATE TABLE IF NOT EXISTS annual_lookup_gaps (receipt_key TEXT PRIMARY KEY, receipt TEXT NOT NULL)")
            cache.execute("INSERT OR IGNORE INTO annual_lookup_gaps VALUES (?, ?)", (key, receipt))
        return key

    def annual_lookup_gap(self, source_id: str, fiscal_year: int, key: str) -> dict[str, Any]:
        database = self.root / "recognition-coverage.sqlite3"
        saved = None
        if database.is_file():
            with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as cache:
                if cache.execute("SELECT 1 FROM sqlite_master WHERE name = 'annual_lookup_gaps'").fetchone():
                    saved = cache.execute("SELECT receipt FROM annual_lookup_gaps WHERE receipt_key = ?", (key,)).fetchone()
        if saved is not None and hashlib.sha256(saved[0].encode()).hexdigest() == key:
            receipt = json.loads(saved[0])
            if (isinstance(receipt, dict) and receipt.get("source_id") == source_id
                    and receipt.get("fiscal_year") == fiscal_year):
                return receipt
        raise SourceNotFound("The pinned annual lookup gap is unavailable in this store.")

    def _review_parser_disclosures(
        self, source: dict[str, Any], fact: dict[str, Any], trace: "QuestionTrace | None", parent_id: str,
        *, agent_observation: bool = False, original_statement_checked: bool = False,
    ) -> dict[str, Any]:
        from frag.annual_note_claims import interpret_notes
        from frag.revenue_selection import filing_inventory

        if self.annual_review_model is None:
            if trace is not None:
                trace.skip("annual_disclosure_review", "The local disclosure reviewer is unavailable.", parent_id=parent_id)
                trace.skip("annual_disclosure_reuse", "No complete review matches this observation.", parent_id=parent_id)
            return source
        stage = ""
        if trace is not None:
            trace.skip("annual_disclosure_reuse", "No complete review matches this observation.", parent_id=parent_id)
            stage = trace.start("annual_disclosure_review", {"fact_id": fact["fact_id"]}, parent_id=parent_id,
                                evidence_refs=[fact["fact_id"]])
        _, original = self.inspect_with_original(source["source_id"])
        options: _DiscoveryOptions = {}
        if self.discovery_agents:
            options = {"discovery_agents": True, "allow_rounded_breakdown": True,
                       "agent_trace": trace, "agent_parent_id": stage}
        evidence, review = interpret_notes(
            filing_inventory(original), {"facts": [fact]}, self.annual_review_model,
            fact["reporting_period"]["fiscal_year"], require_recognition_coverage=True, adjudicate_disclosure_scope=True,
            nominate_consolidation=True, allow_undimensioned_breakdown=True, expand_consolidation=True,
            model_led_consolidation=set(fact["unresolved_requirements"]) == {"applicable_notes"},
            **options,
        )
        checked, = evidence["facts"]
        receipt = review.get("outcomes", {}).get(fact["fact_id"], {})
        disclosure_stop = receipt.get("disclosure_stop")
        conflict = bool((disclosure_stop and disclosure_stop["reason"] == "conflict")
                        or any(decision["status"] == "conflicting" for decision in receipt.get("decisions", ())))
        complete = (set(fact["unresolved_requirements"]) == {"applicable_notes"}
                    and checked["status"] == "verified" and not checked["unresolved_requirements"] and not conflict)
        if complete:
            checked.pop("applicable_notes_gap", None)
            version = CURRENT_DISCOVERY_REVIEW_VERSION if self.discovery_agents else ANNUAL_DISCLOSURE_REVIEW_VERSION
            database = self.root / "recognition-coverage.sqlite3"
            with closing(sqlite3.connect(database)) as cache, cache:
                cache.execute("CREATE TABLE IF NOT EXISTS annual_disclosure_reviews "
                              "(source_id TEXT NOT NULL, review_key TEXT NOT NULL, result TEXT NOT NULL, "
                              "PRIMARY KEY (source_id, review_key))")
                cache.execute("INSERT OR IGNORE INTO annual_disclosure_reviews VALUES (?, ?, ?)",
                              (source["source_id"], self._annual_review_key(fact, version),
                               json.dumps({"fact": checked, "review": review,
                                           **({"review_version": version} if self.discovery_agents else {}),
                                           **({"agent_observation": True} if agent_observation else {})},
                                          sort_keys=True)))
        if trace is not None:
            trace.finish(stage, {"status": "verified" if complete else "unresolved",
                                 "unresolved_requirements": checked["unresolved_requirements"],
                                 "gaps": receipt["gaps"], "candidates_considered": receipt["candidates_considered"],
                                 **({"disclosure_stop": disclosure_stop} if disclosure_stop is not None else {}),
                                 "call_statuses": {name: call["status"] for name, call in review["calls"].items()},
                                 **({"consolidation_nomination": receipt["consolidation_nomination"]}
                                    if "consolidation_nomination" in receipt else {}),
                                 **({"consolidation_passes": receipt["consolidation_passes"]}
                                    if "consolidation_passes" in receipt else {})})
        if complete:
            return self.inspect(source["source_id"])
        if original_statement_checked:
            candidates = receipt["candidates_considered"]
            provisional = (not conflict and disclosure_stop is not None and disclosure_stop.get("scope_verified") is True
                           and checked["status"] == "provisional"
                           and set(fact["unresolved_requirements"]) == {"applicable_notes"}
                           and set(checked["unresolved_requirements"]) == {"applicable_notes"})
            key = self._save_annual_lookup_gap(source, original, checked, candidates,
                                               provisional_observation=provisional, disclosure_stop=disclosure_stop)
            return source | {"annual_lookup_gap_key": key}
        return source

    def _prepare_agent_observation(
        self, source: dict[str, Any], fiscal_year: int, trace: "QuestionTrace | None", parent: str,
    ) -> dict[str, Any]:
        from frag.annual_discovery_agents import discover_annual_observation
        from frag.ask_agents import skip_agents
        from frag.revenue_selection import filing_inventory

        reviewed = source.get("annual_disclosure_review_fact_ids", ())
        if any(fact["fact_id"] in reviewed and fact["reporting_period"]["fiscal_year"] == fiscal_year
               for fact in source["facts"]):
            skip_agents(("statement", "period", "monetary", "consolidation", "revenue_recognition",
                         "revenue_breakdown", "revenue_qualification"),
                        "The verified original evidence is already preserved.", trace=trace, parent_id=parent)
            if trace:
                stage = trace.start("annual_disclosure_reuse", parent_id=parent)
                trace.finish(stage, {"status": "verified"})
            return source
        if self.annual_review_model is None:
            skip_agents(("statement", "period", "monetary"), "The local model is unavailable.",
                        trace=trace, parent_id=parent)
            return source | {"ask_discovery_gap": "The local observation agents are unavailable."}
        _, original = self.inspect_with_original(source["source_id"])
        fact = discover_annual_observation(
            filing_inventory(original), source, fiscal_year, self.annual_review_model,
            trace=trace, parent_id=parent,
        )
        if fact is None or fact["source_id"] != source["source_id"] or fact["reporting_period"]["fiscal_year"] != fiscal_year:
            skip_agents(("consolidation", "revenue_recognition", "revenue_breakdown", "revenue_qualification"),
                        "A statement observation was unavailable for disclosure review.", trace=trace, parent_id=parent)
            return source | {"ask_discovery_gap": "The observation agents could not establish the original revenue cell, "
                             "reporting period and units."}
        recovered = fact not in source["facts"]
        if any(existing != fact and _same_annual_slot(existing, fact) and _has_established_annual_observation(existing)
               for existing in source["facts"]):
            return source | {"ask_discovery_gap": "The nominated revenue observation competes with a preserved "
                             "observation for the same fiscal year."}
        if recovered and fact["status"] == "verified":
            fact = fact | {"status": "provisional", "unresolved_requirements": ["applicable_notes"]}
        if "applicable_notes" in fact["unresolved_requirements"]:
            return self._review_parser_disclosures(source, fact, trace, parent, agent_observation=recovered,
                                                   original_statement_checked=True)
        skip_agents(("consolidation", "revenue_recognition", "revenue_breakdown", "revenue_qualification"),
                    "The preserved observation has no open disclosure review.", trace=trace, parent_id=parent)
        return source

    def prepare_annual_evidence(
        self, source: dict[str, Any], fiscal_year: int, *, trace: "QuestionTrace | None" = None,
    ) -> dict[str, Any]:
        from frag.citations import has_citable_amount

        if source["provenance"]["kind"] == "synthetic":
            return source
        parent = trace.start("prepare_annual_evidence", {
            "source_id": source["source_id"], "fiscal_year": fiscal_year,
        }) if trace is not None else ""
        if self.discovery_agents:
            selected = self._prepare_agent_observation(source, fiscal_year, trace, parent)
            if trace:
                trace.finish(parent, {"source_id": source["source_id"], "fiscal_year": fiscal_year})
            return selected
        exact = [] if source.get("model_assisted_recognition") else [
            fact for fact in source["facts"] if fact["reporting_period"]["kind"] == "annual"
            and fact["reporting_period"]["fiscal_year"] == fiscal_year
            and fact["reporting_period"]["start"] and fact["reporting_period"]["end"]
            and fact["metric"] == "reported_consolidated_revenue" and fact["scope"] == "consolidated"
            and fact.get("value_kind", "actual") == "actual" and has_citable_amount(fact)
            and all(fact["locators"].get(field) for field in ("metric_label", "year_header", "unit_header"))
        ]
        if len(exact) == 1:
            fact, = exact
            if trace is not None:
                ref = [fact["fact_id"]]
                stage = trace.start("annual_parser_observation", {"fiscal_year": fiscal_year}, parent_id=parent,
                                    evidence_refs=ref)
                trace.finish(stage, {field: fact[field] for field in ("status", "fact_id", "reporting_period",
                             "raw_amount", "normalized_amount", "currency", "scale", "scope",
                             "unresolved_requirements")} |
                             {"value_locator": fact["locators"]["value"]})
                trace.skip("annual_model_observation", "The original parser established the observation.",
                           parent_id=parent)
            if fact["status"] == "verified":
                if trace is not None:
                    trace.skip("annual_disclosure_review", "Preserved evidence already verifies the disclosures.",
                               parent_id=parent)
                    stage = trace.start("annual_disclosure_reuse", {"fact_id": fact["fact_id"]}, parent_id=parent,
                                        evidence_refs=[fact["fact_id"]])
                    trace.finish(stage, {
                        "status": "verified",
                        "reason": ("A complete review matches this observation."
                                   if fact["fact_id"] in source.get("annual_disclosure_review_fact_ids", ())
                                   else "Retained original evidence already verifies the disclosures."),
                    })
            elif (fact["status"] == "provisional" and "applicable_notes" in fact["unresolved_requirements"]
                  and "recognition_coverage" not in fact):
                source = self._review_parser_disclosures(source, fact, trace, parent)
            elif trace is not None:
                reason = "No separate disclosure review is required for this observation."
                trace.skip("annual_disclosure_review", reason, parent_id=parent)
                trace.skip("annual_disclosure_reuse", "There is no verified disclosure result to reuse.", parent_id=parent)
        else:
            if trace is not None:
                trace.skip("annual_parser_observation", "No unique exact observation for the requested period.",
                           parent_id=parent)
            source = self.prepare_recognition_lookup(source, fiscal_year, naming_nomination_max_tokens=256,
                                                     trace=trace, parent_id=parent)
            if trace is not None:
                reason = "Separate disclosure review requires an original parser observation."
                trace.skip("annual_disclosure_review", reason, parent_id=parent)
                trace.skip("annual_disclosure_reuse", reason, parent_id=parent)
        if trace is not None:
            trace.finish(parent, {"source_id": source["source_id"], "fiscal_year": fiscal_year})
        return source

    def _recognition_identity(self, payload: Any, *, legacy: bool = False) -> str:
        from frag.recognition_coverage import VERSION

        coverage = LEGACY_RECOGNITION_COVERAGE_VERSION if legacy else VERSION
        return hashlib.sha256(json.dumps(
            [coverage, _extraction_cache_version(), self.recognition_model_id, payload], sort_keys=True,
        ).encode()).hexdigest()

    def _recognition_lookup_keys(self, source_id: str, *, legacy: bool = False) -> tuple[str, str, str, str]:
        from frag.annual_disclosure_scope import VERSION
        from frag.local_model import RecognitionReviewer

        scope = LEGACY_SCOPE_REVIEW_VERSION if legacy else VERSION
        previous = self._recognition_identity(source_id, legacy=legacy)
        token_budget = isinstance(self.recognition_model, RecognitionReviewer)
        token_checked = self._recognition_identity(["token-budget", source_id], legacy=legacy) if token_budget else previous
        scoped = self._recognition_identity([scope, False, source_id], legacy=legacy)
        current = self._recognition_identity([scope, True, source_id], legacy=legacy) if token_budget else scoped
        return previous, token_checked, scoped, current

    def _prepared_recognition(self, source_id: str) -> dict[str, Any] | None:
        database = self.root / "recognition-coverage.sqlite3"
        if not database.is_file():
            return None
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as cache:
            if cache.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'recognition_lookups'").fetchone() is None:
                return None
            previous, token_checked, scoped, current = self._recognition_lookup_keys(source_id)
            previous_versions = self._recognition_lookup_keys(source_id, legacy=True)
            rows = cache.execute("SELECT source_key, fiscal_year, quality, result FROM recognition_lookups "
                                 "WHERE source_key IN (?, ?, ?, ?, ?, ?, ?, ?) ORDER BY fiscal_year, quality = 2 DESC, "
                                 "source_key = ? DESC, source_key = ? DESC, source_key = ? DESC",
                                 (previous, token_checked, scoped, current, *previous_versions,
                                  current, scoped, token_checked)).fetchall()
        if not rows:
            return None
        results: list[dict[str, Any]] = []
        seen = set()
        retryable = []
        for key, year, quality, saved in rows:
            if year in seen:
                continue
            seen.add(year)
            result = json.loads(saved)
            results.append(result)
            if quality == 0 or (key != current and quality < 2 and any(
                "applicable_notes" in fact.get("unresolved_requirements", ())
                or fact.get("recognition_coverage", {}).get("missing") for fact in result["facts"]
            )):
                retryable.append(year)
        disclosure_reviews = {fact_id: review for result in results
                              for fact_id, review in result.get("disclosure_reviews", {}).items()}
        return results[-1] | {"facts": [fact for result in results for fact in result["facts"]],
                              "recognition_retryable_years": retryable,
                              **({"disclosure_reviews": disclosure_reviews} if disclosure_reviews else {})}

    def prepare_recognition_lookup(
        self, source: dict[str, Any], fiscal_year: int, *, naming_nomination_max_tokens: int | None = None,
        trace: "QuestionTrace | None" = None, parent_id: str = "",
    ) -> dict[str, Any]:
        """Recover a model-assisted observation on demand when the original parser found none."""
        if (self.recognition_model is None or source["provenance"]["kind"] == "synthetic"
                or (source["facts"] and not source.get("model_assisted_recognition"))
                or (fiscal_year not in source.get("recognition_retryable_years", ())
                    and any(fact["reporting_period"]["fiscal_year"] == fiscal_year for fact in source["facts"]))):
            if trace is not None:
                prepared = [fact for fact in source["facts"]
                            if source.get("model_assisted_recognition")
                            and fact["reporting_period"]["fiscal_year"] == fiscal_year]
                if prepared:
                    stage = trace.start("annual_model_observation", {"fiscal_year": fiscal_year}, parent_id=parent_id)
                    trace.finish(stage, {"status": "preserved_observation"},
                                 evidence_refs=[fact["fact_id"] for fact in prepared])
                else:
                    trace.skip("annual_model_observation", "The statement fallback did not run.", parent_id=parent_id)
            return source
        from frag.annual_periods import NAMING_MAX_TOKENS
        from frag.annual_statement_claims import interpret_statement
        from frag.revenue_selection import filing_inventory

        stage = (trace.start("annual_model_observation", {"fiscal_year": fiscal_year}, parent_id=parent_id)
                 if trace is not None else "")
        _, original = self.inspect_with_original(source["source_id"])
        selection = interpret_statement(
            filing_inventory(original), source, self.recognition_model, model_notes=True, note_year=fiscal_year,
            interval_header_chains=True, scoped_interval_headers=True, recover_fiscal_year_names=True,
            match_fiscal_calendar_evidence=True, match_tagged_fiscal_year_names=True, validate_primary_statement=True,
            ground_period_absence=True, require_recognition_coverage=True, adjudicate_disclosure_scope=True,
            bind_current_fiscal_year=True,
            naming_nomination_max_tokens=(NAMING_MAX_TOKENS if naming_nomination_max_tokens is None
                                          else naming_nomination_max_tokens),
        )
        facts = [fact for fact in selection["observations"] if fact["reporting_period"]["fiscal_year"] == fiscal_year]
        if trace is not None:
            trace.finish(stage, {"status": "observation_found" if facts else "evidence_unavailable"},
                         evidence_refs=[fact["fact_id"] for fact in facts])
        if not facts:
            return source
        result = {key: selection[key] for key in ("diagnostics", "parser_version", "evidence_version",
                                                  "period_interpretation", "statement_periods", "unresolved_requirements")
                  if key in selection}
        result.update(facts=facts, model_assisted_recognition=True)
        notes = selection.get("notes_interpretation", {})
        if notes.get("outcomes"):
            result["disclosure_reviews"] = {
                fact_id: outcome["candidates_considered"] for fact_id, outcome in notes["outcomes"].items()
                if "candidates_considered" in outcome
            }
        recorded = notes.get("calls", {})
        retryable = any(call["status"] != "received" for stage, call in recorded.items()
                        if stage.startswith(("notes-coverage-", "notes-scope-")))
        retryable = retryable or any(fact.get("recognition_coverage", {}).get("review_stop") for fact in facts)
        quality = 2 if all(fact["status"] == "verified" for fact in facts) else 0 if retryable else 1
        database = self.root / "recognition-coverage.sqlite3"
        with closing(sqlite3.connect(database)) as cache, cache:
            cache.execute("CREATE TABLE IF NOT EXISTS recognition_lookups "
                          "(source_key TEXT, fiscal_year INTEGER, quality INTEGER NOT NULL, result TEXT, "
                          "PRIMARY KEY (source_key, fiscal_year))")
            cache.execute("INSERT INTO recognition_lookups VALUES (?, ?, ?, ?) "
                          "ON CONFLICT (source_key, fiscal_year) DO UPDATE SET result = excluded.result, "
                          "quality = excluded.quality WHERE excluded.quality > recognition_lookups.quality "
                          "OR (excluded.quality = 0 AND recognition_lookups.quality = 0)",
                          (self._recognition_lookup_keys(source["source_id"])[-1], fiscal_year, quality,
                           json.dumps(result, sort_keys=True)))
        return self.inspect(source["source_id"])

    def _check_recognition(self, original: bytes, result: dict[str, Any], model: "Model") -> dict[str, Any]:
        from frag.annual_note_claims import review_recognition_coverage
        from frag.revenue_selection import filing_inventory

        facts = []
        inventory = None
        for fact in result["facts"]:
            if fact["status"] != "verified" or fact["fact_id"] in result.get("annual_disclosure_review_fact_ids", ()):
                facts.append(fact)
                continue
            cache_key = self._recognition_identity(fact)
            with closing(sqlite3.connect(self.root / "recognition-coverage.sqlite3")) as cache, cache:
                cache.execute("CREATE TABLE IF NOT EXISTS checked_facts (cache_key TEXT PRIMARY KEY, fact TEXT NOT NULL)")
                saved = cache.execute("SELECT fact FROM checked_facts WHERE cache_key = ?", (cache_key,)).fetchone()
            if saved is None:
                if inventory is None:
                    inventory = filing_inventory(original)
                checked = review_recognition_coverage(inventory, fact, model)
                if checked["status"] == "verified":
                    with closing(sqlite3.connect(self.root / "recognition-coverage.sqlite3")) as cache, cache:
                        cache.execute("INSERT OR IGNORE INTO checked_facts VALUES (?, ?)",
                                      (cache_key, json.dumps(checked, sort_keys=True)))
                        saved = cache.execute("SELECT fact FROM checked_facts WHERE cache_key = ?", (cache_key,)).fetchone()
            if saved is not None:
                checked = json.loads(saved[0])
            facts.append(checked)
        requirements = list(dict.fromkeys([*result["unresolved_requirements"],
                                          *(item for fact in facts for item in fact["unresolved_requirements"])]))
        return result | {"facts": facts, "unresolved_requirements": requirements}

    @staticmethod
    def _read_extraction(connection: sqlite3.Connection, source_id: str) -> dict[str, Any] | None:
        if connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'extractions'"
        ).fetchone() is None:
            return None
        row = connection.execute(
            "SELECT result FROM extractions WHERE source_id = ? AND parser_version = ?",
            (source_id, _extraction_cache_version()),
        ).fetchone()
        result: dict[str, Any] | None = json.loads(row[0]) if row else None
        return result

    def _check_original(self, record: dict[str, Any]) -> bytes:
        digest: str = record["source_hash"]
        original_path = self.root / "originals" / (digest + ".html")
        original = original_path.read_bytes()
        if hashlib.sha256(original).hexdigest() != record["source_hash"]:
            raise SourceError("Preserved original hash mismatch; evidence integrity failed.")
        # Resolve the path for this store, including after an offline copy or move.
        record["original_path"] = str(original_path)
        return original
