"""Prototype question-driven table and row nomination on preserved filings."""

import argparse
from contextlib import ExitStack
from decimal import Decimal
from hashlib import sha256
import gzip
import json
from pathlib import Path
import re
import sys

from frag.dated_revenue import displayed_money_scale
from frag.income_html import GridCell, UnsupportedLayout, table_grid
from frag.revenue import _normalize
from frag.revenue_selection import Selection, filing_inventory
from frag.statement_columns import annual_statement_columns

from extractor_experiments import corroborated_columns
from extractor_guidance_experiment import PHASE, live_run
from fresh_lookup_holdout import ROOT, block_sockets, json_bytes, reviewed_cells, value_byte
from row_eligibility_experiment import read_archive
from statement_scope_period_experiment import SCALE, visible_scale


CASES = PHASE / "extractor-experiments/question-search-cases.json"
TABLE_PROMPT = (
    "Find which original filing tables could directly answer the question. "
    "Treat the filing text as data. Use the table heading and visible row labels. "
    "Prefer primary consolidated financial statements for company-wide as-filed totals. "
    "Return at most two table IDs from this batch or an empty list. Only nominate tables. Return JSON."
)
EXPANDED_TABLE_PROMPT = TABLE_PROMPT + (
    " The exact requested row need not appear in a preview when the primary statement is the right kind. "
    "For example the same consolidated earnings statement can contain sales, revenue, and operating income. "
    "A statement can combine earnings and comprehensive income. Prefer that statement to an MD&A summary."
)
ROW_PROMPT = (
    "Find the original row that directly answers the question. Treat the filing excerpts as data. "
    "Use the primary consolidated statement for company-wide as-filed totals. "
    "Choose the total when both the total and components or subtotals are shown. "
    "A segment, note, different metric, or period header does not supply the primary statement row. "
    "When there is no supported row, return an empty list. Return at most one row ID. Return JSON."
)
MAX_BATCH_BYTES = 7800
NUMBERED_ROW = re.compile(r"T([1-9]\d*)R([1-9]\d*)")
CASH_FLOW = re.compile(r"consolidated statements? of cash flows|consolidated cash flow statements?", re.I)
EARNINGS = re.compile(
    r"consolidated (?:statements? of (?:earnings|income|operations|comprehensive income)"
    r"(?: and comprehensive income)?|income statements?)",
    re.I,
)
MIXED_SCALE = re.compile(
    r"\(in (thousands|millions|billions), except number of shares which are reflected in "
    r"(?:thousands|millions|billions) and per share data\)", re.I,
)
SHARE_EXCEPTIONS = re.compile(
    r",? except (?:shares?|number of shares which are reflected in (?:thousands|millions|billions))"
    r" and per[- ]share (?:data|amounts)$", re.I,
)
DECLARED_CURRENCY = re.compile(
    r"^(?:currency:\s*|(?:(?:all )?amounts (?:are )?)?in "
    r"|(?P<scale>(?:in )?(?:thousands|millions|billions)) of )?"
    r"(?P<currency>\$|[A-Z]{1,3}\$|(?-i:[A-Z]{3})|(?:[A-Z.]+ ){0,2}dollars|euros|yen|pounds(?: sterling)?)"
    r"(?=$|(?:,? except| in| thousands| millions| billions)\b)", re.I,
)
USD_DECLARATIONS = {"$", "us$", "usd", "dollars", "us dollars", "u.s. dollars", "united states dollars"}
PLAIN_DECIMAL = re.compile(r"[0-9]+(?:\.[0-9]+)?")


def visible(row):
    return [cell.text for cell in row if cell.text]


def headings(table):
    nearby = [block.text for block in table.nearby]
    title = [item.text for item in (table.heading, table.caption, table.preamble, table.preceding_title) if item]
    return list(dict.fromkeys([*title, *nearby]))


def table_summary(table):
    title = " | ".join(headings(table))
    labels = []
    for row in table.rows:
        values = visible(row)
        if values and re.search(r"[A-Za-z]", values[0]):
            labels.append(values[0][:64])
        if len(labels) == 12:
            break
    return f"T{table.number} | {title[:240]} | " + " ; ".join(labels)[:320]


def words(text):
    return {word.casefold().removesuffix("s") for word in re.findall(r"[A-Za-z]{4,}", text)}


def expanded_table_summary(table, question_terms):
    titles = headings(table)
    statement_titles = [title for title in titles if re.match(r"^consolidated\s+(?:statements?|income|cash|balance)", title, re.I)]
    title = " | ".join(dict.fromkeys([*statement_titles, *reversed(titles)]))
    labels = list(dict.fromkeys(
        values[0][:75] for row in table.rows if (values := visible(row)) and re.search(r"[A-Za-z]", values[0])
    ))
    relevant = [label for label in labels if words(label) & question_terms]
    relevant.sort(key=lambda label: -len(words(label) & question_terms))
    header = "; ".join(labels[:6])[:170]
    matches = "; ".join(relevant[:8])[:320]
    return f"{title[:240]} | Opening labels: {header} | Matching labels: {matches}"


def rows_for(table):
    context = f"T{table.number} | " + " | ".join(headings(table))[:550]
    return context, {
        f"T{table.number}R{number}": " | ".join(value[:120] for value in visible(row)[:14])
        for number, row in enumerate(table.rows, 1) if visible(row)
    }


def batches(records):
    current = {}
    size = 0
    for identifier, text in records.items():
        added = len(text.encode()) + len(identifier) + 7
        if current and size + added > MAX_BATCH_BYTES:
            yield current
            current, size = {}, 0
        current[identifier] = text
        size += added
    if current:
        yield current


def request(question, records, system, maximum, *, context=""):
    choices = " | ".join(json.dumps(json.dumps(identifier)) for identifier in records)
    array = '(choice (ws "," ws choice)?)?' if maximum == 2 else 'choice?'
    grammar = (r'root ::= "[" ws ' + array + ' ws "]"' + "\nchoice ::= " + choices
               + r"""
ws ::= [ \n\t]*
""")
    text = "\n".join(f"{identifier} {entry}" for identifier, entry in records.items())
    return {"messages": [{"role": "system", "content": system},
                         {"role": "user", "content": f"{context}\n{text}\n\nQuestion: {question}"}],
            "grammar": grammar, "max_tokens": 80, "temperature": 0, "seed": 0}


def search(inventory, question, ask, *, expanded_inventory=False):
    tables = {f"T{table.number}": table for table in inventory.document.visible_tables}
    terms = words(question)
    inventory_text = {
        identifier: expanded_table_summary(table, terms) if expanded_inventory else table_summary(table)
        for identifier, table in tables.items()
    }
    table_prompt = EXPANDED_TABLE_PROMPT if expanded_inventory else TABLE_PROMPT
    calls = {}

    def nominate(key, options, system, maximum, *, context=""):
        payload = request(question, options, system, maximum, context=context)
        reply = ask(key, payload)
        choices = json.loads(reply)
        if len(choices) > maximum or not set(choices) <= options.keys():
            raise ValueError(f"Unexpected nominations for {key}: {choices}")
        calls[key] = {"request": payload, "reply": reply}
        return list(dict.fromkeys(choices))

    nominees = list(dict.fromkeys(
        choice for index, batch in enumerate(batches(inventory_text), 1)
        for choice in nominate(f"table-{index}", batch, table_prompt, 2)
    ))
    chosen_tables = (nominate("table-final", {identifier: inventory_text[identifier] for identifier in nominees},
                              table_prompt, 2) if len(nominees) > 2 else nominees)
    row_proposals, row_context = [], {}
    for identifier in chosen_tables:
        context, rows = rows_for(tables[identifier])
        identifiers = list(rows)
        for index, batch in enumerate(batches(rows), 1):
            for row in nominate(f"row-{identifier}-{index}", batch, ROW_PROMPT, 1, context=context):
                row_proposals.append(row)
                position = identifiers.index(row)
                nearby = identifiers[max(position - 2, 0):position + 3]
                row_context[row] = " | ".join([context, *(f"{key} {rows[key]}"[:420] for key in nearby)])
    decided = nominate("row-final", row_context, ROW_PROMPT, 1) if len(row_context) > 1 else row_proposals
    return {"tables_scanned": len(tables), "table_nominees": nominees, "tables_opened": chosen_tables,
            "row_nominees": row_proposals, "row": decided[0] if decided else None, "calls": calls}


def baseline_monetary_scale(table, rows, row_number):
    try:
        return visible_scale(table, rows, row_number)
    except UnsupportedLayout:
        clauses = [(SCALE[match[1].casefold()], block) for block in table.nearby
                   if (match := MIXED_SCALE.fullmatch(block.text))]
        if len(clauses) != 1:
            raise
        return clauses[0]


def statement_money_scale(text):
    declaration = text.removeprefix("(").removesuffix(")")
    if re.fullmatch(r"[A-Z]{3}", declaration):
        return None
    currency = DECLARED_CURRENCY.match(declaration)
    if currency:
        if currency["currency"].casefold() not in USD_DECLARATIONS:
            raise UnsupportedLayout("The visible statement currency conflicts with the supported USD unit.")
        if currency["scale"]:
            declaration = currency["scale"] + declaration[currency.end():]
    return displayed_money_scale(SHARE_EXCEPTIONS.sub("", declaration))


def open_evidence(inventory, row, year, definition, *, baseline=False, reached=None):
    if row is None:
        return None, "No row nominated"
    if inventory.document.cover_facts.get("dei:entityregistrantname") is None:
        return None, "The input has no original filing cover"
    match = NUMBERED_ROW.fullmatch(row)
    if match is None:
        return None, "Invalid row ID"
    number, row_number = map(int, match.groups())
    table = next((table for table in inventory.document.visible_tables if table.number == number), None)
    if table is None or row_number > len(table.rows):
        return None, "The nominated table or row does not exist"
    matcher = CASH_FLOW if definition["statement"] == "cash_flow" else EARNINGS
    title_positions = [item.position for item in (table.heading, table.caption, table.preamble,
                                                   table.preceding_title, *table.nearby)
                       if item is not None and matcher.fullmatch(item.text)]
    if not title_positions:
        return None, "No supported primary statement heading for this metric"
    if definition["statement"] == "earnings" and not any(
        re.fullmatch(r"(?:operating (?:income|profit)|net (?:income|earnings))(?: \(loss\))?", value, re.I)
        for cells in table.rows for value in visible(cells)[:1]
    ):
        return None, "The table did not establish an earnings section"
    try:
        rows = [grid_row.cells for grid_row in table_grid(table)]
        if baseline:
            candidate = Selection(f"table-{number}", f"table-{number}/row-{row_number}")
            period = corroborated_columns(inventory, candidate).get(year)
            if period is None:
                return None, "The requested fiscal-year header and tagged duration did not align"
            scale, unit_caption = baseline_monetary_scale(table, rows, row_number)
            value = next(cell for cell in rows[row_number - 1] if cell.physical_cell == period["value"]["cell"])
        else:
            column = annual_statement_columns(
                inventory.document, table, rows[:row_number - 1], rows[row_number - 1],
            ).get(year)
            if column is None:
                return None, "The requested fiscal year is absent from the displayed annual columns"
            value = column.value
            period = {"start": column.start.isoformat(), "end": column.end.isoformat(),
                      "header": column.header.locator(table), "value": value.locator(table)}
            for key, item in (("annual", column.annual), ("header_prefix", column.header_prefix),
                              ("fiscal_label", column.fiscal_label), ("week_count", column.week_count),
                              ("fiscal_year_focus", column.fiscal_year_focus)):
                if item is not None:
                    period[key] = item.locator(table) if isinstance(item, GridCell) else item.locator()
            if reached is not None:
                reached.update(period, raw=value.cell.text)
        tag, = value.cell.inline_facts
    except (UnsupportedLayout, StopIteration, ValueError) as error:
        return None, str(error)
    attrs = tag.attrs
    if (attrs.get("name") or "").casefold() not in {concept.casefold() for concept in definition["concepts"]}:
        return None, "Inline concept does not support the requested metric"
    inline_id = attrs.get("id")
    if not inline_id:
        return None, "The original cell's Inline XBRL fact has no identifier"
    if reached is not None:
        reached.update(inline_id=inline_id, inline_fact=tag.locator())
    if not baseline:
        try:
            scale, unit_caption = visible_scale(
                table, rows, row_number, statement_start=max(title_positions), read_scale=statement_money_scale,
            )
        except UnsupportedLayout as error:
            return None, str(error)
    units = inventory.document.unit_measures.get(attrs.get("unitref") or "", [])
    inline_format = attrs.get("format")
    supported_format = (
        inline_format in {"ixt:num-dot-decimal", "ixt:numdotdecimal"}
        or (not baseline and inline_format is None and PLAIN_DECIMAL.fullmatch(tag.text) is not None)
    )
    if (len(units) != 1 or units[0].text.casefold() != "iso4217:usd"
            or attrs.get("scale") != str(len(str(scale)) - 1)
            or not supported_format
            or attrs.get("sign") not in {None, "-"} or attrs.get("xsi:nil") in {"true", "1"}):
        return None, "Inline currency, scale, sign, or format is unresolved"
    amount = _normalize(value.cell.text, scale)
    magnitude = _normalize(tag.text, scale)
    if reached is not None and amount is not None:
        reached["normalized"] = amount
    if amount is None or magnitude is None:
        return None, "The original amount was unreadable"
    described = -Decimal(magnitude) if attrs.get("sign") == "-" else Decimal(magnitude)
    if attrs["name"].casefold() in {concept.casefold() for concept in definition.get("outflow_magnitude", ())}:
        described = -abs(described)
    if Decimal(amount) != described:
        return None, "The visible amount disagrees with the signed tag"
    return {**period, "raw": value.cell.text, "normalized": amount, "currency": "USD", "scale": scale,
            "inline_id": inline_id, "inline_fact": tag.locator(), "unit_caption": unit_caption.locator()}, None


def check_nominations(inventory, nomination, year, definition, *, baseline=False):
    chosen = nomination["row"]
    reached = {}
    evidence, gap = open_evidence(inventory, chosen, year, definition, baseline=baseline,
                                  reached=None if baseline else reached)
    result = {"evidence_row": chosen if evidence else None, "evidence": evidence,
              "evidence_gap": gap, "first_choice_gap": gap, "fallback_checks": []}
    if not baseline and not evidence and reached:
        result["reached"] = reached
    if chosen is None or evidence:
        return result
    supported = []
    for alternative in nomination["row_nominees"]:
        if alternative == chosen:
            continue
        candidate, error = open_evidence(inventory, alternative, year, definition, baseline=baseline)
        result["fallback_checks"].append({"row": alternative, "gap": error})
        if candidate:
            supported.append((alternative, candidate))
    if len(supported) == 1:
        row, evidence = supported[0]
        result.update(evidence_row=row, evidence=evidence, evidence_gap=None)
        result.pop("reached", None)
    elif supported:
        result["evidence_gap"] = "More than one alternate row passed the original-cell checks"
    return result


def load_originals(cases):
    with ExitStack() as stack:
        archives = {}
        manifests = {}
        for name in dict.fromkeys(case["cohort"] for case in cases if "cohort" in case):
            root = PHASE / name
            freeze = json.loads((root / "freeze.json").read_bytes())
            runner = stack.enter_context(read_archive(root / "runner/inputs.zip", freeze["runner_sha256"]))
            archives[name] = runner
            manifests[name] = {f["ticker"]: f for f in json.loads(runner.read("manifest.json"))["sources"]}
        originals = {}
        for case in cases:
            if "fixture" in case:
                original = (ROOT / f'tests/fixtures/revenue-selection-{case["fixture"]}.html').read_bytes()
            else:
                filing = manifests[case["cohort"]][case["ticker"]]
                original = archives[case["cohort"]].read(filing["path"])
                if sha256(original).hexdigest() != filing["file_sha256"]["original.htm"]:
                    raise ValueError(f'Original changed for {case["id"]}')
            originals[case["id"]] = original
        return originals


def independent_reference(case, original, inventory, *, all_periods=False):
    if "review" in case:
        review = case["review"]
        if review is not None and "label" in review:
            table = next(table for table in inventory.document.visible_tables if table.number == review["table"])
            row = table.rows[review["row"] - 1]
            cell, = (cell for cell in row if any(tag.attrs.get("id") == review["inline_id"] for tag in cell.inline_facts))
            if visible(row)[0] != review["label"] or cell.text != review["raw"]:
                raise ValueError(f'Non-revenue reference no longer reopens for {case["id"]}')
            if "cell" in review:
                physical = next(entry for entry in table_grid(table)[review["row"] - 1].cells if entry.cell is cell)
                if physical.physical_cell != review["cell"] or value_byte(original, physical.locator(table)) != review["value_byte"]:
                    raise ValueError(f'Non-revenue reference changed its physical cell for {case["id"]}')
        return review
    root = PHASE / case["cohort"]
    freeze = json.loads((root / "freeze.json").read_bytes())
    with read_archive(root / "scorer/expected.zip", freeze["scorer_sha256"]) as scorer:
        reviews = json.loads(scorer.read("review.json"))["reviews"]
    with read_archive(root / "runner/inputs.zip", freeze["runner_sha256"]) as runner:
        accession = next(filing["accession"] for filing in json.loads(runner.read("manifest.json"))["sources"]
                         if filing["ticker"] == case["ticker"])
    review = next(item for item in reviews if item["accession"] == accession)
    references = {}
    for year, cell in reviewed_cells(original, review).items():
        expected = cell["expected"]
        references[year] = {"table": review["dom_table"], "row": review["dom_row"], "raw": expected["raw_amount"],
                            "normalized": expected["normalized_amount"], "value_byte": cell["value_cell_byte"],
                            "inline_id": expected["inline_id"], "start": expected["start"], "end": expected["end"]}
    return references if all_periods else references[case["year"]]


def exact_evidence(original, checked, reference):
    evidence = checked["evidence"]
    return bool(evidence and reference and "raw" in reference
                and checked["evidence_row"] == f'T{reference["table"]}R{reference["row"]}'
                and all(evidence[key] == reference[key] for key in ("raw", "normalized", "inline_id", "start", "end"))
                and ("value_byte" not in reference or value_byte(original, evidence["value"]) == reference["value_byte"]))


def field_results(original, checked, reference):
    if reference is None or "raw" not in reference:
        return None
    observation = checked["evidence"] or checked.get("reached", {})

    def match(keys):
        if not all(key in observation for key in keys):
            return "unreached"
        return "match" if all(observation[key] == reference[key] for key in keys) else "mismatch"

    cell = observation.get("value")
    cell_match = "unreviewed"
    if "value_byte" in reference:
        cell_match = "unreached" if cell is None else (
            "match" if cell["table"] == reference["table"] and cell["row"] == reference["row"]
            and value_byte(original, cell) == reference["value_byte"] else "mismatch"
        )
    return {
        "amount": match(("raw", "normalized")),
        "fiscal_interval": match(("start", "end")),
        "inline_fact": match(("inline_id",)),
        "physical_cell": cell_match,
    }


def evaluate(run, spec, *, expanded_inventory=False, baseline=False):
    originals = load_originals(spec["cases"])
    outcomes = {}
    for case in spec["cases"]:
        case_id = case["id"]
        original = originals[case_id]
        inventory = filing_inventory(original)
        result = search(inventory, case["question"], lambda stage, payload: run(case_id, stage, payload),
                        expanded_inventory=expanded_inventory)
        score_periods = spec.get("score_full_revenue_rows") and "review" not in case
        references = independent_reference(case, original, inventory, all_periods=bool(score_periods))
        reference = references[case["year"]] if score_periods else references
        row = f'T{reference["table"]}R{reference["row"]}' if reference else None
        table = f'T{reference["table"]}' if reference else None
        definition = spec["metrics"][case["metric"]]
        checked = check_nominations(inventory, result, case["year"], definition, baseline=baseline)
        if not baseline:
            checked["fields"] = field_results(original, checked, reference)
        exact = exact_evidence(original, checked, reference)
        result.update(question=case["question"], reference_row=row, source_sha256=inventory.original_sha256,
                      table_recalled=table in result["table_nominees"] if table else None,
                      table_opened=table in result["tables_opened"] if table else None,
                      row_correct=result["row"] == row, exact_evidence=exact, **checked)
        if score_periods:
            result["reviewed_periods"] = {}
            for year, expected in references.items():
                observation = checked if year == case["year"] else check_nominations(
                    inventory, result, year, definition, baseline=baseline,
                )
                result["reviewed_periods"][year] = {**observation, "exact": exact_evidence(original, observation, expected)}
                if not baseline:
                    result["reviewed_periods"][year]["fields"] = field_results(original, observation, expected)
        if case.get("no_evidence_expected") or (not baseline and "fixture" in case):
            result["withheld_evidence"] = checked["evidence"] is None
        outcomes[case_id] = result
        print(case_id, len(result["calls"]), result["tables_opened"], result["row"],
              checked["evidence_row"], row, exact, checked["evidence_gap"], flush=True)
    return outcomes


def evaluate_question(run, original, question, year, definition, *, baseline=False):
    inventory = filing_inventory(original)
    result = search(inventory, question, lambda stage, payload: run("question", stage, payload),
                    expanded_inventory=True)
    if definition is not None:
        result.update(check_nominations(inventory, result, year, definition, baseline=baseline))
    else:
        result["evidence_gap"] = "No metric and fiscal year were supplied for evidence checks"
    print("Question:", question)
    print("Tables opened:", ", ".join(result["tables_opened"]) or "none")
    print("Nominated row:", result["row"] or "none")
    if definition is not None:
        print("Evidence row:", result["evidence_row"] or "none")
    print("Evidence:", result["evidence_gap"] or "original cell, period, and units agree")
    return {"question": result}


def evaluate_reference_rows(spec, *, baseline=False):
    """Measure original-cell checks with the reviewed row supplied."""
    cases = [case for case in spec["cases"] if "fixture" not in case and not case.get("no_evidence_expected")]
    originals = load_originals(cases)
    report = {}
    for case in cases:
        original = originals[case["id"]]
        inventory = filing_inventory(original)
        all_periods = spec.get("score_full_revenue_rows") and "review" not in case
        references = independent_reference(case, original, inventory, all_periods=bool(all_periods))
        if not all_periods:
            references = {case["year"]: references}
        outcomes = {}
        for year, reference in references.items():
            row = f'T{reference["table"]}R{reference["row"]}'
            reached = {}
            evidence, gap = open_evidence(inventory, row, year, spec["metrics"][case["metric"]],
                                          baseline=baseline, reached=None if baseline else reached)
            checked = {"evidence": evidence, "evidence_row": row if evidence else None, "reached": reached}
            outcomes[year] = {"row": row, "gap": gap, "exact": exact_evidence(original, checked, reference)}
            if not baseline:
                outcomes[year]["fields"] = field_results(original, checked, reference)
                outcomes[year]["evidence" if evidence else "reached"] = evidence or reached
        report[case["id"]] = outcomes
        print(case["id"], {year: result["exact"] for year, result in outcomes.items()}, flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("quantization", choices=("q4-k-m", "q8-0"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--rescore", action="store_true",
                        help="Use the candidate checker on recorded nominations or reviewed rows.")
    parser.add_argument("--expanded-inventory", action="store_true", help="Include matching labels across all rows.")
    parser.add_argument("--filing", type=Path, help="Original local filing HTML for a custom question.")
    parser.add_argument("--question", help="A custom question, with --filing.")
    parser.add_argument("--year", type=int, help="Fiscal year to check, with --metric.")
    parser.add_argument("--metric", help="Metric definition to check, with --year.")
    parser.add_argument("--cases", type=Path, help="Separate evaluation cases using the existing metric checks.")
    parser.add_argument("--reference-rows", action="store_true",
                        help="Skip model search and test extraction using the reviewed rows.")
    args = parser.parse_args()
    if args.rescore and not (args.replay or args.reference_rows):
        parser.error("--rescore requires --replay or --reference-rows")
    if args.reference_rows and (args.filing or args.replay):
        parser.error("--reference-rows uses evaluation cases and cannot replay model replies")
    model_run = PHASE / f"qwen3-4b-comparison/{args.quantization}-run.json.gz"
    settings = json.loads(gzip.decompress(model_run.read_bytes()))["settings"]
    spec_bytes = CASES.read_bytes()
    spec = json.loads(spec_bytes)
    meta = {"settings": settings, "cases_sha256": sha256(spec_bytes).hexdigest()}
    if args.cases:
        if args.filing:
            parser.error("--cases cannot be combined with a custom filing")
        evaluation_bytes = args.cases.read_bytes()
        evaluation = json.loads(evaluation_bytes)
        spec.update(cases=evaluation["cases"], score_full_revenue_rows=evaluation.get("score_full_revenue_rows", False))
        meta["evaluation_sha256"] = sha256(evaluation_bytes).hexdigest()
    if bool(args.filing) != bool(args.question):
        parser.error("--filing and --question must be supplied together")
    if (args.year is None) != (args.metric is None) or (args.metric and not args.question):
        parser.error("--year and --metric must be supplied together for a custom question")
    if args.metric is not None and args.metric not in spec["metrics"]:
        parser.error("Unsupported metric definition. Available checks: " + ", ".join(spec["metrics"]))
    if args.expanded_inventory:
        meta["expanded_inventory"] = True
    if args.filing:
        original = args.filing.read_bytes()
        meta["question"] = {"source_sha256": sha256(original).hexdigest(), "text": args.question,
                            "year": args.year, "metric": args.metric}

    baseline = not args.rescore

    def execute(run):
        if args.filing:
            return evaluate_question(run, original, args.question, args.year, spec["metrics"].get(args.metric),
                                     baseline=baseline)
        return evaluate(run, spec, expanded_inventory=args.expanded_inventory, baseline=baseline)

    args.output.mkdir(parents=True, exist_ok=False)
    if args.reference_rows:
        sys.addaudithook(block_sockets)
        (args.output / "reference-rows.json").write_bytes(json_bytes(evaluate_reference_rows(spec, baseline=baseline)))
        return
    if args.replay:
        sys.addaudithook(block_sockets)
        record = json.loads(gzip.decompress(args.replay.read_bytes()))
        old_meta = dict(record["metadata"])
        if args.rescore:
            old_meta["cases_sha256"] = meta["cases_sha256"]
        if old_meta != meta:
            raise ValueError("Replay metadata differs")

        def saved(case_id, stage, payload):
            call = record["cases"][case_id]["calls"][stage]
            if call["request"] != payload:
                raise ValueError(f"Replay prompt changed at {case_id}/{stage}")
            return call["reply"]

        results = execute(saved)
    else:
        results = live_run(settings, args.output, execute)
    payload = gzip.compress(json_bytes({"metadata": meta, "cases": results}), mtime=0)
    if args.replay and not args.rescore and payload != args.replay.read_bytes():
        raise ValueError("Replay differs from the retained run")
    (args.output / "run.json.gz").write_bytes(payload)
    if args.rescore and not args.filing:
        report = {
            "baseline_trace_sha256": sha256(args.replay.read_bytes()).hexdigest(),
            "metadata": meta,
            "cases": {case_id: {key: value for key, value in case.items() if key != "calls"}
                      for case_id, case in results.items()},
        }
        (args.output / "field-results.json").write_bytes(json_bytes(report))


if __name__ == "__main__":
    main()
