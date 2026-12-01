"""Run or replay a paired, issuer-disjoint retrieval experiment for issue #86."""

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from expanded_extraction_holdout import json_bytes, lookup_plan, score_answer, write_new
from extraction_pilot_model import checkpoint, local_sockets, sha
from fresh_lookup_holdout import first_gap, mapping_checks, reviewed_cells, score_lookup_absence
from revenue_extraction_fresh_replay import block_sockets, hashed_bytes
from reviewed_extraction_pilot import ACCESSION, RETAINED, SCORER, SCORER_SHA, Record, metadata, sources

from frag.citations import citation_text
from frag.extraction_examples import ReviewedExample, load_approved_examples
from frag.filing_repair import EXAMPLE_SYSTEM_PROMPT, run_filing_repair
from frag.lookup import ask_revenue
from frag.store import SourceError
from frag.verification import inspect_revenue

LIBRARY = RETAINED / "library.json"
GRAMMAR = r'''
root ::= "null" | "{" ws "\"table\"" sep n "," ws "\"row\"" sep n "," ws "\"cells\"" sep "[" ws "]" ws "}"
sep ::= ws ":" ws
n ::= [1-9] [0-9]{0,3}
ws ::= [ \n\t]*
'''.strip()


def answers(
    original: bytes, source: Record, repair: Record, questions: list[Record],
) -> Record:
    retry = repair["retry"]
    selection = retry["result"] if retry else repair["baseline"]
    evidence = {"facts": selection["observations"], "diagnostics": selection["diagnostics"]}
    if "statement_periods" in selection:
        evidence["statement_periods"] = selection["statement_periods"]
    outcomes = {}
    for question in questions:
        answer = ask_revenue(source | evidence, question["question"], lookup_plan)
        excerpts = {}
        for citation in answer.get("citations", ()):
            try:
                excerpts[citation["id"]] = {"text": citation_text(original, source["source_hash"], citation)}
            except SourceError as exc:
                excerpts[citation["id"]] = {"error": str(exc)}
        outcomes[question["case_id"]] = {"answer": answer, "excerpts": excerpts}
    return {"selection": selection, "evidence": evidence, "answers": outcomes}


def cohort(approved: tuple[ReviewedExample, ...]) -> list[tuple[Record, bytes, list[Record]]]:
    targets = [item for item in sources() if item[0]["accession"] != ACCESSION]
    for filing, _, _ in targets:
        ciks = {filing["cik"], *filing["family_ciks"]}
        names = set(filing["family_names"])
        if any(example.accession == filing["accession"]
               or example.original_sha256 == filing["file_sha256"]["original.htm"]
               or not (example.family_ciks.isdisjoint(ciks) and example.family_names.isdisjoint(names))
               for example in approved):
            raise ValueError(f"Library and transfer cohort overlap for {filing['accession']}.")
    return targets


def live(output: Path) -> None:
    sys.addaudithook(local_sockets)
    approved = load_approved_examples(LIBRARY)
    targets = cohort(approved)
    results = {}
    with checkpoint("qwen3", output.with_suffix(".log")) as model:
        def propose(evidence: str) -> tuple[str, Record]:
            response = model.generate(EXAMPLE_SYSTEM_PROMPT, evidence, budget=128, grammar=GRAMMAR)
            return response["proposal"], response

        for filing, original, questions in targets:
            source = metadata(filing)
            source |= inspect_revenue(original, source)
            pair = {}
            for arm, examples in (("without_retrieval", ()), ("with_retrieval", approved)):
                repair = run_filing_repair(original, source, model=propose, selection_examples=examples)
                pair[arm] = {"repair": repair, "lookup": answers(original, source, repair, questions)}
            results[filing["accession"]] = pair
            print(filing["ticker"], [(arm, item["repair"]["model_status"]) for arm, item in pair.items()], flush=True)
    record = {"version": 1, "model": model.record, "library_sha256": sha(LIBRARY), "results": results}
    write_new(output, gzip.compress(json_bytes(record), mtime=0))


def replay(run: Record) -> Record:
    from io import BytesIO

    approved = load_approved_examples(LIBRARY)
    if run["library_sha256"] != sha(LIBRARY):
        raise ValueError("The versioned library differs from the recorded input.")
    targets = cohort(approved)
    with ZipFile(BytesIO(hashed_bytes(SCORER, SCORER_SHA))) as archive:
        reference = json.loads(archive.read("review.json"))
    reviews = {item["accession"]: item for item in reference["reviews"]}
    expected = {item["case_id"]: item for item in reference["expected"]}
    if run["results"].keys() != {filing["accession"] for filing, _, _ in targets}:
        raise ValueError("The saved run has different target filings.")
    cases: Record = {}
    totals: dict[str, Counter[str]] = {arm: Counter({
        "filings": 0, "model_requests": 0, "retrieval_coverage": 0, "exact_mappings": 0,
        "verified_facts": 0, "supported_answer": 0, "grounded_abstention": 0,
        "incorrect_numeric": 0, "unsupported_numeric": 0, "evidence_gap": 0, "unsupported_absence": 0,
    }) for arm in ("without_retrieval", "with_retrieval")}
    for filing, original, questions in targets:
        accession = filing["accession"]
        source = metadata(filing)
        source |= inspect_revenue(original, source)
        review = reviews[accession]
        cells = reviewed_cells(original, review)
        cases[accession] = {}
        if run["results"][accession].keys() != totals.keys():
            raise ValueError(f"The saved run has different experiment arms for {accession}.")
        inputs = []
        for arm, counters in totals.items():
            result = run["results"][accession][arm]
            saved = result["repair"]
            examples = approved if arm == "with_retrieval" else ()
            repair = run_filing_repair(original, source, saved=saved, selection_examples=examples)
            lookup = answers(original, source, repair, questions)
            if not repair["matched"] or lookup != result["lookup"]:
                raise ValueError(f"The offline replay differs for {accession} in {arm}.")
            model_input = json.loads(repair["model_input"]) if repair["model_input"] else {}
            retrieved = [example["id"] for example in model_input.pop("reviewed_examples", [])]
            inputs.append(model_input)
            if saved["model"]:
                request = saved["model"]["request"]
                if request["messages"] != [{"role": "system", "content": EXAMPLE_SYSTEM_PROMPT},
                                           {"role": "user", "content": repair["model_input"]}]:
                    raise ValueError("The saved model request differs from the reproduced input.")
            counters["filings"] += 1
            counters["model_requests"] += saved["model_status"] == "proposed"
            counters["retrieval_coverage"] += bool(retrieved)
            evidence = lookup["evidence"]
            checks = mapping_checks(original, review, cells, lookup["selection"], "standalone", evidence)
            counters["exact_mappings"] += sum(obs["exact"] for obs in checks["observations"].values())
            counters["verified_facts"] += checks["verified_annual_facts"]
            outcomes = {}
            for question in questions:
                case = question["case_id"]
                answer = lookup["answers"][case]
                if answer["answer"].get("reason") == "absent":
                    outcome = score_lookup_absence(original, answer, expected[case], evidence, review)
                else:
                    observation = checks["observations"].get(question["fiscal_year"])
                    outcome = score_answer(original, answer, expected[case], observation, evidence, review)
                counters[outcome] += 1
                outcomes[case] = {"outcome": outcome, "first_gap": first_gap(checks, expected[case], outcome, evidence)}
            cases[accession][arm] = {"ticker": filing["ticker"], "retrieved": retrieved, "checks": checks,
                                     "lookups": outcomes}
        if inputs[0] != inputs[1]:
            raise ValueError(f"The experiment arms differ in target evidence for {accession}.")
    return {"totals": totals, "cases": cases}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("live", "replay"))
    parser.add_argument("run", type=Path)
    parser.add_argument("--score", type=Path)
    args = parser.parse_args()
    if args.mode == "live":
        live(args.run)
    elif args.score:
        sys.addaudithook(block_sockets)
        write_new(args.score, json_bytes(replay(json.loads(gzip.decompress(args.run.read_bytes())))))
    else:
        parser.error("replay requires --score")


if __name__ == "__main__":
    main()
