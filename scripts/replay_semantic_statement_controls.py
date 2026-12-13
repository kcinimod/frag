"""Reopen the nine retained #182 statement controls through annual lookup."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from lookup_model_periods import run

from expanded_extraction_holdout import value_byte
from prepare_fresh_live_lookup import OriginalEvidence, marker
from revenue_extraction_fresh_replay import block_sockets
from whole_filing_measurement import read_record

from frag.local_model import ModelUnavailable


RUNNER_SHA256 = "d571a6ad67652f8e503231514614b02f0dd71908e86dab07647f1185bf6d7ab4"
FIXTURES_SHA256 = "7e6ceb5fe75049a4ff3b8bc123a5746928cbb1f366d2c2528a1cb2204bc4c18f"
REVIEWS_SHA256 = "24a0026331f8512e5ca3e1f699cda47b00510064f25c05289839939a1a6da0b8"


def checked_bytes(path, expected):
    contents = path.read_bytes()
    if sha256(contents).hexdigest() != expected:
        raise ValueError(f"Retained input differs from its pinned hash at {path}.")
    return contents


def reopen(evidence, locator, expected=None, before=None):
    span, _ = evidence.element(value_byte(evidence.payload, locator))
    if before is not None and span["byte_start"] < before < span["byte_end"]:
        # Some filings place the title and table in the same wrapper block.
        span = marker(evidence.payload, span["byte_start"], before)
    actual = evidence.text_at(span)
    if expected is not None and actual.casefold() != expected.casefold():
        raise ValueError(f"Original citation mismatch. Expected {expected!r}, found {actual!r}.")
    return {"locator": locator, "span": span, "text": actual}


def control(fixture, review, runner, manifest, capture):
    case_id, number = fixture["case_id"], fixture["table"]
    table_id = f"table-{number}"
    if review["case"] != f"{case_id}/{table_id}":
        raise ValueError("Mismatch between control and review reply.")
    question, = (question for question in manifest["questions"] if question["case_id"] == case_id)
    source, = (source for source in manifest["sources"] if source["accession"] == question["accession"])
    original = runner.read(source["path"])
    archive = BytesIO()
    with ZipFile(archive, "w") as single:
        single.writestr("manifest.json", json.dumps({"sources": [source], "questions": [question]}))
        single.writestr(source["path"], original)
    calls = read_record(capture / f"{case_id}.json.gz")["calls"]
    excerpt = json.loads(fixture["request"]["messages"][-1]["content"])
    unavailable = []

    def ask(_, stage, request):
        if stage == f"statement-review-{number}":
            return adapt_review(request, table_id, excerpt, review["claims"])
        if stage.startswith("statement-") and stage != f"statement-{number}":
            # Each control isolates one independently reviewed table in its complete filing.
            return '{"claims":[]}'
        for saved in calls:
            if saved["stage"] == stage and request | {"model": saved["request"]["model"]} == saved["request"]:
                if saved["reply"].get("finish_reason") == "stop":
                    return saved["reply"]["content"]
        unavailable.append(stage)
        raise ModelUnavailable(f"No identical completed retained request at {case_id}/{stage}.")

    case = run(
        archive.getvalue(), ask, model_statements=True, model_money=True, model_notes=True,
        include_selection_evidence=True, interval_header_chains=True, recover_fiscal_year_names=True,
        match_fiscal_calendar_evidence=True, ground_period_absence=True, scoped_interval_headers=True,
        match_tagged_fiscal_year_names=True, infer_fiscal_year_names=True, allow_rounded_breakdown=True,
        bounded_disclosure_review=True,
    )[case_id]
    search = case["search"]
    selected = search.get("selected")
    if bool(selected) != bool(fixture["expected"]):
        raise ValueError(f"{review['case']} selected {case['selection']} with {search.get('rejected_nominations')}.")
    checked = None
    if selected:
        expected, = fixture["expected"]
        evidence = OriginalEvidence(original)
        earnings = selected["earnings"]
        checked = {
            "heading": reopen(evidence, selected["title"], excerpt["context"][expected["heading_id"]],
                              before=value_byte(original, selected["table"])),
            "revenue": reopen(evidence, selected["label"], excerpt["proposed_label"]),
            "earnings": reopen(evidence, earnings["label"], excerpt["rows"][expected["earnings_row_id"]][0]),
            "revenue_amounts": [reopen(evidence, locator) for locator in selected["value_cells"]],
            "earnings_amounts": [reopen(evidence, locator) for locator in earnings["value_cells"]],
        }
    answer = case["lookup"]["answer"]
    if answer["status"] != "evidence_unavailable":
        raise ValueError(f"Unexpected release in the focused control {review['case']}.")
    review_call = search["calls"][f"statement-review-{number}"]
    historical_citations = [{
        "heading": (excerpt["context"] if claim["heading_id"].startswith("h") else excerpt["rows"])[claim["heading_id"]],
        "revenue": excerpt["rows"][f'r{excerpt["proposed_row"]}'],
        "earnings": excerpt["rows"][claim["earnings_row_id"]],
    } for claim in review["claims"]]
    return {
        "case": review["case"], "original_sha256": case["original_sha256"], "original_path": source["path"],
        "historical_review_claims": review["claims"], "claims": json.loads(review_call["reply"])["claims"],
        "historical_citations": historical_citations,
        "statement_validated": bool(selected), "reopened_original": checked,
        "first_stop": case["selection_stop"], "unavailable_retained_replies": unavailable,
        "reason": search.get("rejected_nominations", {}).get(table_id, answer["message"]),
        "lookup_status": answer["status"],
    }


def adapt_review(request, table_id, excerpt, claims):
    prompt = json.loads(request["messages"][-1]["content"])
    mapped = []
    for claim in claims:
        heading = claim["heading_id"]
        heading_id = f"{table_id}/row-{heading[1:]}"
        if heading.startswith("h"):
            heading_id, = (key for key, text in prompt["headings"].items() if text == excerpt["context"][heading])
        mapped.append({
            "heading_id": heading_id, "revenue_row_id": prompt["proposed_row"],
            "earnings_row_id": f"{table_id}/row-{claim['earnings_row_id'][1:]}",
        })
    return json.dumps({"claims": mapped})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runner", type=Path)
    parser.add_argument("capture", type=Path, help="Retained no-deadline correctness capture.")
    parser.add_argument("review", type=Path, help="Retained nine-case statement review diagnostic.")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    runner_bytes = checked_bytes(args.runner, RUNNER_SHA256)
    fixtures = json.loads(checked_bytes(args.review / "fixtures.json", FIXTURES_SHA256))
    reviews = [json.loads(line) for line in checked_bytes(args.review / "results.jsonl", REVIEWS_SHA256).splitlines()]
    with ZipFile(BytesIO(runner_bytes)) as runner:
        manifest = json.loads(runner.read("manifest.json"))
        results = [control(fixture, review, runner, manifest, args.capture)
                   for fixture, review in zip(fixtures, reviews, strict=True)]
    args.output.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
