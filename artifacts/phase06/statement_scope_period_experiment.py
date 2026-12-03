"""Isolate statement scope and period mapping on opened #85 filings."""

import argparse
from dataclasses import asdict, replace
from datetime import date
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

from frag import dated_revenue as dated, revenue_selection as selection
from frag.income_html import UnsupportedLayout, table_grid
from frag.revenue import _normalize

from extractor_experiments import archive, calendar_candidates, corroborated_columns, period_matches
from fresh_lookup_holdout import PUBLIC, ROOT, block_sockets, json_bytes, mapping_checks, reviewed_cells, value_byte


YEAR_LIST = re.compile(r"Fiscal Years? 20\d{2}(?:,? (?:and )?20\d{2})+", re.I)
COMBINED = re.compile(r"Consolidated Statements? of (?:Income|Earnings) and Comprehensive Income", re.I)
EARNINGS = re.compile(r"(?:net (?:earnings|income)|operating (?:income|profit))", re.I)
COMPREHENSIVE = re.compile(r"(?:other )?comprehensive (?:income|loss)(?: \(loss\))?", re.I)
MONEY_CLAUSE = re.compile(r"\(dollars in (thousands|millions|billions), except per share amounts; shares in (?:thousands|millions|billions)\)", re.I)
SCALE = {"thousands": 1_000, "millions": 1_000_000, "billions": 1_000_000_000}


def visible(row):
    return [cell for cell in row if cell.text]


def alternate_heading(table):
    """Test a compound statement title and a title separated by a checked fiscal-year list."""
    for block in reversed(table.nearby):
        if COMBINED.fullmatch(block.text):
            labels = [cells[0].text for row in table.rows if (cells := visible(row))]
            income = next((index for index, label in enumerate(labels) if EARNINGS.fullmatch(label)), None)
            oci = next((index for index, label in enumerate(labels) if COMPREHENSIVE.fullmatch(label)), None)
            return block if income is not None and oci is not None and income < oci else None
        if selection._consolidated_heading(block.text):
            return block
        if YEAR_LIST.fullmatch(block.text):
            years = re.findall(r"20\d{2}", block.text)
            if not any([cell.text for cell in visible(row)] == years for row in table.rows[:4]):
                return None
        elif not selection.STATEMENT_CONTEXT.search(block.text) and dated.displayed_money_scale(block.text) is None:
            return None
    return None


def blank_total(document, table):
    """Check a terminal blank revenue total using the visible component columns."""
    rows = [row.cells for row in table_grid(table)]
    labels = [[cell for cell in row if cell.cell.text] for row in rows]
    sections = [index for index, row in enumerate(labels) if len(row) == 1 and row[0].cell.text.casefold() == "revenues"]
    if len(sections) != 1:
        return None
    section = sections[0]
    boundary = next((index for index in range(section + 1, len(rows)) if len(labels[index]) == 1
                     and re.fullmatch(r"(?:operating )?(?:costs and )?expenses", labels[index][0].cell.text, re.I)), None)
    if boundary is None or boundary - section < 4:
        return None
    number = boundary - 1
    total = labels[number]
    if not total or rows[number][0].cell.text or not all(_normalize(cell.cell.text, 1) for cell in total):
        return None
    contexts = [dated._statement_inline_dates(document, cell, dated._cover(document, "entitycentralindexkey"))
                for cell in total]
    if len(set(contexts)) != len(total) or len(total) < 2:
        return None
    parts = labels[section + 1:number]
    subtotals = [index for index, row in enumerate(parts) if row and row[0].cell.text.casefold() == "net fee revenues"]
    if len(subtotals) != 1:
        return None
    for cell in total:
        amounts = [[_normalize(entry.cell.text, 1) for entry in row[1:] if entry.columns == cell.columns
                    and _normalize(entry.cell.text, 1) is not None] for row in parts[subtotals[0]:]]
        if not all(len(values) == 1 for values in amounts):
            return None
        if sum(Decimal(values[0]) for values in amounts) != Decimal(_normalize(cell.cell.text, 1)):
            return None
    return number + 1


def scope_candidate(inventory):
    plausible = []
    for table in inventory.document.visible_tables:
        heading = selection._statement_heading(table)
        if heading is None:
            heading = alternate_heading(table)
        if heading is None:
            continue
        rows = selection._strongest_rows(selection._revenue_rows(inventory.document, table))
        checked = [row for row in rows if selection._supports_consolidated_total(inventory.document, table, row)]
        try:
            blank = blank_total(inventory.document, table)
        except UnsupportedLayout:
            blank = None
        if blank is not None:
            checked.append(blank)
        plausible.extend((selection._selection(table, number), table, heading) for number in dict.fromkeys(checked))
    return plausible[0] if len(plausible) == 1 else None


def caption_money_scale(text, read_scale):
    scale = read_scale(text)
    if scale is None and (clause := MONEY_CLAUSE.fullmatch(text)):
        scale = SCALE[clause[1].casefold()]
    return scale


def visible_scale(table, rows, row_number, *, statement_start=None, read_scale=dated.displayed_money_scale):
    matched = {}
    if table.caption is not None and (scale := caption_money_scale(table.caption.text, read_scale)) is not None:
        matched[scale] = table.caption
    surrounding = [caption for caption in (table.preamble, *table.nearby) if caption is not None]
    if statement_start is not None:
        surrounding = sorted(
            (caption for caption in surrounding if caption.position > statement_start),
            key=lambda caption: caption.position,
        )
    for caption in surrounding:
        if (scale := caption_money_scale(caption.text, read_scale)) is not None:
            matched[scale] = caption
        elif statement_start is not None:
            # A different block interrupts the statement's external caption.
            break
    for cell in (cell.cell for row in rows[:row_number - 1] for cell in row):
        if (scale := caption_money_scale(cell.text, read_scale)) is not None:
            matched[scale] = cell
    if len(matched) != 1:
        raise UnsupportedLayout("The visible monetary scale is missing or ambiguous.")
    return next(iter(matched.items()))


def mapped_amounts(inventory, candidate, table):
    periods = corroborated_columns(inventory, candidate)
    if not periods:
        return {}, "The visible fiscal years and in-cell durations did not agree."
    row_number = int(candidate.row_id.rsplit("-", 1)[1])
    rows = [row.cells for row in table_grid(table)]
    by_cell = {cell.physical_cell: cell for cell in rows[row_number - 1]}
    by_value = {year: by_cell[period["value"]["cell"]] for year, period in periods.items()}
    numeric = {cell.physical_cell for cell in by_cell.values() if _normalize(cell.cell.text, 1) is not None}
    if numeric != {cell.physical_cell for cell in by_value.values()}:
        return {}, "At least one visible value lacks an agreed annual mapping."
    try:
        scale, caption = visible_scale(table, rows, row_number)
    except UnsupportedLayout as exc:
        return {}, str(exc)
    document = inventory.document
    for year, cell in by_value.items():
        tag = cell.cell.inline_facts[0]
        attrs = tag.attrs
        units = document.unit_measures.get(attrs.get("unitref") or "", [])
        amount = _normalize(cell.cell.text, scale)
        if (len(units) != 1 or units[0].text.casefold() != "iso4217:usd"
                or (attrs.get("name") or "").casefold() not in dated.CONTRACT_REVENUE_CONCEPTS | {"us-gaap:revenues"}
                or not amount or amount.startswith("-") or amount != _normalize(tag.text, scale)
                or attrs.get("scale") != str(len(str(scale)) - 1) or attrs.get("sign") is not None
                or attrs.get("xsi:nil") in {"true", "1"} or attrs.get("format") not in {"ixt:num-dot-decimal", "ixt:numdotdecimal"}):
            return {}, "The visible and inline amount, unit, or scale disagree."
        head = periods[year]["header"]
        head_cell = next(cell for cell in rows[head["row"] - 1] if cell.physical_cell == head["cell"])
        periods[year].update(raw_amount=cell.cell.text, normalized_amount=amount, currency="USD", scale=scale,
                             unit_caption=caption.locator(), inline_fact=tag.locator(), raw_year_header=head_cell.cell.text)
    return periods, None


def candidate_calendar(inventory, candidate, periods, heading):
    evidence = calendar_candidates(inventory, candidate, periods)
    if len(periods) == 3:
        latest = date.fromisoformat(periods[max(periods)]["end"])
        dates = f"{latest:%B} {latest.day}, " + ", ".join(map(str, sorted(periods, reverse=True)[:-1]))
        dates += f", and {min(periods)}"
        prefix = heading.text.casefold() + " for the years ended " + dates.casefold()
        for block in inventory.document.blocks:
            if block.text.casefold() == prefix:
                evidence.append({"kind": "statement_index", "text": block.text, "locator": block.locator()})
    return evidence


def experiment(original, filing, review):
    inventory = selection.filing_inventory(original)
    if inventory.original_sha256 != filing["file_sha256"]["original.htm"]:
        raise ValueError(f"Unexpected original for {filing['ticker']}")
    source = {key: filing[key] for key in ("accession", "form", "filing_date", "source_url")}
    source.update(company=filing["issuer"], provenance={"kind": "local_original"})
    baseline = selection.run_rules(inventory, source, include_statement_periods=True)
    native_row = baseline["selected"]
    references = reviewed_cells(original, review)
    scope = scope_candidate(inventory)
    result = {"ticker": filing["ticker"], "sha256": inventory.original_sha256,
              "reviewed": {"table": review["dom_table"], "row": review["dom_row"]}, "arms": {}}
    for name, alternate_scope, alternate_periods in (
        ("baseline", False, False), ("scope_only", True, False),
        ("periods_only", False, True), ("scope_and_periods", True, True),
    ):
        picked = scope if alternate_scope else None
        if not alternate_scope and native_row:
            candidate = selection.Selection(**native_row)
            table = next(table for table in inventory.document.visible_tables if f"table-{table.number}" == candidate.table_id)
            picked = candidate, table, selection._statement_heading(table)
        if picked is None:
            result["arms"][name] = {"selected": None, "exact": 0, "status": "no_unique_scope"}
            continue
        candidate, table, heading = picked
        arm = {"selected": asdict(candidate), "heading": {"text": heading.text, "locator": heading.locator()}}
        if alternate_periods:
            periods, error = mapped_amounts(inventory, candidate, table)
            matches = period_matches(periods, references)
            exact = {}
            for year, reference in references.items():
                observation = periods.get(year, {})
                expected = reference["expected"]
                value = observation.get("value", {})
                exact[year] = bool(matches[year] and value.get("table") == review["dom_table"]
                                   and value.get("row") == review["dom_row"]
                                   and value_byte(original, value) == reference["value_cell_byte"]
                                   and value_byte(original, observation["header"]) in
                                   {cell["byte"] for cell in expected["header_cells"]}
                                   and all(observation[key] == expected[key]
                                           for key in ("raw_amount", "normalized_amount", "currency", "scale")))
            arm.update(periods=periods, exact=sum(exact.values()), matches=exact, error=error,
                       calendar_candidates=candidate_calendar(inventory, candidate, periods, heading),
                       status="diagnostic_only")
        else:
            native = baseline
            if name == "scope_only":
                rows = [row.cells for row in table_grid(table)]
                row_number = int(candidate.row_id.rsplit("-", 1)[1])
                label = selection.revenue_row_label(rows[row_number - 1])
                extracted = dated.inspect_original_revenue(
                    inventory.document, [replace(table, heading=heading)], inventory.lines,
                    {**source, "source_id": f"sha256:{inventory.original_sha256}"},
                    selected_label=(label.row, label.physical_cell),
                )
                native = selection.selection_result(candidate, extracted)
            checks = mapping_checks(original, review, references, native, "standalone", {})
            arm.update(exact=sum(obs["exact"] for obs in checks["observations"].values()),
                       verified=checks["verified_annual_facts"], status=native["stop"], diagnostics=native["diagnostics"],
                       unresolved={str(fact["reporting_period"]["fiscal_year"]): fact["unresolved_requirements"]
                                   for fact in native["observations"]})
        result["arms"][name] = arm
    return result


def mutate_near(original, position, before, after):
    """Edit one source fragment near its character locator in a synthetic copy."""
    lines = original.decode("utf-8").split("\n")
    line, column = position
    text = lines[line - 1]
    window = text[column:column + 800]
    if window.count(before) != 1:
        raise ValueError(f"Expected one mutation target near {position}: {before}")
    lines[line - 1] = text[:column] + window.replace(before, after) + text[column + len(window):]
    return "\n".join(lines).encode("utf-8")


def mutation_controls(original, review, ticker):
    inventory = selection.filing_inventory(original)
    table = next(table for table in inventory.document.visible_tables if table.number == review["dom_table"])
    row = table.rows[review["dom_row"] - 1]
    controls = []
    if ticker == "MAR":
        block = next(block for block in table.nearby if YEAR_LIST.fullmatch(block.text))
        component = next(cell for cells in table.rows[:review["dom_row"]] for cell in cells if cell.text == "5,067")
        controls = [
            ("disagreeing_fiscal_year_list", block.position, block.text, block.text.replace("2024", "2025"), "scope"),
            ("blank_total_component_mismatch", component.position, ">5,067<", ">5,068<", "scope"),
        ]
    elif ticker == "NOC":
        block = next(block for block in table.nearby if COMBINED.fullmatch(block.text))
        controls = [("oci_only_title", block.position, block.text, "CONSOLIDATED STATEMENTS OF COMPREHENSIVE INCOME", "scope")]
    elif ticker == "CSX":
        header = next(cell for cells in table.rows[:review["dom_row"]] for cell in cells if cell.text == "2024 (a)")
        first = next(cell for cell in row if cell.text == "14,540")
        prior = next(cell for cell in row if cell.text == "14,657")
        context = first.inline_facts[0].attrs["contextref"]
        wrong_context = prior.inline_facts[0].attrs["contextref"]
        controls = [
            ("duplicate_year_with_footnote", header.position, ">2024 </span>", ">2023 </span>", "periods"),
            ("visible_year_and_inline_duration_conflict", first.inline_facts[0].position,
             f'contextRef="{context}"', f'contextRef="{wrong_context}"', "periods"),
        ]
    elif ticker == "RTX":
        caption = next(cell for cells in table.rows[:review["dom_row"]] for cell in cells if MONEY_CLAUSE.fullmatch(cell.text))
        controls = [
            ("dollar_scale_conflicts_with_inline_scale", caption.position, "dollars in millions", "dollars in thousands", "periods"),
            ("share_scale_is_independent", caption.position, "; shares in millions)", "; shares in thousands)", "preserve"),
        ]
    results = {}
    for name, position, before, after, expected in controls:
        synthetic = mutate_near(original, position, before, after)
        altered = selection.filing_inventory(synthetic)
        scoped = scope_candidate(altered)
        mapped, error = mapped_amounts(altered, *scoped[:2]) if scoped else ({}, "Statement scope was rejected.")
        if expected == "scope":
            passed = scoped is None
        elif expected == "periods":
            passed = scoped is not None and not mapped
        else:
            passed = len(mapped) == len(review["observations"]) and all(
                period["scale"] == 1_000_000 for period in mapped.values()
            )
        if not passed:
            raise ValueError(f"Unexpected outcome for {ticker}/{name}: {scoped is not None}, {error}")
        results[name] = {"sha256": sha256(synthetic).hexdigest(), "selected": asdict(scoped[0]) if scoped else None,
                         "periods": mapped, "error": error}
    return results


def fixture_controls():
    controls = {}
    for name, expected in (("absent", None), ("distractor", "table-2/row-4")):
        path = ROOT / f"tests/fixtures/revenue-selection-{name}.html"
        candidate = scope_candidate(selection.filing_inventory(path.read_bytes()))
        selected = candidate[0].row_id if candidate else None
        if selected != expected:
            raise ValueError(f"Wrong scope decision for the synthetic {name} fixture: {selected}")
        controls[name] = selected
    return controls


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    freeze = json.loads((PUBLIC / "freeze.json").read_bytes())
    with (archive("runner/inputs.zip", freeze["runner_sha256"]) as runner,
          archive("scorer/expected.zip", freeze["scorer_sha256"]) as scorer):
        manifest = json.loads(runner.read("manifest.json"))
        reviews = {review["accession"]: review for review in json.loads(scorer.read("review.json"))["reviews"]}
        results = []
        for filing in manifest["sources"]:
            original, review = runner.read(filing["path"]), reviews[filing["accession"]]
            result = experiment(original, filing, review)
            result["synthetic_controls"] = mutation_controls(original, review, filing["ticker"])
            results.append(result)
            print(result["ticker"], {name: arm["exact"] for name, arm in result["arms"].items()}, flush=True)
    with args.output.open("xb") as output:
        output.write(json_bytes({"cases": results, "fixtures": fixture_controls()}))


if __name__ == "__main__":
    main()
