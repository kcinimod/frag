"""Score #114 with the independent review kept outside the lookup worker."""

from hashlib import sha256
import json
from zipfile import ZipFile

from expanded_extraction_holdout import value_byte
from frag.income_html import original_span
from frag.revenue_selection import filing_inventory
from opened_note_applicability import open_passage
from score_fresh_live_lookup import score_case, summarize
from score_whole_filing_measurement import covers, decision, measured_case
from trace_applicable_notes import MEASUREMENT, RECEIPT, TOPICS, reopen_review_span, review_group
from whole_filing_measurement import (
    FREEZE, RUNNER, SCORER, check_hash, digest, file_inputs, read_json, read_record, require,
)

# The sealed segment review includes all three annual tables and surrounding
# expense and asset disclosures. The lookup needs the requested annual table,
# the geographic net-sales table, and their original textual lead-ins.
SEGMENT_TABLES = {2022: (2522543, 2546336), 2023: (2498722, 2522503)}
SEGMENT_LEAD = (2474806, 2474857)
GEOGRAPHY_LEAD = (2575546, 2575666)
GEOGRAPHY_TABLE = (2575726, 2594803)


def required_groups(original, reference, year):
    for note in reference["disclosures"]:
        if note["judgment"] != "required" or year not in note["years"]:
            continue
        note = review_group(original, note)
        if note["id"] == "net-sales-segments":
            spans = []
            for start, end in (SEGMENT_LEAD, SEGMENT_TABLES[year], GEOGRAPHY_LEAD, GEOGRAPHY_TABLE):
                require(any(s["byte_start"] <= start < end <= s["byte_end"] for s in note["spans"]),
                        "A period-specific scoring anchor falls outside the independent review.")
                spans.append(reopen_review_span(original, {
                    "byte_start": start, "byte_end": end, "sha256": sha256(original[start:end]).hexdigest(),
                }))
            note = note | {"spans": spans}
        yield note


def score_lookup(original, source_hash, case, question, reference, inventory):
    scored = score_case(original, source_hash, case, question, reference | {"disclosures": []})
    fact = case["lookup"]["fact"]
    decisions = case["assessment"]["decisions"]
    for record in case["discovered"]:
        require(bool(open_passage(inventory, record).text), "Discovered evidence cannot be reopened.")
        for loc in record.get("context", []):
            require(bool(original_span(inventory.lines, loc["start"], loc["end_exclusive"])),
                    "The original contextual passage cannot be reopened.")
    cited = [cite["locator"] for key, cite in scored["citations"].items()
             if isinstance(scored["citation_excerpts"][key], str)]
    verified = [note["locator"] for note in fact["applicable_notes"]] if scored["verified_fact"] else []
    disclosures = {}
    for note in required_groups(original, reference, case["fiscal_year"]):
        topic = TOPICS[note["category"]]
        found = [loc for record in case["discovered"] if record["topic"] == topic
                 for loc in [record["locator"], *record.get("context", [])]]
        verdicts = [verdict for verdict in decisions if verdict["status"] == "supported"
                    and verdict["topic"] == topic and fact
                    and verdict["issuer"] == fact["company"]
                    and verdict["scope"] == fact["scope"] == "consolidated"
                    and verdict["reporting_period"] == fact["reporting_period"]]
        supported = [loc for verdict in verdicts for loc in [verdict["locator"], *verdict["context"]]]
        context = [*note["spans"], note["heading_span"]]
        disclosures[note["id"]] = {
            "discovered": covers(original, found, note["spans"]),
            "supported": covers(original, supported, context),
            "cited": covers(original, [loc for loc in supported if loc in verified and loc in cited], context),
            "applicability_verdicts": verdicts,
            "reviewed_evidence": context,
        }
    scored["disclosures"] = disclosures
    scored["normalized_amount"] = fact["normalized_amount"] if fact else None
    if scored["outcome"] == "supported_answer" and not all(
        note["supported"] and note["cited"] for note in disclosures.values()
    ):
        scored.update(outcome="unsupported_numeric", first_gap="applicable_disclosure_support_or_citation")
    return scored


def score(custody, output, discovery_only):
    freeze = read_json(FREEZE)
    for member in (RUNNER, SCORER):
        check_hash(custody / member, freeze["archives"][member])
    historical_path = MEASUREMENT / "score.json.gz"
    historical_hash = read_json(RECEIPT)["canonical_sha256"]["score.json.gz"]
    check_hash(historical_path, historical_hash)
    historical = read_record(historical_path)["cases"]["baseline"]
    arms = ("discovery",) if discovery_only else ("discovery", "applicability")
    retained = {arm: read_record(output / f"{arm}.json.gz")["cases"] for arm in arms}
    cases = {arm: {} for arm in ("baseline", *arms)}
    baselines = {}
    controls = {}
    with ZipFile(custody / SCORER) as scorer, ZipFile(custody / RUNNER) as runner:
        references = json.loads(scorer.read("review.json"))
        reviews = {record["accession"]: record for record in references["reviews"]}
        expected = {record["case_id"]: record for record in references["expected"]}
        for source, original, questions in file_inputs(runner):
            accession = source["accession"]
            source_hash = source["file_sha256"]["original.htm"]
            reference = reviews[accession]
            path = output / "baseline" / f"{accession}.json.gz"
            baselines[accession] = digest(path)
            baseline = read_record(path)["cases"]
            inventory = filing_inventory(original) if source["ticker"] == "HSY" else None
            if inventory and not discovery_only:
                from hershey_note_controls import score_controls

                acquisition, = (note for note in reference["disclosures"]
                                if note["category"] == "acquisition" and note["judgment"] == "required")
                controls = score_controls(original, read_record(output / "controls.json.gz"), acquisition)
            for question in questions:
                key = question["case_id"]
                changed = key in retained["discovery"]
                if changed:
                    cases["baseline"][key] = score_lookup(
                        original, source_hash, baseline[key], expected[key], reference, inventory,
                    )
                else:
                    cases["baseline"][key] = measured_case(
                        original, source_hash, baseline[key], expected[key], reference, None, None,
                    )
                    require(cases["baseline"][key] == historical[key], f"The #110 score changed for {key}.")
                for arm in arms:
                    cases[arm][key] = score_lookup(
                        original, source_hash, retained[arm][key], expected[key], reference, inventory,
                    ) if changed else cases["baseline"][key]
    require(all(group.keys() == expected.keys() for group in cases.values()), "Incomplete paired score.")
    comparisons = {arm: decision(cases["baseline"], cases[arm], True) for arm in arms}
    totals = {arm: summarize(group) for arm, group in cases.items()}
    for total in totals.values():
        del total["passed"]
    return {"cases": cases, "totals": totals, "paired": comparisons, "controls": controls,
            "inputs": {"archives": freeze["archives"], "freeze_sha256": digest(FREEZE),
                       "baseline_ledgers": baselines, "historical_score_sha256": historical_hash}}
