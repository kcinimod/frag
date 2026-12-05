"""Replay the #110 question-driven baseline and trace required applicable notes."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile

# Reuse the frozen evaluation tools without changing files checked by #110 preflight.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "artifacts/phase06"))

from whole_filing_measurement import (
    FREEZE, PHASE, PUBLIC, ROOT, RUNNER, SCORER, check_hash, digest, file_inputs, git,
    preflight, read_json, read_record, require, save, worker,
)

MEASUREMENT = PUBLIC / "measurement"
RECEIPT = MEASUREMENT / "replay-receipt.json"
PUBLISHED_REVISION = "011cc4d36969809fb33f9067321e25b4a40bd450"
CUSTODY = PHASE / "whole-filing-cohort/custody/sealed"
TOPICS = {
    "scope": "consolidation",
    "recognition": "recognition",
    "disaggregation": "revenue_breakdown",
    "acquisition": "acquisition",
    "hedging": "hedge",
}
STAGES = ("availability", "discovery", "original_reopening", "applicability", "verification", "citation")
# The sealed KLA review uses table lead-ins as anchors for these groups.
# Reopen their governing note headings on the scoring side as well.
GOVERNING_HEADINGS = {
    "0000319201-25-000024": {
        "revenue-hedges": {"byte_start": 1599016, "byte_end": 1599374,
                           "sha256": "277bddb83cb49b8cf911a9ca9260fc1d33fea5eaf0bcbf9323f88a0541322c4f"},
        "segment-reconciliation": {"byte_start": 2508549, "byte_end": 2508911,
                                   "sha256": "d0b8b46c5b168a306df26266075f112b3c98eb087414af59ae5af612618ac8e2"},
    },
}


def reopen_review_span(original, span):
    from prepare_fresh_live_lookup import visible

    start, end = span["byte_start"], span["byte_end"]
    fragment = original[start:end]
    require(0 <= start < end <= len(original) and sha256(fragment).hexdigest() == span["sha256"],
            f"Independent review span differs from the original at {start}.")
    excerpt = visible(fragment)
    require(bool(excerpt), f"Independent review span has no visible text at {start}.")
    return span | {"excerpt": excerpt}


def review_group(original, note):
    from score_fresh_live_lookup import clean

    heading = reopen_review_span(original, note["heading_span"])
    require(clean(note["heading"]) in clean(heading["excerpt"]), f"Heading differs for {note['id']}.")
    return note | {"heading_span": heading, "spans": [reopen_review_span(original, s) for s in note["spans"]]}


def trace_group(original, note, case, reopened, candidates, citations, excerpts):
    from expanded_extraction_holdout import value_byte
    from score_fresh_live_lookup import covered

    fact = case["lookup"]["fact"]
    topic = TOPICS[note["category"]]
    spans = note["spans"]
    with_heading = [*spans, note["heading_span"]]

    def ranges(locators):
        return [(value_byte(original, loc["start"]), value_byte(original, loc["end_exclusive"]))
                for loc in locators if "end_exclusive" in loc]

    def intersects(locators):
        return any(start < span["byte_end"] and span["byte_start"] < end
                   for start, end in ranges(locators) for span in spans)

    def coverage(locators, required):
        positions = ranges(locators)
        return [index for index, span in enumerate(required) if covered(original, span, positions)]

    def relevant(records):
        return [i for i, r in enumerate(records) if intersects([r["locator"], *r.get("context", [])])]

    discoveries = relevant(case["discovered"])
    same_topic = [i for i in discoveries if case["discovered"][i]["topic"] == topic]
    failed_reopening = [i for i in same_topic if reopened[i]["status"] != "opened"]
    discovered = coverage([case["discovered"][i]["locator"] for i in same_topic], spans)
    opened = coverage([case["discovered"][i]["locator"] for i in same_topic if i not in failed_reopening], spans)
    decisions = case["assessment"]["decisions"]
    related = relevant(decisions)
    wrong_topic_support = [i for i in related if decisions[i]["status"] == "supported"
                           and decisions[i]["topic"] != topic]
    qualified = [i for i in related if decisions[i]["topic"] == topic
                 and decisions[i]["issuer"] == fact["company"]
                 and decisions[i]["reporting_period"] == fact["reporting_period"]
                 and decisions[i]["scope"] == fact["scope"] == "consolidated"]
    # assess() records supported verdicts only after reopening their passages.
    supported_locators = [loc for i in qualified if decisions[i]["status"] == "supported"
                          for loc in [decisions[i]["locator"], *decisions[i]["context"]]]
    supported = len(coverage(supported_locators, with_heading)) == len(with_heading)
    verified_locators = [n["locator"] for n in fact["applicable_notes"]
                         if fact["status"] == "verified" and n["locator"] in supported_locators]
    verified = supported and len(coverage(verified_locators, with_heading)) == len(with_heading)
    citation_ids = [key for key, cite in citations.items() if cite["locator"] in verified_locators
                    and isinstance(excerpts[key], str)]
    cited = verified and len(coverage([citations[key]["locator"] for key in citation_ids],
                                      with_heading)) == len(with_heading)

    wrong_topic = [i for i in discoveries if i not in same_topic]
    if len(discovered) == len(spans):
        discovery_status = "complete"
    elif same_topic:
        discovery_status = "partial_passage"
    elif wrong_topic:
        discovery_status = "wrong_topic_discovery"
    else:
        discovery_status = "missing_passage"
    if supported:
        applicability = "supported"
    elif any(decisions[i]["status"] == "unresolved" for i in qualified):
        applicability = "unresolved_applicability"
    elif wrong_topic_support:
        applicability = "wrong_topic_support"
    elif qualified:
        applicability = "reviewed_evidence_not_supported"
    elif related:
        applicability = "unmatched_applicability"
    else:
        applicability = "unassessed"
    gaps = {}
    if discovery_status != "complete":
        gaps["discovery"] = discovery_status
    if failed_reopening:
        gaps["original_reopening"] = "failed_to_reopen_discovered_passage"
    if applicability not in {"supported", "unassessed"}:
        gaps["applicability"] = applicability
    elif applicability == "unassessed" and not gaps:
        gaps["applicability"] = "unassessed"
    if supported and not verified:
        gaps["verification"] = "supported_evidence_did_not_reach_verified_fact"
    if verified and not cited:
        gaps["citation"] = "verified_evidence_did_not_reach_answer_citation"
    return {
        "topic": topic,
        "availability": "original_review_spans_reopened",
        "discovery": {"status": discovery_status, "ancillary_candidate_indices": relevant(candidates),
                      "discovered_indices": discoveries, "wrong_topic_indices": wrong_topic,
                      "covered_passage_indices": discovered},
        "original_reopening": {"covered_passage_indices": opened,
                               "failed_discovery_indices": failed_reopening},
        "applicability": {"status": applicability, "related_decision_indices": related,
                          "same_topic_and_identity_decision_indices": qualified,
                          "wrong_topic_supported_decision_indices": wrong_topic_support},
        "verification": {"status": "verified" if verified else ("pending_verification" if supported else "blocked"),
                         "note_locators": verified_locators},
        "citation": {"status": "cited" if cited else ("missing_citation" if verified else "blocked"),
                     "citation_ids": citation_ids},
        "first_gap": next(iter(gaps), None),
        "evidenced_gaps": gaps,
    }


def trace(custody, output, receipt):
    from expanded_note_discovery import candidate_sites
    from frag.revenue_selection import filing_inventory
    from opened_note_applicability import open_passage
    from score_fresh_live_lookup import reopen

    freeze = read_json(FREEZE)
    for name in (RUNNER, SCORER):
        check_hash(custody / name, freeze["archives"][name])
    score_path = MEASUREMENT / "score.json.gz"
    check_hash(score_path, receipt["canonical_sha256"]["score.json.gz"])
    historical = read_record(score_path)
    baseline = historical["cases"]["baseline"]
    target = {key for key, row in baseline.items() if row["exact_mapping"] and row["first_gap"] == "applicable_notes"}
    require(len(baseline) == 40 and len(target) == 12, "Unexpected historical baseline case counts.")
    with ZipFile(custody / SCORER) as scorer:
        reviews = {r["accession"]: r for r in json.loads(scorer.read("review.json"))["reviews"]}

    filings, cases, ledgers = {}, {}, {}
    with ZipFile(custody / RUNNER) as runner:
        for source, original, questions in file_inputs(runner):
            accession = source["accession"]
            name = f"baseline/{accession}.json.gz"
            expected_hash = receipt["canonical_sha256"][name]
            check_hash(output / name, expected_hash)
            ledgers[name] = expected_hash
            questions = [q for q in questions if q["case_id"] in target]
            if not questions:
                continue
            record = read_record(output / name)
            inventory = filing_inventory(original)
            source_hash = inventory.original_sha256
            review = reviews[accession]
            notes = {n["id"]: review_group(original, n) for n in review["disclosures"]
                     if n["judgment"] == "required"}
            for note_id, span in GOVERNING_HEADINGS.get(accession, {}).items():
                notes[note_id]["governing_heading"] = reopen_review_span(original, span)
            candidates = list(candidate_sites(inventory))
            filings[accession] = {
                "ticker": source["ticker"], "registrant": review["registrant"], "source_url": source["source_url"],
                "original_sha256": source_hash, "reviewed_groups": notes, "ancillary_candidates": candidates,
            }
            for question in questions:
                key, year = question["case_id"], question["fiscal_year"]
                case = record["cases"][key]
                fact, answer = (case["lookup"][field] for field in ("fact", "answer"))
                observation, = (o for o in review["observations"] if o["fiscal_year"] == year)
                period = fact["reporting_period"]
                require((period["start"], period["end"], fact["scope"]) ==
                        (observation["start"], observation["end"], observation["scope"]), key)
                reopened = []
                for discovery in case["discovered"]:
                    try:
                        passage = open_passage(inventory, discovery)
                        reopened.append({"status": "opened" if passage.text else "empty",
                                         "excerpt": passage.text})
                    except ValueError as error:
                        reopened.append({"status": "error", "error": str(error)})
                citations, excerpts = reopen(original, source_hash, case, fact)
                groups = {note_id: trace_group(original, note, case, reopened, candidates, citations, excerpts)
                          for note_id, note in notes.items() if year in note["years"]}
                require(groups.keys() == baseline[key]["disclosures"].keys(), f"Incomplete review for {key}.")
                gaps = {group["first_gap"] for group in groups.values()}
                cases[key] = {
                    "accession": accession, "reporting_period": period, "scope": fact["scope"],
                    "question": question["question"], "statement_selection": case["selection"],
                    "original_cell": case["lookup"]["original_cell"], "fact_status": fact["status"],
                    "unresolved_requirements": fact["unresolved_requirements"],
                    "answer_status": answer["status"], "citations": citations, "citation_excerpts": excerpts,
                    "first_gap": next(stage for stage in STAGES if stage in gaps),
                    "discovered": [{k: d[k] for k in ("topic", "locator")} | {"reopening": opened}
                                   for d, opened in zip(case["discovered"], reopened, strict=True)],
                    "assessment": case["assessment"], "groups": groups,
                }
    require(cases.keys() == target and len(ledgers) == 12, "The replay trace is incomplete.")
    counts = Counter(group["first_gap"] for case in cases.values() for group in case["groups"].values()
                     if group["first_gap"] is not None)
    return {
        "inputs": {"archives": freeze["archives"], "freeze_sha256": digest(FREEZE),
                   "historical_score_sha256": digest(score_path), "baseline_ledgers": ledgers},
        "baseline": {"byte_identical_ledgers": len(ledgers), "sockets_blocked": True, "totals": historical["totals"]["baseline"]},
        "first_gap_counts": dict(counts), "filings": filings, "cases": cases,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for replayed ledgers and trace.json.gz.")
    parser.add_argument("--custody", type=Path, default=CUSTODY)
    parser.add_argument("--compare", type=Path, help="Check the trace against a published canonical gzip file.")
    parser.add_argument("--score-worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    output, custody = args.output.resolve(), args.custody.resolve()
    receipt = read_json(RECEIPT)
    report = output / "trace.json.gz"
    if args.score_worker:
        from revenue_extraction_fresh_replay import block_sockets

        sys.addaudithook(block_sockets)
        save(report, trace(custody, output, receipt))
        return
    require(RECEIPT.read_bytes() == git("show", f"{PUBLISHED_REVISION}:{RECEIPT.relative_to(ROOT).as_posix()}"),
            "The replay receipt differs from the #110 publication.")
    env = preflight(custody, output, receipt["freeze_revision"], replay=True)
    worker([str(PHASE / "whole_filing_measurement.py"), str(custody / RUNNER), str(output / "baseline"),
            "--worker", "baseline", "--replay", str(MEASUREMENT / "baseline")], env)
    worker([__file__, str(output), "--custody", str(custody), "--score-worker"], env)
    if args.compare:
        check_hash(report, digest(args.compare))
    print(f"Trace SHA-256 {digest(report)}")


if __name__ == "__main__":
    main()
