"""Compare visible policy discovery on the pinned four-issuer baseline offline."""

import argparse
from bisect import bisect_right
from dataclasses import dataclass
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch
from zipfile import ZipFile

from autodesk_notes_replay import HISTORICAL_PLANNER_ALIAS, standalone_lookups
from expanded_extraction_holdout import json_bytes, write_new
from revenue_extraction_fresh_replay import block_sockets, hashed_bytes, locator_byte
from reviewed_extraction_pilot import PHASE, RUNNER_SHA, Record, metadata, sources

from frag import dated_revenue, revenue_notes
from frag.citations import citation_text
from frag.growth import disclosure_citations
from frag.income_html import StatementHTML, TextBlock, original_span
from frag.revenue_selection import FilingInventory, filing_inventory, run_rules
from frag.store import SourceError

BASELINE = {
    "autodesk-notes-trace.json.gz": "878afb6b136eb30388235b3bde44bec628d5e85beba64c41ad4b931a74870b7d",
    "cross-issuer-notes-trace.json.gz": "e8b23a526f457ad6bd567e76596ba9e29654a6280978d02d48dddd8a35410a55",
}
CONTROLS_SHA = "a9ed6adf11e220ee71d501cd063f23f17794d9248c45205479c7e6c27b248b57"
ALPHABET_ARCHIVE_SHA = "eada9740a22deb342a619d070d3942a357198a44b29e0c5e472d77f3836f3a84"
ALPHABET_ORIGINAL_SHA = "787dd59d770312b204d144b4c78b8de23db1e1d53aae4bf37a52d6d874e903b2"
NOTE_TITLE = re.compile(r"^(?:note\s+)?(\d+)\s*[.\-\u2013\u2014:]\s*\w", re.I)
POLICY_TITLE = re.compile(r"\b(?:basis of presentation|accounting policies)\b", re.I)
SCOPE_HEADING = re.compile(r"(?:principles|basis) of consolidation|basis of presentation", re.I)
RECOGNITION_HEADING = re.compile(r"revenue recognition", re.I)
INLINE_SEPARATOR = re.compile(r"\s+[\-\u2013\u2014:]\s*|:\s*")
SCOPE_END = re.compile(r"use of (?:accounting )?estimates", re.I)

# Frozen reviews from #88 and #89 plus the documented post-freeze Terran Orbital
# correction. These targets feed the scorer only.
CORE_ANCHORS: dict[str, dict[str, tuple[str, ...]]] = {
    "ADSK": {"consolidation": ("f-419",), "recognition": ("f-495",)},
    "HLT": {"consolidation": ("f-530",), "recognition": ("f-532", "f-529-3", "f-529-4")},
    "LMT": {"consolidation": ("f-348",), "recognition": ("f-355", "f-355-2")},
    "RSG": {"consolidation": ("f-433-1",), "recognition": ("f-505",)},
}
OTHER_GROUPS = {
    "ADSK": ("disaggregation", "acquisitions", "hedges", "transaction_model"),
    "HLT": ("honors", "segment_reconciliation", "revenue_hedges"),
    "LMT": ("booking_rate_adjustments", "disaggregation", "ces_divestiture"),
    "RSG": ("disaggregation", "acquisitions_and_divestitures"),
}
PERIOD_SPECIFIC_GROUPS = {("HLT", 2024): ("acquisitions",), ("LMT", 2024): ("terran_orbital",)}


@dataclass
class Passage:
    topic: str
    blocks: list[TextBlock]
    policy_tail: list[TextBlock]

    def reopen(self, lines: list[str]) -> Record:
        first, last = self.blocks[0], self.blocks[-1]
        if last.end is None:
            raise ValueError("The candidate passage has no original end locator.")
        locator = {"start": first.locator(),
                   "end_exclusive": {"line": last.end[0], "character": last.end[1] + 1}}
        return {"topic": self.topic, "locator": locator,
                "excerpt": original_span(lines, locator["start"], locator["end_exclusive"]),
                "text": [block.text for block in self.blocks]}


def heading_matches(text: str, heading: re.Pattern[str]) -> bool:
    match = heading.match(text)
    return match is not None and (match.end() == len(text) or INLINE_SEPARATOR.match(text, match.end()) is not None)


def discover_policies(blocks: list[TextBlock]) -> tuple[int | None, list[Passage]]:
    """Shortlist scope and recognition in bounded policy sections after the visible notes title."""
    boundaries = [index for index, block in enumerate(blocks) if block.text.casefold() == revenue_notes.NOTES_HEADING]
    if len(boundaries) != 1:
        return None, []
    sections = [(index, int(match[1])) for index in range(boundaries[0] + 1, len(blocks))
                if (match := NOTE_TITLE.match(blocks[index].text))]
    if not sections or sections[0][1] != 1:
        return None, []
    policy_start = None
    passages = []
    for (start, number), (end, next_number) in zip(sections, sections[1:]):
        if number > 2 or next_number != number + 1:
            break
        title = blocks[start]
        if not POLICY_TITLE.search(title.text):
            continue
        section = blocks[start + 1:end]
        if policy_start is None:
            policy_start = start + 1
        scope_headings = [i for i, block in enumerate(section) if heading_matches(block.text, SCOPE_HEADING)]
        # Prefer the explicit consolidation heading over a broader basis heading.
        specific = [i for i in scope_headings if heading_matches(section[i].text, revenue_notes.CONSOLIDATION)]
        scope_headings = specific or scope_headings
        if not scope_headings and re.search(r"basis of presentation$", title.text, re.I):
            basis = [title, *section]
            passages.append(Passage("consolidation", basis, basis))
        for index in scope_headings:
            if SCOPE_HEADING.fullmatch(section[index].text):
                limit = min(index + 6, len(section))
                limit = next((i for i in range(index + 1, limit)
                              if heading_matches(section[i].text, SCOPE_END)), limit)
            else:
                limit = index + 1
            passages.append(Passage("consolidation", section[index:limit], section[index:]))
        for index, block in enumerate(section):
            if heading_matches(block.text, RECOGNITION_HEADING):
                passages.append(Passage("recognition", section[index:index + 32], section[index:]))
    return policy_start, passages


def locate_anchor(inventory_blocks: list[TextBlock], lines: list[str], anchor: str) -> TextBlock:
    # SEC fragment targets are usually separate empty elements just before the visible block.
    pattern = re.compile(rf'\bid="{re.escape(anchor)}"')
    (position,) = [(line, match.start()) for line, text in enumerate(lines, 1) for match in pattern.finditer(text)]
    return inventory_blocks[bisect_right([block.position for block in inventory_blocks], position)]


def candidate_lookup(
    inventory: FilingInventory, original: bytes, source: Record, questions: list[Record],
) -> tuple[Record, list[Passage], Record]:
    passages: list[Passage] = []
    check: Record = {"invoked": False}

    def discover(
        document: StatementHTML, lines: list[str], *, after: tuple[int, int], includes_fees: bool,
    ) -> list[Record]:
        blocks = [block for block in document.blocks if block.position > after]
        policy_start, candidates = discover_policies(blocks)
        passages.extend(candidates)
        scope = [passage for passage in candidates if passage.topic == "consolidation"]
        revenue = [passage for passage in candidates if passage.topic == "recognition"]
        check.update(invoked=True, scope_candidates=len(scope), recognition_candidates=len(revenue))
        if policy_start is None or len(scope) != 1 or len(revenue) != 1:
            check["outcome"] = "missing_or_ambiguous_policy"
            return []
        basis_gaps = revenue_notes._revenue_basis_gaps(blocks[policy_start:])
        if basis_gaps is None or basis_gaps:
            check.update(outcome="basis_gap", qualified_years=None if basis_gaps is None else sorted(basis_gaps))
            return []
        notes = revenue_notes._accounting_policy_evidence(
            lines, scope[0].policy_tail, revenue[0].policy_tail, includes_fees=includes_fees,
        )
        check["outcome"] = "policy_checks_passed" if notes else "policy_checks_unresolved"
        return notes

    with patch.object(dated_revenue, "accounting_policy_notes", discover):
        selection = run_rules(inventory, source, include_statement_periods=True)
    lookups = standalone_lookups(original, source, selection, questions, planner_alias=HISTORICAL_PLANNER_ALIAS)
    return lookups, passages, check


def ordinary_lookup(inventory: FilingInventory, original: bytes, source: Record, questions: list[Record]) -> Record:
    selection = run_rules(inventory, source, include_statement_periods=True)
    return standalone_lookups(original, source, selection, questions, planner_alias=HISTORICAL_PLANNER_ALIAS)


def span_contains(span: Record, point: dict[str, int]) -> bool:
    start, end = span["start"], span["end_exclusive"]
    return bool((start["line"], start["character"]) <= (point["line"], point["character"])
                < (end["line"], end["character"]))


def score_lookup(
    lookup: Record, expected: Record, covered: list[str], reviewed: dict[str, list[dict[str, int]]],
    original: bytes, source_hash: str,
) -> Record:
    fact, answer = lookup["fact"], lookup["answer"]
    correct_cell = lookup["original_cell"] == expected["original_cell"]
    correct_fields = all(fact[field] == expected["fact"][field] for field in (
        "raw_amount", "normalized_amount", "scale", "currency", "scope", "reporting_period",
    ))
    verified = fact["status"] == "verified"
    supported = sorted(group for group, suffix in (("consolidation", "-consolidation"), ("recognition", "-revenue"))
                       if group in covered and all(
                           any(note["id"].endswith(suffix) and span_contains(note["locator"], point)
                               for note in fact["applicable_notes"])
                           for point in reviewed[group]
                       ))
    numeric = answer["status"] == "answered"
    supported_answer = False
    if numeric and correct_cell and correct_fields and verified and answer.get("fact") == fact:
        citations = answer.get("citations", [])
        value_citations = [cite for cite in citations if cite.get("id") == "revenue"]
        required_notes = disclosure_citations([fact], {})
        expected_value = expected["original_cell"]["citation"]["locator"]
        expected_trace = [{"operation": "lookup", "fact_id": fact["fact_id"],
                           "normalized_amount": expected["fact"]["normalized_amount"],
                           "currency": expected["fact"]["currency"]}]
        if (len(value_citations) == 1 and value_citations[0].get("locator") == expected_value
                and answer.get("trace") == expected_trace
                and all(note in citations for note in required_notes.values())):
            try:
                supported_answer = all(citation_text(original, source_hash, cite) for cite in citations)
            except (KeyError, SourceError, ValueError):
                pass
    return {"covered_groups": covered, "supported_groups": supported, "verified_fact": verified,
            "exact_observation": correct_cell and correct_fields, "numeric_answer": numeric,
            "incorrect_or_unsupported_numeric": numeric and not supported_answer, "lookup": lookup}


def load_baseline() -> Record:
    autodesk, cross_issuer = [json.loads(gzip.decompress(hashed_bytes(PHASE / path, digest)))
                             for path, digest in BASELINE.items()]
    return {"ADSK": autodesk, **cross_issuer["filings"]}


def compare_opened_cases() -> tuple[Record, Record]:
    baseline = load_baseline()
    cases = {}
    filings = {}
    for filing, original, questions in sources():
        ticker = filing["ticker"]
        if ticker not in baseline:
            continue
        previous = baseline[ticker]
        if any(check["result"] for check in previous["note_discovery"]):
            raise ValueError(f"{ticker} audit no longer supports zero ordinary-path coverage.")
        source = metadata(filing)
        if sha256(original).hexdigest() != source["source_hash"] or source["source_hash"] != previous["original_sha256"]:
            raise ValueError(f"{ticker} original differs from the pinned audit.")
        questions = [question for question in questions if question["case_id"] in previous["lookups"]]
        if {question["case_id"] for question in questions} != previous["lookups"].keys():
            raise ValueError(f"{ticker} lookup questions differ from the pinned audit.")
        inventory = filing_inventory(original)
        ordinary = ordinary_lookup(inventory, original, source, questions)
        if json_bytes(ordinary) != json_bytes(previous["lookups"]):
            raise ValueError(f"{ticker} ordinary lookups differ from the pinned audit.")
        candidate, passages, check = candidate_lookup(inventory, original, source, questions)
        reviewed = {
            group: [locate_anchor(inventory.document.blocks, inventory.lines, anchor).locator() for anchor in anchors]
            for group, anchors in CORE_ANCHORS[ticker].items()
        }
        passage_records = []
        for passage in passages:
            locators = [block.locator() for block in passage.blocks]
            matches = all(locator in locators for locator in reviewed[passage.topic])
            passage_records.append({**passage.reopen(inventory.lines), "matches_review": matches})
        covered = sorted({record["topic"] for record in passage_records if record["matches_review"]})
        filings[ticker] = {"original_sha256": source["source_hash"], "source_url": source["source_url"],
                           "accession": source["accession"], "reviewed_core_anchors": CORE_ANCHORS[ticker],
                           "reviewed_core_locators": reviewed, "candidate_passages": passage_records,
                           "unmatched_candidate_passages": sum(not item["matches_review"] for item in passage_records),
                           "candidate_policy_check": check}
        for question in questions:
            case = question["case_id"]
            extra = PERIOD_SPECIFIC_GROUPS.get((ticker, question["fiscal_year"]), ())
            cases[case] = {"applicable_groups": sorted([*reviewed, *OTHER_GROUPS[ticker], *extra]),
                           "baseline": score_lookup(ordinary[case], previous["lookups"][case], [], reviewed,
                                                    original, source["source_hash"]),
                           "candidate": score_lookup(candidate[case], previous["lookups"][case], covered, reviewed,
                                                     original, source["source_hash"])}
    if filings.keys() != baseline.keys():
        raise ValueError("A pinned filing is missing.")
    return cases, filings


def controls(filings: Record) -> Record:
    result: Record = {}
    archive_path = PHASE / "expanded-extraction/development-inputs.zip"
    checked = {
        "0000109198-25-000010": ("TJX", 2025, "56360000000",
                                "267a195a79d63c6dbe3763ef245baf6d0d5f0bbf825281ef4bd00dbe99c020eb"),
        "0000745732-25-000010": ("ROST", 2024, "21129219000",
                                "cfb868481664f09e22d9dedffc133a7f9b70f51f7feee806755b9f7f4a5795c3"),
    }
    with ZipFile(BytesIO(hashed_bytes(archive_path, CONTROLS_SHA))) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        for accession, (ticker, year, amount, digest) in checked.items():
            filing, = (entry for entry in manifest["sources"] if entry["accession"] == accession)
            original = archive.read(filing["path"])
            if sha256(original).hexdigest() != digest:
                raise ValueError(f"{ticker} control original differs.")
            source = metadata(filing)
            question = {"case_id": ticker, "fiscal_year": year,
                        "question": f"What was reported consolidated revenue in FY{year}?"}
            inventory = filing_inventory(original)
            baseline = ordinary_lookup(inventory, original, source, [question])[ticker]
            candidate, _, check = candidate_lookup(inventory, original, source, [question])
            if baseline != candidate[ticker] or baseline["answer"]["status"] != "answered":
                raise ValueError(f"{ticker} positive control changed or withheld its verified answer.")
            if baseline["answer"]["fact"]["normalized_amount"] != amount:
                raise ValueError(f"{ticker} positive control amount differs from the reviewed total.")
            excerpts = [citation_text(original, digest, citation) for citation in baseline["answer"]["citations"]]
            result[ticker] = {"original_sha256": digest, "lookup": baseline, "candidate_matches_baseline": True,
                              "candidate_policy_check": check, "citation_excerpts": excerpts}

    _, original, _ = next(item for item in sources() if item[0]["ticker"] == "ADSK")
    inventory = filing_inventory(original)
    cash_flow = locate_anchor(inventory.document.blocks, inventory.lines, "f-421")
    cash_locator = cash_flow.locator()
    result["cash_flow_only"] = {
        "anchor": "f-421", "text": cash_flow.text, "locator": cash_locator,
        "covered": any(span_contains(passage["locator"], cash_locator)
                       for passage in filings["ADSK"]["candidate_passages"]),
    }
    return result | alphabet_controls()


def alphabet_controls() -> Record:
    """Exercise the changed fallback with known-supported and qualified evidence."""
    archive = PHASE.parent / "phase05/originals/goog-20231231.htm.gz"
    original = gzip.decompress(hashed_bytes(archive, ALPHABET_ARCHIVE_SHA))
    inventory = filing_inventory(original)
    if inventory.original_sha256 != ALPHABET_ORIGINAL_SHA:
        raise ValueError("The Alphabet control original differs.")
    source = {
        "source_id": f"sha256:{ALPHABET_ORIGINAL_SHA}", "source_hash": ALPHABET_ORIGINAL_SHA,
        "company": "Alphabet Inc.", "form": "10-K", "filing_date": "2024-01-31", "accession": "0001652044-24-000022",
        "source_url": "https://www.sec.gov/Archives/edgar/data/1652044/000165204424000022/goog-20231231.htm",
        "provenance": {"kind": "local_original"},
    }
    question = {"case_id": "GOOG", "fiscal_year": 2023, "question": "What was reported consolidated revenue in FY2023?"}
    baseline = ordinary_lookup(inventory, original, source, [question])["GOOG"]
    candidate, passages, check = candidate_lookup(inventory, original, source, [question])
    scored = score_lookup(candidate["GOOG"], baseline, [], {}, original, ALPHABET_ORIGINAL_SHA)
    if (check["outcome"] != "policy_checks_passed" or candidate["GOOG"] != baseline
            or not scored["numeric_answer"] or scored["incorrect_or_unsupported_numeric"]
            or baseline["fact"]["normalized_amount"] != "307394000000"):
        raise ValueError("The Alphabet control failed to verify through both paths.")
    result = {"GOOG": {"original_sha256": ALPHABET_ORIGINAL_SHA, "lookup": baseline,
                      "candidate_matches_baseline": True, "candidate_policy_check": check,
                      "citation_excerpts": [citation_text(original, ALPHABET_ORIGINAL_SHA, citation)
                                            for citation in baseline["answer"]["citations"]]}}

    recognition, = (passage.blocks[0] for passage in passages if passage.topic == "recognition")
    start = locator_byte(original, recognition.locator())
    heading = b"Revenue Recognition</span></div>"
    end = original.index(heading, start) + len(heading)
    prefix, title, rest = original[:start], original[start:end], original[end:]
    mutants = {
        "missing": prefix + title.replace(heading, b"Unrelated Disclosure</span></div>") + rest,
        "conflicting": prefix + title + b"<p>Reported consolidated revenue for fiscal 2023 was misstated.</p>" + rest,
    }
    for label, changed in mutants.items():
        if changed == original:
            raise ValueError(f"The synthetic {label} control mutation did not apply.")
        digest = sha256(changed).hexdigest()
        changed_source = source | {"provenance": {"kind": "synthetic"}, "source_id": f"sha256:{digest}",
                                   "source_hash": digest}
        candidate, _, check = candidate_lookup(filing_inventory(changed), changed, changed_source, [question])
        result[label] = {"synthetic": True, "source_sha256": digest, "candidate_policy_check": check,
                         "lookup": candidate["GOOG"]}
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    cases, filings = compare_opened_cases()
    write_new(args.output, gzip.compress(json_bytes({
        "inputs": {"runner_sha256": RUNNER_SHA, "control_archive_sha256": CONTROLS_SHA,
                   "alphabet_archive_sha256": ALPHABET_ARCHIVE_SHA,
                   "baseline_traces": BASELINE},
        "cases": cases, "filings": filings, "controls": controls(filings),
    }), mtime=0))


if __name__ == "__main__":
    main()
