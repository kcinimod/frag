"""Replay the statement caption gate on fixed nominations with sockets blocked."""

import argparse
from functools import partial
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

import question_driven_search as search


PHASE = search.PHASE
TRANSFER = PHASE / "original-cell-transfer"
TRIAL = PHASE / "qwen-caption-checker/qwen3-4b/run.json.gz"
EXTRACTION = PHASE / "extractor-experiments/question-search-extraction-cases.json"
CONTROLS = {
    "notes-caption": ("BKNG-revenue", "Notes to Consolidated Financial Statements", False, "caption scope"),
    "segment-caption": ("CL-revenue", "Segment Information", False, "caption scope"),
    "shares-only": ("BKNG-revenue", "(Shares in millions, except per share data)", True, "caption scope"),
    "conflicting-scale": ("BKNG-revenue", "(In thousands, except share and per share data)", True,
                          "Inline currency, scale"),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path, expected_hash=None):
    data = path.read_bytes()
    if expected_hash is not None:
        require(sha256(data).hexdigest() == expected_hash, f"Changed frozen input: {path.name}")
    return json.loads(gzip.decompress(data) if path.suffix == ".gz" else data)


def recorded_reply(call, request, key):
    require(call["request"] == request, f"Changed model request: {key}")
    return call["reply"]


def synthetic_original(original, caption, locator, alteration, replace_caption):
    lines = original.decode("utf-8").splitlines(keepends=True)
    index, column = locator["line"] - 1, locator["character"] - 1
    line = lines[index]
    require(line[column:].startswith("<div"), "Expected an original caption div")
    if replace_caption:
        end = line.index("</div>", column)
        offset = line.index(caption, column, end)
        lines[index] = line[:offset] + alteration + line[offset + len(caption):]
    else:
        lines[index] = line[:column] + f"<div>{alteration}</div>" + line[column:]
    return "".join(lines).encode("utf-8")


def proposed_caption(trial_case, inventory, row):
    caption_id, = json.loads(trial_case["reply"])
    prefix = f"{caption_id} ["
    entries = trial_case["request"]["messages"][1]["content"].splitlines()
    entry, = [line for line in entries if line.startswith(prefix)]
    text = entry.split("] ", 1)[1]
    table_number, row_number = map(int, search.NUMBERED_ROW.fullmatch(row).groups())
    table = next(table for table in inventory.document.visible_tables if table.number == table_number)
    # Rebuild the trial's C-number ordering from the original locations.
    blocks = {block.position: block for block in (
        table.heading, table.preceding_title, *table.nearby, table.preamble, table.caption,
    ) if block is not None and block.text}
    for grid_row in search.table_grid(table)[:row_number - 1]:
        cells = [cell.cell for cell in grid_row.cells if cell.cell.text]
        if len(" | ".join(cell.text for cell in cells)) <= 300:
            blocks.update((cell.position, cell) for cell in cells)
    ordered = {f"C{index}": blocks[position] for index, position in enumerate(sorted(blocks), 1)}
    caption = ordered[caption_id]
    require(caption.text == text and caption.locator() == trial_case["locator"],
            f"Caption proposal {caption_id} no longer reopens for {row}")
    return {"id": caption_id, "locator": caption.locator(), "text": caption.text}


def check_trial(trial, cases, original_rows, definition):
    report = {}
    for case in cases:
        identifier = case["id"]
        previous = trial["cases"]["select"][identifier]
        original = original_rows[identifier]
        inventory = search.filing_inventory(original)
        if identifier in trial["nominations"]:
            def reply(stage, request):
                key = f"search/{identifier}/{stage}"
                return recorded_reply(trial["calls"][key], request, key)

            nomination = search.search(inventory, case["question"], reply, expanded_inventory=True)
            require(nomination == trial["nominations"][identifier], f"Changed nominations: {identifier}")
        else:
            nomination = None
        row = nomination["row"] if nomination else previous["search_row"]
        require(row == previous["search_row"] == previous["reviewed_row"], f"Changed row: {identifier}")
        proposal = proposed_caption(previous, inventory, row)
        reference = search.independent_reference(case, original, inventory, all_periods=True)
        require(len(reference) == 3, f"Expected three displayed annual observations: {identifier}")
        locator = proposal["locator"]
        observations = {}
        for year, expected in reference.items():
            historical = previous["observations"][str(year)]["baseline"]
            checker = search.scoped_monetary_caption
            if not historical["exact"]:
                require("monetary scale" in historical["gap"], f"Unexpected #98 gap: {identifier} {year}")
                checker = partial(checker, proposed=locator)
            evidence, gap = search.open_evidence(inventory, row, year, definition, caption_check=checker)
            require(search.exact_evidence(original, {"evidence": evidence, "evidence_row": row}, expected),
                    f"Changed evidence: {identifier} {year}: {gap}")
            require(evidence["unit_caption"] == locator and proposal["text"] == previous["expected_caption"],
                    f"Unexpected governing caption: {identifier} {year}")
            observations[year] = {
                "evidence": evidence, "first_gap": gap, "exact": True,
                "caption_proposal_used": not historical["exact"], "issue98_first_gap": historical["gap"],
            }
        report[identifier] = {
            "row": row, "source_sha256": inventory.original_sha256, "governing_caption": proposal,
            "observations": observations,
        }
    return report


def check_controls(trial, cases, original_rows, definition):
    report = {}
    for identifier, (source, alteration, replace, expected_gap) in CONTROLS.items():
        case = cases[source]
        selection = trial["cases"]["select"]
        original = selection[source]
        synthetic = synthetic_original(
            original_rows[source], original["expected_caption"], original["locator"], alteration, replace,
        )
        inventory = search.filing_inventory(synthetic)
        proposal = proposed_caption(selection[identifier], inventory, original["search_row"])
        proposals = {"model": proposal}
        if identifier == "shares-only":
            proposals["shares_declaration"] = {"locator": original["locator"], "text": alteration}
        checks = {}
        for name, entry in proposals.items():
            reached = {}
            evidence, gap = search.open_evidence(
                inventory, original["search_row"], case["year"], definition, reached=reached,
                caption_check=partial(search.scoped_monetary_caption, proposed=entry["locator"]),
            )
            require(evidence is None and expected_gap in gap, f"Unexpected control outcome: {identifier}: {gap}")
            checks[name] = {"proposal": entry, "evidence": evidence, "first_gap": gap, "reached": reached}
        report[identifier] = {"synthetic": True, "source_sha256": inventory.original_sha256, "checks": checks}
    return report


def without_heading(result):
    return {key: without_heading(value) if isinstance(value, dict) else value
            for key, value in result.items() if key != "statement_heading"}


def check_issue98(spec, output):
    for arm in ("q4", "q8"):
        path = PHASE / f"extractor-experiments/question-extraction-{arm}.json.gz"
        frozen = read(path)
        baseline = read(PHASE / f"monetary-captions/{arm}.json")
        require(sha256(path.read_bytes()).hexdigest() == baseline["baseline_trace_sha256"], f"Changed #95 {arm}")

        def reply(identifier, stage, request):
            return recorded_reply(frozen["cases"][identifier]["calls"][stage], request, f"{identifier}/{stage}")

        original = search.evaluate(reply, spec, expanded_inventory=True, baseline=True)
        require(search.json_bytes(original) == search.json_bytes(frozen["cases"]), f"Changed frozen #95 {arm} replay")
        candidate = search.evaluate(reply, spec, expanded_inventory=True, caption_check=search.scoped_monetary_caption)
        results = {identifier: {key: value for key, value in case.items() if key != "calls"}
                   for identifier, case in candidate.items()}
        require(search.json_bytes(without_heading(results)) == search.json_bytes(baseline["cases"]),
                f"Changed #98 {arm} outcomes")
        (output / f"{arm}.json").write_bytes(search.json_bytes(results))

    candidate = search.evaluate_reference_rows(spec, caption_check=search.scoped_monetary_caption)
    candidate = json.loads(search.json_bytes(candidate))
    require(without_heading(candidate) == read(PHASE / "monetary-captions/reviewed-rows.json"),
            "Changed #98 reviewed-row outcomes")
    (output / "reviewed-rows.json").write_bytes(search.json_bytes(candidate))


def check_transfer(spec, output, baseline):
    candidate = search.evaluate_reference_rows(spec, caption_check=search.scoped_monetary_caption)
    period_gaps = {
        "Additional period labels conflict with the visible annual headers.",
        "The filing does not establish a fiscal year focus for the annual columns.",
    }
    fiscal_stops = {}
    for identifier, periods in candidate.items():
        for year, result in periods.items():
            prior = baseline[identifier][str(year)]
            if prior["exact"]:
                require(without_heading(result) == prior, f"Lost exact transfer result: {identifier} {year}")
            if prior["gap"] in period_gaps:
                require(result["gap"] == prior["gap"], f"Changed fiscal-period gap: {identifier} {year}")
            if result["gap"] in period_gaps:
                fiscal_stops.setdefault(identifier, {})[year] = result["gap"]
            require("evidence" not in result or result["exact"], f"Nonmatching transfer result: {identifier} {year}")
    (output / "transfer.json").write_bytes(search.json_bytes({"cases": candidate, "fiscal_period_stops": fiscal_stops}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sys.addaudithook(search.block_sockets)
    args.output.mkdir(parents=True, exist_ok=False)
    trial = read(TRIAL, "30be0c3adc489f7b22413a9f87c50879b7f2ef9d61f1b5ff6a67fc690018a45d")
    transfer = read(TRANSFER / "cases.json", "c51f9ea506bc96e7bcca220b73bccf84c2838b67109a6ad32dfcebdb14f7b64e")
    baseline = read(TRANSFER / "candidate.json", "cf1e7367eef9426402e30acde60b25af698268b485ddcce2e59a40e326f9b49c")
    metrics = read(search.CASES)["metrics"]
    extraction = read(EXTRACTION)
    cases = {case["id"]: case for case in extraction["cases"] + transfer["cases"]
             if case["id"] in trial["cases"]["select"]}
    require(len(cases) == 7, "Expected the seven original caption-trial filings")
    originals = search.load_originals(cases.values())
    report = check_trial(trial, cases.values(), originals, metrics["revenue"])
    controls = check_controls(trial, cases, originals, metrics["revenue"])
    (args.output / "caption-trial.json").write_bytes(search.json_bytes({"cases": report, "controls": controls}))
    check_issue98(extraction | {"metrics": metrics}, args.output)
    check_transfer(transfer | {"metrics": metrics}, args.output, baseline)


if __name__ == "__main__":
    main()
