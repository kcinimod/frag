"""Replay the #66 extraction and filing-workflow baseline offline."""

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict, replace
from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256
import gzip
from io import BytesIO
import json
from pathlib import Path
import re
from shutil import rmtree
import subprocess
import sys
from typing import Any
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

from revenue_extraction_fresh_replay import FIELDS, block_sockets, hashed_bytes, locator_byte
from verify_expanded_extraction import visible_text

PHASE = Path(__file__).resolve().parent
ROOT = PHASE.parents[1]
EXPANDED = PHASE / "expanded-extraction"
REGRESSIONS = PHASE / "revenue-extraction-fresh"
BASELINE = "3f02b8d72f9c141f5cfdd5d063712777dbdf0066"
Record = dict[str, Any]

# #65 records the other twelve headings alongside their original value cells.
REGRESSION_TITLES = {
    "0000029534": "Consolidated Statements of Income",
    "0000200406": "consolidated statements of earnings",
    "0000764478": "Consolidated Statements of Earnings",
    "0000794367": "Consolidated Statements of Income",
}


def load_cases() -> list[tuple[str, Record, Record, bytes]]:
    seal = json.loads((EXPANDED / "receipt.json").read_bytes())["audit"]["sha256"]
    development = json.loads(hashed_bytes(EXPANDED / "development-review.json", seal["development_review"]))
    reviews = {review["accession"]: review for review in development["reviews"]}
    bundle = hashed_bytes(EXPANDED / "development-inputs.zip", seal["development_inputs"])
    cases = []
    with ZipFile(BytesIO(bundle)) as inputs:
        for source in json.loads(inputs.read("manifest.json"))["sources"]:
            original = inputs.read(source["path"])
            if sha256(original).hexdigest() != source["file_sha256"]["original.htm"]:
                raise ValueError(f"Development original differs for {source['accession']}.")
            cases.append(("development", source, reviews.pop(source["accession"]), original))
    if reviews or len(cases) != 12:
        raise ValueError("The development archive and reviewed references differ.")

    seal = json.loads((REGRESSIONS / "receipt.json").read_bytes())
    freeze = json.loads(hashed_bytes(REGRESSIONS / "freeze.json", seal["freeze_sha256"]))
    regressions = json.loads(hashed_bytes(REGRESSIONS / "review.json", seal["review_sha256"]))
    if len(regressions) != 4 or [review["source"] for review in regressions] != freeze["cases"]:
        raise ValueError("The #61 regression references differ from their freeze.")
    with ZipFile(EXPANDED / "regression-originals.zip") as inputs:
        for review in regressions:
            source = review["source"]
            original = inputs.read(f"{source['accession']}/original.htm")
            if sha256(original).hexdigest() != source["sha256"]["original.htm"]:
                raise ValueError(f"Regression original differs for {source['accession']}.")
            review = {
                **review, "statement_title": REGRESSION_TITLES[source["cik"]], "row_label": review["label"],
                "observations": [
                    {**obs, "dom_cell": obs["dom_physical_cell"], "original_byte_offset": obs["inline_start"]}
                    for obs in review["observations"]
                ],
            }
            cases.append(("issue-61", source, review, original))
    return cases


def exact_matches(original: bytes, reviewed: list[Record], facts: list[Record]) -> Record:
    displayed_years = []
    exact_years = []
    verified_years = []
    for review in reviewed:
        expected = review["observation"]
        year = expected["fiscal_year"]
        matches = [
            fact for fact in facts
            if all(fact[field] == expected[field] for field in FIELDS if field != "normalized_amount")
            and fact["normalized_amount"] is not None
            and Decimal(fact["normalized_amount"]) == Decimal(expected["normalized_amount"])
            and all(fact["reporting_period"][field] == expected[field] for field in ("fiscal_year", "end"))
            and locator_byte(original, fact["locators"]["value"]) == review["cell_byte_offset"]
        ]
        if len(matches) == 1:
            displayed_years.append(year)
            fact = matches[0]
            if fact["reporting_period"]["start"] == expected["start"]:
                exact_years.append(year)
                if fact["status"] == "verified":
                    verified_years.append(year)
    return {"displayed_years": displayed_years, "exact_years": exact_years, "verified_years": verified_years}


def audit_filing(
    cohort: str, source: Record, review: Record, original: bytes, *, candidate: bool = False,
) -> Record:
    from frag import dated_revenue as revenue
    from frag.income_html import UnsupportedLayout, table_grid
    from frag.revenue_selection import (
        Selection, _statement_heading, _supports_consolidated_total, filing_inventory, run_rules,
    )

    inventory = filing_inventory(original)
    document = inventory.document
    metadata = {field: source[field] for field in ("accession", "form", "filing_date", "source_url")}
    metadata.update(company=source["issuer"], provenance={"kind": "local_original"},
                    source_id=f"sha256:{inventory.original_sha256}")
    normal = run_rules(inventory, metadata)
    observations = review["observations"]
    table, = (candidate for candidate in document.visible_tables if candidate.number == review["dom_table"])
    row_number = review["dom_row"]
    row = table.rows[row_number - 1]
    label_number, label = next((i, cell) for i, cell in enumerate(row, 1) if cell.text)
    if visible_text(label.text) != visible_text(review["row_label"]):
        raise ValueError(f"Reviewed row resolves to a different label for {source['accession']}.")
    reviewed = []
    for obs in observations:
        # The browser and inventory can number physical cells differently.
        # Resolve the independently reviewed tag at its exact original byte.
        cell_number, cell = next(
            (number, entry) for number, entry in enumerate(row, 1)
            if any(tag.attrs.get("id") == obs["inline_id"]
                   and locator_byte(original, tag.locator()) == obs["original_byte_offset"]
                   for tag in entry.inline_facts)
        )
        reviewed.append({
            "observation": obs, "value_locator": cell.locator(),
            "cell_byte_offset": locator_byte(original, cell.locator()), "inventory_cell": cell_number,
        })

    title = visible_text(review["statement_title"])
    # Include cells of a preceding title-only table and blocks inside the statement.
    first_value = row[reviewed[0]["inventory_cell"] - 1].position
    headings = [
        entry for entry in [
            *document.blocks,
            *(cell for candidate in document.visible_tables if candidate.number <= table.number
              for candidate_row in candidate.rows for cell in candidate_row),
        ]
        if entry.position < first_value and title in visible_text(entry.text)
    ]
    heading = max(headings, key=lambda entry: entry.position)
    selection = asdict(Selection(f"table-{table.number}", f"table-{table.number}/row-{row_number}"))
    found_heading = _statement_heading(table)
    supports_total = _supports_consolidated_total(document, table, row_number)
    first_stop = normal["stop"]
    if normal["selected"] != selection:
        first_stop = (
            "statement_recognition" if found_heading is None else
            "row_recognition" if selection not in normal["candidates"] else "candidate_selection"
        )

    inline_checks: list[Record] = []
    annual_facts = revenue._annual_facts
    reviewed_ends = sorted(date.fromisoformat(obs["end"]) for obs in observations)
    prior_ends = dict(zip(reviewed_ends[1:], reviewed_ends[:-1], strict=True))

    def inspect_reviewed_inline(
        document: Any, statement: Any, periods: Any, cik: str, base: Record,
        diagnostics: list[Record], weeks: dict[int, int], qualified_years: set[int] | None = None,
    ) -> list[Record]:
        # This existing boundary accepts a value cell, period and amount separately.
        # Keep the mapper's actual layout policy, inherited scale and calendar constraints.
        cells = table_grid(table)[row_number - 1].cells
        for item in reviewed:
            obs = item["observation"]
            year = obs["fiscal_year"]
            end = date.fromisoformat(obs["end"])
            prior_end = prior_ends.get(end)
            if end in statement.calendar_starts:
                prior_end = statement.calendar_starts[end] - timedelta(days=1)
            if statement.fiscal_labels and statement.external_annual_header is None:
                weekday = statement.disclosed_year_end_weekday
                prior_end = revenue._fiscal_week_year_end(year - 1, weekday if weekday is not None else 6)
            result: Record = {"fiscal_year": year, "status": "matched", "diagnostic": None}
            fact: Record = {"normalized_amount": obs["normalized_amount"], "reporting_period": {}, "locators": {}}
            try:
                revenue._verify_inline(
                    document, statement, cells[item["inventory_cell"] - 1], end, prior_end, cik, fact, weeks.get(year),
                )
            except UnsupportedLayout as exc:
                result.update(status="rejected", diagnostic=str(exc))
            else:
                result["inline_start"] = fact["reporting_period"]["start"]
                if result["inline_start"] != obs["start"]:
                    result.update(status="mismatch", diagnostic="Inline start differs from the reviewed period.")
            inline_checks.append(result)
        return annual_facts(document, statement, periods, cik, base, diagnostics, weeks, qualified_years)

    # Bypass selection only. Preserve units, issuer, fiscal headers and value mapping from the original.
    # If the selector found the heading already, use the same heading it passed to the inspector.
    heading = found_heading if found_heading is not None else heading
    with patch.object(revenue, "_annual_facts", inspect_reviewed_inline):
        diagnostic = revenue.inspect_original_revenue(
            document, [replace(table, heading=heading)], inventory.lines, metadata,
            selected_label=(row_number, label_number),
        )
    normal_score = exact_matches(original, reviewed, normal["observations"])
    reviewed_score = exact_matches(original, reviewed, diagnostic["facts"])
    inline_status = "ran" if inline_checks else "mapping_did_not_supply_verifier_inputs"
    if candidate and not inline_checks and diagnostic["facts"]:
        # Expanded layouts verify inline evidence as part of mapping the actual columns.
        inline_status = "corroborated_during_mapping"
        by_year = {fact["reporting_period"]["fiscal_year"]: fact for fact in diagnostic["facts"]}
        for item in reviewed:
            expected = item["observation"]
            year = expected["fiscal_year"]
            fact = by_year.get(year)
            inline = fact and fact["inline_xbrl"]
            start = fact["reporting_period"]["start"] if inline else None
            matched = bool(inline and start == expected["start"]
                           and fact["reporting_period"]["end"] == expected["end"]
                           and locator_byte(original, fact["locators"]["value"]) == item["cell_byte_offset"])
            inline_checks.append({
                "fiscal_year": year, "status": "matched" if matched else "mismatch" if inline else "not_mapped",
                "inline_start": start,
                "diagnostic": None if matched else "The reviewed cell and period did not receive inline corroboration.",
            })
    return {
        "cohort": cohort, "issuer": source["issuer"], "accession": source["accession"],
        "source_url": source["source_url"], "original_sha256": inventory.original_sha256,
        "first_stop": first_stop, "reviewed_input": {
            "selection": selection, "row_label": label.text, "heading": heading.text,
            "heading_locator": heading.locator(), "reviewed_heading": review["statement_title"],
            "table_locator": table.locator(),
            "fiscal_header_rows": [
                [cell.text for cell in header] for header in table.rows[:row_number - 1]
            ],
            "observations": reviewed,
        },
        "selector_checks": {"recognized_heading": found_heading is not None, "supported_total": supports_total},
        "normal": {**normal, **normal_score, "reviewed_selection_matched": normal["selected"] == selection},
        "reviewed_selection": {**diagnostic, **reviewed_score},
        "reviewed_inline_verification": {
            "status": inline_status,
            "observations": inline_checks,
        },
    }


def fiscal_header_cause(rows: list[list[str]], diagnostic: str) -> str:
    if diagnostic != "Expected one shared fiscal year-end above the revenue row.":
        return diagnostic
    headers = [text for row in rows for text in row]
    full_dates = {text for text in headers if re.fullmatch(r"[A-Za-z]+ \d{1,2}, \d{4}", text)}
    if len(full_dates) == 3 and any(re.fullmatch(r"(?:for the )?fiscal years? ended", text, re.I) for text in headers):
        return "Fiscal Year(s) Ended with full date columns missed by header rules"
    if any(re.search(r"years? ended december 31", text, re.I) for text in headers):
        return "Calendar year-end combined with title or units missed by header rules"
    if len({text for text in headers if re.fullmatch(r"(?:19|20)\d{2}", text)}) == 3:
        return "Year-only columns lack an explicit year-end in the table headers"
    return diagnostic


def summarize(cases: list[Record]) -> Record:
    causes: dict[tuple[str, str], set[str]] = defaultdict(set)
    for case in cases:
        issuer = case["issuer"]
        if not case["selector_checks"]["recognized_heading"]:
            causes["selection", "Reviewed statement heading not recognized"].add(issuer)
        if not case["selector_checks"]["supported_total"]:
            causes["selection", "Reviewed consolidated total not supported by row rules"].add(issuer)
        requirements = {requirement for fact in case["reviewed_selection"]["facts"]
                        for requirement in fact["unresolved_requirements"]}
        for diagnostic in case["reviewed_selection"]["diagnostics"]:
            code = diagnostic["code"]
            message = diagnostic["message"]
            if (message == "The applicable filing disclosures could not be established."
                    and "applicable_notes" in requirements):
                continue
            stage = {
                "unsupported_layout": "mapping", "unsupported_notes": "verification",
                "unsupported_observation": "observation",
            }.get(code, code)
            if stage == "mapping":
                message = fiscal_header_cause(case["reviewed_input"]["fiscal_header_rows"], message)
            causes[stage, message].add(issuer)
        for requirement in requirements:
            causes["verification requirement", requirement].add(issuer)
        for observation in case["reviewed_inline_verification"]["observations"]:
            if observation["diagnostic"]:
                causes["reviewed inline verification", observation["diagnostic"]].add(issuer)

    def totals(group: list[Record]) -> Record:
        return {
            "issuers": len(group),
            "observations": sum(len(case["reviewed_input"]["observations"]) for case in group),
            "first_stops": dict(Counter(case["first_stop"] or "none" for case in group)),
            "normal_reviewed_rows": sum(case["normal"]["reviewed_selection_matched"] for case in group),
            "reviewed_inline": {
                "issuers_reached": sum(
                    case["reviewed_inline_verification"]["status"] in {"ran", "corroborated_during_mapping"}
                    for case in group
                ),
                "matched_observations": sum(
                    result["status"] == "matched" for case in group
                    for result in case["reviewed_inline_verification"]["observations"]
                ),
            },
            **{
                stage: {
                    metric: {
                        "observations": sum(len(case[stage][metric]) for case in group),
                        "complete_issuers": sum(
                            len(case[stage][metric]) == len(case["reviewed_input"]["observations"])
                            for case in group
                        ),
                    }
                    for metric in ("displayed_years", "exact_years", "verified_years")
                }
                for stage in ("normal", "reviewed_selection")
            },
        }

    return {
        "all": totals(cases),
        **{group: totals([case for case in cases if case["cohort"] == group])
           for group in ("development", "issue-61")},
        "causes_by_affected_issuers": [
            {"stage": stage, "cause": cause, "issuer_count": len(issuers), "issuers": sorted(issuers)}
            for (stage, cause), issuers in sorted(causes.items(), key=lambda entry: (-len(entry[1]), entry[0]))
        ],
    }


def replay_workflow(work: Path) -> Record:
    sys.path.insert(0, str(PHASE.parent / "phase04"))
    from sec_holdout_runner import ingest, replay_case

    manifest = json.loads((PHASE.parent / "phase05/inputs.json").read_bytes())
    earlier_archives = {source["accession"]: ROOT / source["archive"] for source in manifest["sources"]}
    groups = {}
    for group in ("earlier", "opened"):
        saved = PHASE / f"continuation-regression-{group}-live.json.gz"
        payload = saved.read_bytes()
        retained = json.loads(gzip.decompress(payload))
        group_work = work / group
        group_work.mkdir()
        store = group_work / "store"
        sources = {}
        for key, entry in retained["sources"].items():
            filing = entry["evidence"]
            name = filing["source_url"].rsplit("/", 1)[1]
            archive = earlier_archives[key] if group == "earlier" else PHASE / "originals" / f"{name}.gz"
            raw = gzip.decompress(archive.read_bytes())
            if sha256(raw).hexdigest() != filing["source_hash"]:
                raise ValueError(f"Retained filing differs for {key}.")
            original = group_work / name
            original.write_bytes(raw)
            sources[key] = ingest(store, original, {**filing, "issuer": filing["company"]})
            if sources[key].get("source_hash") != filing["source_hash"]:
                raise ValueError(f"Could not ingest retained filing {key}: {sources[key]}")
        results = []
        for row in retained["cases"]:
            case = row["case"]
            for mode in ("cold", "warm"):
                prior = row[mode]
                replay = replay_case(
                    store, {**case, "case_id": f"{case['case_id']}-{mode}"}, sources[case["source_id"]], prior,
                )
                results.append({
                    "case_id": case["case_id"], "mode": mode, "question": case["question"],
                    "expected_status": prior["result"]["status"],
                    "original_citations": len(prior["citations"]), **replay,
                })
        groups[group] = {
            "saved_run": saved.name, "saved_run_sha256": sha256(payload).hexdigest(), "replays": results,
            "matched_by_result_status": dict(Counter(
                result["expected_status"] for result in results if result["status"] == "matched"
            )),
            "matched": sum(result["status"] == "matched" for result in results),
            "citation_responses_matched": sum(
                result["original_citations"] for result in results if result["status"] == "matched"
            ),
        }
    return groups


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("--candidate", metavar="REVISION", help="Replay an archived candidate Git revision.")
    args = cli.parse_args()
    work = args.output.resolve().parent / f"frag-issue66-{uuid4().hex}"
    work.mkdir()
    try:
        revision = subprocess.check_output(
            ["git", "rev-parse", "--verify", f"{args.candidate}^{{commit}}"], cwd=ROOT, text=True,
        ).strip() if args.candidate else BASELINE
        archive = work / "source.zip"
        subprocess.run(
            ["git", "archive", "--format=zip", f"--output={archive}", revision, "src/frag"],
            cwd=ROOT, check=True,
        )
        sys.path.insert(0, f"{archive}/src")
        sys.addaudithook(block_sockets)
        cases = [audit_filing(*case, candidate=bool(args.candidate)) for case in load_cases()]
        report = {"baseline": BASELINE, "summary": summarize(cases), "cases": cases, "workflow": replay_workflow(work)}
        if args.candidate:
            report["candidate"] = revision
            with ZipFile(archive) as bundled:
                report["candidate_source_sha256"] = {
                    entry: sha256(bundled.read(entry)).hexdigest()
                    for entry in sorted(bundled.namelist()) if not entry.endswith("/")
                }
    finally:
        rmtree(work)
    with args.output.open("xb") as stream:
        stream.write((json.dumps(report, indent=2, sort_keys=True) + "\n").encode())


if __name__ == "__main__":
    main()
