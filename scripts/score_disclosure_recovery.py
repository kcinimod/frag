"""Score reopened group-year evidence independently of disclosure recovery."""

from hashlib import sha256

from trace_applicable_notes import GOVERNING_HEADINGS, TOPICS, reopen_review_span, review_group

from frag.income_html import original_span
from opened_note_applicability import open_passage
from score_fresh_live_lookup import score_case
from score_hershey_notes import GEOGRAPHY_LEAD, GEOGRAPHY_TABLE, SEGMENT_LEAD
from score_hershey_notes import required_groups as hershey_pilot_groups
from score_whole_filing_measurement import covers
from whole_filing_measurement import require


HERSHEY = "0000047111-25-000014"
MATERIAL_ANCHORS = {
    HERSHEY: {
        "net-sales-segments": (SEGMENT_LEAD, (2474904, 2498682), GEOGRAPHY_LEAD, GEOGRAPHY_TABLE),
        "sour-strips": ((1472576, 1472649), (1473454, 1473643)),
    },
    "0000882095-25-000006": {
        # Forecast product-sales designation and reclassification are material.
        # The full review also includes the balance-sheet derivative fair values.
        "product-sales-hedges": ((2041364, 2043493), (2095698, 2107722)),
        # The other acquisition entries and post-close product events are outside this test.
        "cymabay": ((2110106, 2113741),),
    },
    "0000319201-25-000024": {
        "business-combinations": ((1840214, 1842401),),
    },
}


def required_groups(original, reference, accession, year):
    if accession == HERSHEY and year in {2022, 2023}:
        yield from hershey_pilot_groups(original, reference, year)
        return

    for raw in reference["disclosures"]:
        if raw["judgment"] != "required" or year not in raw["years"]:
            continue
        note = review_group(original, raw)
        heading = GOVERNING_HEADINGS.get(accession, {}).get(note["id"])
        if heading:
            note["governing_heading"] = reopen_review_span(original, heading)
        material = MATERIAL_ANCHORS.get(accession, {}).get(raw["id"])
        if material:
            spans = []
            for start, end in material:
                require(any(span["byte_start"] <= start < end <= span["byte_end"] for span in raw["spans"]),
                        "A material scoring anchor falls outside the independent review.")
                spans.append(reopen_review_span(original, {
                    "byte_start": start, "byte_end": end, "sha256": sha256(original[start:end]).hexdigest(),
                }))
            note["spans"] = spans
        yield note


def reopened_disclosures(case, inventory):
    for record in case["discovered"]:
        require(bool(open_passage(inventory, record).text), "A discovered passage did not reopen.")
        for locator in record.get("context", []):
            context = original_span(inventory.lines, locator["start"], locator["end_exclusive"])
            require(bool(context.strip()), "A discovery context locator did not reopen.")
        yield record


def score_group(original, note, fact, opened, decisions, citations):
    topic = TOPICS[note["category"]]
    anchors = [*note["spans"], note["heading_span"]]
    if "governing_heading" in note:
        anchors.append(note["governing_heading"])

    found = [locator for record in opened if record["topic"] == topic
             for locator in [record["locator"], *record.get("context", [])]]
    qualified = [verdict for verdict in decisions if fact and verdict["topic"] == topic
                 and verdict["issuer"] == fact["company"]
                 and verdict["scope"] == fact["scope"] == "consolidated"
                 and verdict["reporting_period"] == fact["reporting_period"]]
    supported = [locator for verdict in qualified if verdict["status"] == "supported"
                 for locator in [verdict["locator"], *verdict["context"]]]
    verified = [entry["locator"] for entry in fact["applicable_notes"]
                if entry["locator"] in supported] if fact and fact["status"] == "verified" else []

    stages = {
        "discovery": covers(original, found, anchors),
        "applicability": covers(original, supported, anchors),
        "verification": covers(original, verified, anchors),
        "citation": covers(original, [loc for loc in citations if loc in verified], anchors),
    }
    return {
        "topic": topic,
        "discovered": stages["discovery"],
        "supported": stages["applicability"],
        "cited": stages["citation"],
        "stages": stages,
        "first_gap": next((name for name, established in stages.items() if not established), None),
        "applicability_verdicts": qualified,
        "reviewed_evidence": anchors,
    }


def score_lookup(original, source_hash, case, question, reference, inventory):
    scored = score_case(original, source_hash, case, question, reference | {"disclosures": []})
    fact = case["lookup"]["fact"]
    citations = [cite["locator"] for key, cite in scored["citations"].items()
                 if isinstance(scored["citation_excerpts"][key], str)]
    opened = list(reopened_disclosures(case, inventory))
    groups = {
        note["id"]: score_group(original, note, fact, opened, case["assessment"]["decisions"], citations)
        for note in required_groups(original, reference, question["accession"], question["fiscal_year"])
    }
    if scored["outcome"] == "supported_answer" and not all(
        group["supported"] and group["cited"] for group in groups.values()
    ):
        scored.update(outcome="unsupported_numeric", first_gap="applicable_disclosure_support_or_citation")
    return scored | {
        "disclosures": groups,
        "fact_status": fact["status"] if fact else None,
        "normalized_amount": fact["normalized_amount"] if fact else None,
    }
