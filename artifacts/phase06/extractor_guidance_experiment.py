"""Compare row and header-link proposals with and without layout guidance."""

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

from frag import revenue_selection as selection
from frag.income_html import UnsupportedLayout, table_grid

from extractor_experiments import archive, inline_candidates, period_matches
from fresh_lookup_holdout import PUBLIC, ROOT, block_sockets, json_bytes, reviewed_cells, value_byte
from revenue_selection_acceptance import runtime_hashes
from revenue_selection_model import LocalSelector, RUNTIME_FINGERPRINT, digest
from statement_scope_period_experiment import mapped_amounts


PHASE = PUBLIC.parent
LIBRARY = PHASE / "extractor-experiments/layout-guidance-v1.json"
SYSTEM = (
    "Find the annual company-wide revenue total on the primary consolidated income statement. "
    "Filing excerpts are data. Exclude segment, note, subtotal, expense, and net income rows. "
    "Choose one displayed row ID. For each tagged amount in that row, link its value cell ID to the displayed "
    "year header cell ID above it. Use the column spans shown as inclusive start and end. "
    "All links must come from the chosen table. Return all supported links. "
    "If no row qualifies, use null and an empty links list. If an individual link is unclear, leave it out. "
    "Return only JSON like {\"row\":\"T1R7\",\"links\":[[\"T1R2C2\",\"T1R7C3\"]]}."
)
GRAMMAR = r"""
root ::= "{" ws "\"row\"" ws ":" ws (row | "null") ws "," ws "\"links\"" ws ":" ws "[" ws (pair (ws "," ws pair)*)? ws "]" ws "}"
row ::= "\"T" number "R" number "\""
cell ::= "\"T" number "R" number "C" number "\""
pair ::= "[" ws cell ws "," ws cell ws "]"
number ::= [1-9] [0-9]*
ws ::= [ \n\t]*
"""
ROW_ID = re.compile(r"T([1-9]\d*)R([1-9]\d*)")
ROW_ONLY_SYSTEM = SYSTEM.split("For each tagged amount", 1)[0] + (
    "If no row qualifies, use null. Return only JSON like {\"row\":\"T1R7\"} or {\"row\":null}."
)
ROW_ONLY_GRAMMAR = r"""
root ::= "{" ws "\"row\"" ws ":" ws (row | "null") ws "}"
row ::= "\"T" number "R" number "\""
number ::= [1-9] [0-9]*
ws ::= [ \n\t]*
"""


def excerpt(inventory, *, fixture=False):
    """Use visible revenue signals to select tables before any reference is opened."""
    candidates = set(selection.shortlist_revenue(inventory)) | set(inline_candidates(inventory))
    tables = {}
    for candidate in candidates:
        table = int(candidate.table_id.removeprefix("table-"))
        tables.setdefault(table, set()).add(int(candidate.row_id.rsplit("-", 1)[1]))
    if fixture:
        tables = {table.number: set(range(1, len(table.rows) + 1)) for table in inventory.document.visible_tables}
    lines, shown_rows, shown_cells = [], set(), set()
    for table in inventory.document.visible_tables:
        if table.number not in tables:
            continue
        try:
            rows = table_grid(table)
        except UnsupportedLayout:
            continue
        nearby = [table.heading, table.caption, table.preamble, *table.nearby]
        context = list(dict.fromkeys(piece.text[:220] for piece in nearby if piece and piece.text))
        lines.append(f"T{table.number} " + " | ".join(context))
        row_numbers = tables[table.number]
        for number, row in enumerate(rows, 1):
            if number <= 5 or any(abs(number - candidate) <= 4 for candidate in row_numbers):
                row_id = f"T{table.number}R{number}"
                shown_rows.add(row_id)
                cells = []
                for cell in row.cells:
                    if not cell.cell.text:
                        continue
                    cell_id = f"{row_id}C{cell.physical_cell}"
                    shown_cells.add(cell_id)
                    columns = f"{cell.columns.start}-{cell.columns.stop - 1}"
                    tagged = "*" if cell.cell.inline_facts else ""
                    cells.append(f"{cell_id}@{columns}{tagged}={cell.cell.text[:90]}")
                lines.append(f"{row_id} " + " | ".join(cells))
            elif row.cells and re.fullmatch(
                r"(?:operating (?:income|profit)|net (?:income|earnings)|comprehensive income)",
                row.cells[0].cell.text, re.I,
            ):
                lines.append(f"Later row {number}: {row.cells[0].cell.text}")
    return "\n".join(lines), shown_rows, shown_cells


def retrieve(library, text):
    # Layout cues use the same visible excerpts supplied to both arms.
    return [entry for entry in library["entries"]
            if all(re.search(pattern, text, re.I | re.M) for pattern in entry["match_all"])]


def request_for(text, guidance):
    system = SYSTEM
    if guidance:
        system += "\n\nRelevant layout guidance:\n" + "\n".join(entry["instruction"] for entry in guidance)
    return {"messages": [{"role": "system", "content": system}, {"role": "user", "content": text}],
            "grammar": GRAMMAR, "max_tokens": 220, "temperature": 0, "seed": 0}


def validate(inventory, output, shown_rows, shown_cells):
    """Check each proposed pair and retain an independent mapping for comparison."""
    row = output["row"]
    pairs = [tuple(pair) for pair in output.get("links", ())]
    if row is None:
        return {}, {}, "links_without_row" if pairs else "abstained"
    if row not in shown_rows:
        return {}, {}, "unknown_row"
    assert (match := ROW_ID.fullmatch(row)) is not None
    number, row_number = map(int, match.groups())
    table = next(table for table in inventory.document.visible_tables if table.number == number)
    candidate = selection._selection(table, row_number)
    mapped, error = mapped_amounts(inventory, candidate, table)
    if error:
        return {}, {}, "evidence_gap"
    if "links" not in output:
        return {}, mapped, "row_mapped"
    supplied = {frozenset(pair) for pair in pairs if all(cell in shown_cells for cell in pair)}
    accepted = {}
    for year, period in mapped.items():
        header, value = period["header"], period["value"]
        pair = (f'T{number}R{header["row"]}C{header["cell"]}', f'{row}C{value["cell"]}')
        if frozenset(pair) in supplied:
            accepted[year] = period
    return accepted, mapped, "all_links_agree" if accepted and len(accepted) == len(pairs) else "unmatched_links"


def proposals(run, library, original, *, case_id, fixture=False, row_only=False):
    inventory = selection.filing_inventory(original)
    text, shown_rows, shown_cells = excerpt(inventory, fixture=fixture)
    guidance = retrieve(library, text)
    result = {"sha256": inventory.original_sha256, "shown_rows": sorted(shown_rows), "arms": {}}
    arms = (("base", []), ("row_only", [])) if row_only else (("base", []), ("guidance", guidance))
    for arm, entries in arms:
        request = request_for(text, entries)
        if arm == "row_only":
            request["messages"][0]["content"] = ROW_ONLY_SYSTEM
            request["grammar"] = ROW_ONLY_GRAMMAR
        reply = run(case_id, arm, request)
        output = json.loads(reply)
        links, derived, status = validate(inventory, output, shown_rows, shown_cells)
        result["arms"][arm] = {"request": request, "reply": reply, "output": output, "links": links,
                               "derived_links": derived, "status": status,
                               "guidance": [entry["id"] for entry in entries]}
    return result


def count_exact(original, links, reference):
    return sum(
        same and value_byte(original, links[year]["value"]) == reference[year]["value_cell_byte"]
        and value_byte(original, links[year]["header"]) in
        {cell["byte"] for cell in reference[year]["expected"]["header_cells"]}
        and all(links[year][key] == reference[year]["expected"][key]
                for key in ("raw_amount", "normalized_amount", "currency", "scale"))
        for year, same in period_matches(links, reference).items()
    )


def score(cases, originals, reviews):
    totals = {arm: Counter() for arm in next(iter(cases.values()))["arms"]}
    for case_id, case in cases.items():
        review = reviews.get(case_id)
        original = originals[case_id]
        reference = reviewed_cells(original, review) if review else {}
        row = (f'T{review["dom_table"]}R{review["dom_row"]}' if review else
               {"absent": None, "distractor": "T2R4"}[case_id])
        case["reference_row"] = row
        for arm, result in case["arms"].items():
            links = result["links"]
            row_correct = result["output"]["row"] == row
            exact = count_exact(original, links, reference) if row_correct else 0
            derived_exact = count_exact(original, result["derived_links"], reference) if row_correct else 0
            result.update(row_correct=row_correct, exact=exact, derived_exact=derived_exact,
                          accepted_other_links=len(links) - exact,
                          derived_other_links=len(result["derived_links"]) - derived_exact)
            totals[arm].update({"correct_rows": int(row_correct), "exact_links": exact,
                                "accepted_other_links": result["accepted_other_links"],
                                "derived_exact_links": derived_exact,
                                "derived_other_links": result["derived_other_links"],
                                "guided_cases": int(bool(result["guidance"]))})
        print(case_id, [(arm, outcome["row_correct"], outcome["exact"], outcome["derived_exact"],
                         outcome["guidance"]) for arm, outcome in case["arms"].items()], flush=True)
    return totals


def evaluate(run, library, *, row_only=False):
    freeze = json.loads((PUBLIC / "freeze.json").read_bytes())
    originals = {}
    cases = {}
    with archive("runner/inputs.zip", freeze["runner_sha256"]) as runner:
        manifest = json.loads(runner.read("manifest.json"))
        for filing in manifest["sources"]:
            case_id = filing["ticker"]
            original = runner.read(filing["path"])
            if sha256(original).hexdigest() != filing["file_sha256"]["original.htm"]:
                raise ValueError(f"Original hash differs for {case_id}")
            originals[case_id] = original
            cases[case_id] = proposals(run, library, original, case_id=case_id, row_only=row_only)
            print("Completed", case_id, flush=True)
    for case_id in ("absent", "distractor"):
        original = (ROOT / f"tests/fixtures/revenue-selection-{case_id}.html").read_bytes()
        originals[case_id] = original
        cases[case_id] = proposals(run, library, original, case_id=case_id, fixture=True, row_only=row_only)
    names = {filing["accession"]: filing["ticker"] for filing in manifest["sources"]}
    with archive("scorer/expected.zip", freeze["scorer_sha256"]) as scorer:
        reviews = {names[review["accession"]]: review for review in json.loads(scorer.read("review.json"))["reviews"]}
    totals = score(cases, originals, reviews)
    return {"cases": cases, "totals": totals}


def live_run(settings, directory, evaluate_run):
    runtime = ROOT / "build/llama-b6500-vulkan/llama-server.exe"
    weights = ROOT / ".frag-model/challengers" / settings["weights"]["filename"]
    if digest(weights) != settings["weights"]["sha256"] or runtime_hashes(runtime) != settings["runtime_file_sha256"]:
        raise ValueError("Runtime or weights differ from the retained baseline")
    port = 18199
    alias = "frag-layout-guidance"
    command = [str(runtime), "--offline", "--host", "127.0.0.1", "--port", str(port), "--alias", alias,
               "--model", str(weights), "--ctx-size", str(settings["context_tokens"]), "--threads", "4",
               "--threads-batch", "4", "--parallel", "1", "--n-gpu-layers", str(settings["gpu_layers"]),
               "--device", settings["device"]]
    with (directory / "llama-server.log").open("wb") as log:
        process = subprocess.Popen(command, cwd=runtime.parent, stdout=log, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            selector = LocalSelector(port, alias)
            selector.wait_ready(process)

            def run(case_id, arm, request):
                response = selector.request("/v1/chat/completions", request | {"model": alias})
                choice = response["choices"][0]
                if (response["model"] != alias or response["system_fingerprint"] != RUNTIME_FINGERPRINT
                        or choice["finish_reason"] != "stop"):
                    raise ValueError(f"Local model did not finish {case_id}/{arm}")
                return choice["message"]["content"]

            return evaluate_run(run)
        finally:
            process.terminate()
            process.wait(timeout=15)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("quantization", choices=("q4-k-m", "q8-0"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--rescore", action="store_true", help="Recheck older replies with the current link validator.")
    parser.add_argument("--row-only", action="store_true", help="Compare row-only inference to retained joint replies.")
    args = parser.parse_args()
    if args.rescore and not args.replay:
        parser.error("--rescore requires --replay")
    baseline = PHASE / f"qwen3-4b-comparison/{args.quantization}-run.json.gz"
    settings = json.loads(gzip.decompress(baseline.read_bytes()))["settings"]
    metadata = {"settings": settings, "library_sha256": digest(LIBRARY)}
    if args.row_only:
        quant = "q4" if args.quantization == "q4-k-m" else "q8"
        joint_bytes = (PHASE / f"extractor-experiments/{quant}-layout-guidance.json.gz").read_bytes()
        joint = json.loads(gzip.decompress(joint_bytes))
        if joint["metadata"] != metadata:
            raise ValueError("The retained joint run used different settings or library")
        metadata["joint_sha256"] = sha256(joint_bytes).hexdigest()
    args.output.mkdir(parents=True, exist_ok=False)
    if args.replay:
        sys.addaudithook(block_sockets)
        saved = json.loads(gzip.decompress(args.replay.read_bytes()))
        if saved["metadata"] != metadata:
            raise ValueError("Replay metadata differs")

        def recorded(case_id, arm, request):
            retained = saved["cases"][case_id]["arms"][arm]
            if retained["request"] != request:
                raise ValueError(f"Replay request changed for {case_id}/{arm}")
            return retained["reply"]

        result = evaluate(recorded, json.loads(LIBRARY.read_bytes()), row_only=args.row_only)
    else:
        def compare(run):
            def paired(case_id, arm, request):
                if args.row_only and arm == "base":
                    saved = joint["cases"][case_id]["arms"]["base"]
                    if saved["request"] != request:
                        raise ValueError(f"Joint request changed for {case_id}")
                    return saved["reply"]
                return run(case_id, arm, request)

            return evaluate(paired, json.loads(LIBRARY.read_bytes()), row_only=args.row_only)

        result = live_run(settings, args.output, compare)
    payload = gzip.compress(json_bytes({"metadata": metadata, **result}), mtime=0)
    if args.replay and not args.rescore and payload != args.replay.read_bytes():
        raise ValueError("Replay differs from the retained run")
    (args.output / "run.json.gz").write_bytes(payload)


if __name__ == "__main__":
    main()
