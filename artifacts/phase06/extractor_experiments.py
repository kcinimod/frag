"""Run development diagnostics on the opened issue #85 originals."""

import argparse
from dataclasses import asdict, replace
from datetime import date
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

from frag import dated_revenue, revenue_selection as selection
from frag.citations import citation_text
from frag.income_html import UnsupportedLayout, table_grid
from frag.lookup import ask_revenue
from frag.store import SourceError
from frag.verification import inspect_revenue

from fresh_lookup_holdout import (
    PUBLIC, ROOT, block_sockets, json_bytes, lookup_plan, mapping_checks, reviewed_cells,
    score_answer, score_lookup_absence,
)

VISIBLE_YEAR = re.compile(r"(20\d{2})(?:\s+\([a-z]\))?", re.IGNORECASE)
ANNUAL_CAPTION = re.compile(r"Years Ended ([A-Z][a-z]+ \d{1,2}),?", re.IGNORECASE)
FISCAL_DISCLOSURE = re.compile(r"\bfiscal years ended\b|\bstatements? of (?:income|earnings|operations)\b", re.I)
REVENUE_EXTENSION = re.compile(r"(?!us-gaap:|dei:)[^:]+:[a-z]*(?:revenues?|netsales|totalsales)", re.I)


def archive(relative_path, expected_hash):
    payload = (PUBLIC / relative_path).read_bytes()
    if sha256(payload).hexdigest() != expected_hash:
        raise ValueError(f"Unexpected archive hash for {relative_path}")
    return ZipFile(BytesIO(payload))


def visible_headers(inventory, reviewed):
    document = inventory.document
    table = next(table for table in document.visible_tables if f"table-{table.number}" == reviewed.table_id)
    row_number = int(reviewed.row_id.rsplit("-", 1)[1])
    cover_end = dated_revenue._original_cover_end(document)
    if cover_end is None:
        return {"years": [], "error": "Missing filing cover end"}
    focus = dated_revenue._statement_fiscal_focus(
        document, dated_revenue._cover(document, "entitycentralindexkey"), cover_end,
    )
    try:
        rows = [row.cells for row in table_grid(table)]
        label = selection.revenue_row_label(rows[row_number - 1])
        _, periods = dated_revenue._visible_period_headers(rows[:row_number - 1], label, cover_end, focus)
    except UnsupportedLayout as exc:
        return {"years": [], "error": str(exc)}
    return {"years": sorted(periods)}


def extension_view(cell):
    """Map a plausible extension concept for candidate discovery while retaining original evidence."""
    facts = []
    for fact in cell.inline_facts:
        name = fact.attrs.get("name") or ""
        if REVENUE_EXTENSION.fullmatch(name):
            fact = replace(fact, attrs={**fact.attrs, "name": "us-gaap:Revenues"})
        facts.append(fact)
    return replace(cell, inline_facts=facts)


def inline_candidates(inventory, *, include_extensions=False):
    """Find original rows using same-issuer, annual, USD, in-cell revenue facts."""
    candidates = []
    for table in inventory.document.visible_tables:
        for number, row in enumerate(table.rows, 1):
            # The existing tag check expects a label before the amounts.
            cells = row
            visible = [cell for cell in cells if cell.text]
            if not visible:
                continue
            if visible[0].inline_facts and selection._normalize(visible[0].text, 1) is not None:
                cells = [selection.Cell(position=visible[0].position, parts=["Unlabeled"]), *row]
            if include_extensions:
                cells = [extension_view(cell) if cell.inline_facts else cell for cell in cells]
            if selection._tagged_annual_revenue(inventory.document, cells, aggregate=True):
                candidates.append(selection._selection(table, number))
    return candidates


def extension_control(original, review):
    target = review["observations"]
    for expected in target:
        quoted_id = re.escape(expected["inline_id"].encode())
        pattern = rb'<ix:nonfraction\b(?=[^>]*\bid="' + quoted_id + rb'")[^>]*>'

        def change(match):
            concept = expected["inline_concept"].encode()
            if b'name="' + concept + b'"' not in match[0]:
                raise ValueError(f"Unexpected concept for {expected['inline_id']}")
            return match[0].replace(concept, b"mar:TestConsolidatedRevenue", 1)

        original, count = re.subn(pattern, change, original, flags=re.IGNORECASE)
        if count != 1:
            raise ValueError(f"Expected one extension mutation site for {expected['inline_id']}")
    inventory = selection.filing_inventory(original)
    table = f"table-{review['dom_table']}"
    target_row = selection.Selection(table, f"{table}/row-{review['dom_row']}")
    return {"original_sha256": inventory.original_sha256, "reviewed": asdict(target_row),
            "standard": [asdict(row) for row in inline_candidates(inventory)],
            "with_extensions": [asdict(row) for row in inline_candidates(inventory, include_extensions=True)]}


def corroborated_columns(inventory, reviewed):
    """Probe visible year cells aligned to in-cell annual durations on a reviewed row."""
    document = inventory.document
    table = next(table for table in document.visible_tables if f"table-{table.number}" == reviewed.table_id)
    row_number = int(reviewed.row_id.rsplit("-", 1)[1])
    cik = dated_revenue._cover(document, "entitycentralindexkey")
    cover_end = dated_revenue._original_cover_end(document)
    if cover_end is None:
        return {}
    focus = dated_revenue._statement_fiscal_focus(document, cik, cover_end)
    offset = cover_end.year - int(focus.text) if focus else 0
    try:
        rows = [row.cells for row in table_grid(table)]
        values = [cell for cell in rows[row_number - 1] if cell.cell.inline_facts
                  and selection._normalize(cell.cell.text, 1) is not None]
        periods = {}
        for value in values:
            headers = [cell for row in rows[:row_number - 1] for cell in row
                       if VISIBLE_YEAR.fullmatch(cell.cell.text) and set(value.columns) <= set(cell.columns)]
            if len(headers) != 1:
                return {}
            header = headers[0]
            year = int(header.cell.text[:4])
            start, end = dated_revenue._statement_inline_dates(document, value, cik)
            if year in periods or end.year != year + offset:
                return {}
            periods[year] = {"start": start.isoformat(), "end": end.isoformat(),
                             "header": header.locator(table), "value": value.locator(table)}
        ordered = sorted(periods)
        if (len(ordered) < 2 or ordered != list(range(ordered[0], ordered[-1] + 1))
                or periods[ordered[-1]]["end"] != cover_end.isoformat()
                or len({period["header"]["row"] for period in periods.values()}) != 1):
            return {}
        for prior, current in zip(ordered, ordered[1:]):
            if (date.fromisoformat(periods[current]["start"]) - date.fromisoformat(periods[prior]["end"])).days != 1:
                return {}
        return periods
    except UnsupportedLayout:
        return {}


def calendar_candidates(inventory, reviewed, periods):
    if not periods:
        return []
    table = next(table for table in inventory.document.visible_tables if f"table-{table.number}" == reviewed.table_id)
    row_number = int(reviewed.row_id.rsplit("-", 1)[1])
    ends = [date.fromisoformat(period["end"]) for period in periods.values()]
    caption = f"{ends[0]:%B} {ends[0].day}"
    candidates = []
    if all((end.month, end.day) == (ends[0].month, ends[0].day) for end in ends):
        for row in table.rows[:row_number - 1]:
            for cell in row:
                match = ANNUAL_CAPTION.fullmatch(cell.text)
                if match and match[1].casefold() == caption.casefold():
                    candidates.append({"kind": "shared_caption", "text": cell.text, "locator": cell.locator()})
    full_dates = [f"{end:%B} {end.day}, {end.year}" for end in ends]
    for block in inventory.document.blocks:
        if FISCAL_DISCLOSURE.search(block.text) and all(value in block.text for value in full_dates):
            candidates.append({"kind": "explicit_dates", "text": block.text, "locator": block.locator()})
    return candidates


def period_matches(periods, references):
    matches = {}
    for year, reference in references.items():
        period = periods.get(year)
        expected = reference["expected"]
        matches[year] = bool(
            period and period["start"] == expected["start"] and period["end"] == expected["end"]
            and period["value"]["cell"] == expected["dom_cell"]
            and any((period["header"]["row"], period["header"]["cell"]) == (cell["row"], cell["cell"])
                    for cell in expected["header_cells"])
        )
    return matches


def evidence_conflicts():
    original = gzip.decompress((ROOT / "artifacts/phase05/originals/amzn-20231231.htm.gz").read_bytes())
    marker = b'id="f-137">574,785</ix:nonFraction>'
    header = b'<xbrli:unit id="usd"><xbrli:measure>iso4217:USD'
    mutations = {
        "original": (marker, marker),
        "benign_hidden_span": (marker, marker + b'\n<span hidden>9</span>'),
        "benign_visible_whitespace": (marker, marker.replace(b">574", b"> 574")),
        "displayed_amount_conflict": (marker, marker + b"9"),
        "inline_scale_conflict": (b'scale="6" id="f-137"', b'scale="3" id="f-137"'),
        "inline_currency_conflict": (header, header.replace(b"USD", b"CAD")),
    }
    results = {}
    for name, (before, after) in mutations.items():
        if original.count(before) != 1:
            raise ValueError(f"Expected one mutation site for {name}")
        payload = original.replace(before, after, 1)
        digest = sha256(payload).hexdigest()
        source = {"source_id": f"sha256:{digest}", "source_hash": digest, "company": None,
                  "form": None, "accession": None, "filing_date": None, "source_url": None,
                  "provenance": {"kind": "local_original"}}
        evidence = inspect_revenue(payload, source)
        answer = ask_revenue(source | evidence, "What was revenue in FY2023?", lookup_plan)
        fact = answer.get("fact")
        results[name] = {"status": answer["status"], "reason": answer.get("reason"),
                         "message": answer.get("message"),
                         "reported_amount": fact["normalized_amount"] if fact else None,
                         "value_locator": fact["locators"]["value"] if fact else None}
    return results


def run_case(original, filing, review, questions):
    digest = sha256(original).hexdigest()
    if digest != filing["file_sha256"]["original.htm"]:
        raise ValueError(f"Unexpected original hash for {filing['accession']}")
    source = {key: filing[key] for key in ("accession", "form", "filing_date", "source_url")}
    source.update(company=filing["issuer"], provenance={"kind": "local_original"},
                  source_id=f"sha256:{digest}", source_hash=digest)
    inventory = selection.filing_inventory(original)
    normal = selection.run_rules(inventory, source, include_statement_periods=True)
    table = f"table-{review['dom_table']}"
    reviewed = selection.Selection(table, f"{table}/row-{review['dom_row']}")
    supplied = selection.extract_selection(inventory, source, reviewed, include_statement_periods=True)
    tagged = inline_candidates(inventory)
    with_extensions = inline_candidates(inventory, include_extensions=True)
    expected_cells = reviewed_cells(original, review)
    arms = {"normal": normal, "reviewed_row_supplied": supplied}
    outcomes = {}
    for arm, result in arms.items():
        matches = mapping_checks(original, review, expected_cells, result, "standalone", {})
        evidence = {**result, "facts": result["observations"]}
        answers = {}
        for question in questions:
            answer = ask_revenue(source | evidence, question["question"], lookup_plan)
            excerpts = {}
            for citation in answer.get("citations", []):
                try:
                    excerpts[citation["id"]] = {"text": citation_text(original, digest, citation)}
                except SourceError as exc:
                    excerpts[citation["id"]] = {"error": str(exc)}
            record = {"answer": answer, "excerpts": excerpts}
            if answer.get("reason") == "absent":
                outcome = score_lookup_absence(original, record, question, evidence, review)
            else:
                observation = matches["observations"].get(question["fiscal_year"])
                outcome = score_answer(original, record, question, observation, evidence, review)
            answers[question["case_id"]] = {"outcome": outcome, "record": record}
        outcomes[arm] = {"stop": result["stop"], "diagnostics": result["diagnostics"],
                         "checks": matches, "periods": result.get("statement_periods"), "answers": answers}
    tagged_checks = []
    for candidate in tagged:
        if candidate != reviewed:
            result = selection.extract_selection(inventory, source, candidate)
            tagged_checks.append({"candidate": asdict(candidate), "stop": result["stop"],
                                  "verified": sum(fact["status"] == "verified" for fact in result["observations"])})
    periods = corroborated_columns(inventory, reviewed)
    return {"ticker": filing["ticker"], "reviewed": asdict(reviewed), "heading_first": normal["candidates"],
            "inline": [asdict(candidate) for candidate in tagged], "other_inline_candidates": tagged_checks,
            "inline_with_extensions": [asdict(candidate) for candidate in with_extensions],
            "extension_control": extension_control(original, review) if filing["ticker"] == "MAR" else None,
            "visible_headers_with_cover": visible_headers(inventory, reviewed),
            "visible_headers_with_inline_durations": periods, "period_matches": period_matches(periods, expected_cells),
            "fiscal_calendar_candidates": calendar_candidates(inventory, reviewed, periods),
            "absent_questions": [question["case_id"] for question in questions if question["expected"] == "absent_period"],
            **outcomes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    freeze = json.loads((PUBLIC / "freeze.json").read_bytes())
    with (archive("runner/inputs.zip", freeze["runner_sha256"]) as runner,
          archive("scorer/expected.zip", freeze["scorer_sha256"]) as scorer):
        manifest = json.loads(runner.read("manifest.json"))
        reference = json.loads(scorer.read("review.json"))
        reviews = {review["accession"]: review for review in reference["reviews"]}
        prompts = {case["case_id"]: case["question"] for case in manifest["questions"]}
        cases = []
        for filing in manifest["sources"]:
            accession = filing["accession"]
            questions = [case | {"question": prompts[case["case_id"]]}
                         for case in reference["expected"] if case["accession"] == accession]
            cases.append(run_case(runner.read(filing["path"]), filing, reviews[accession], questions))
            print(filing["ticker"], flush=True)
    with args.output.open("xb") as output:
        output.write(json_bytes({"cases": cases, "evidence_conflicts": evidence_conflicts()}))


if __name__ == "__main__":
    main()
