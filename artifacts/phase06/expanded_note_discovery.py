"""Measure retrieval of ancillary disclosures on the four opened #90 filings."""

import argparse
from collections.abc import Iterator
import gzip
from pathlib import Path
import re
import sys

from applicable_note_experiment import compare_opened_cases
from expanded_extraction_holdout import json_bytes, write_new
from revenue_extraction_fresh_replay import block_sockets
from reviewed_extraction_pilot import RUNNER_SHA, Record, sources

from frag.income_html import EvidenceText, original_span
from frag.revenue_selection import FilingInventory, filing_inventory

# The discovery pass uses visible text and table shape. It receives no
# issuer names, reviewed coordinates, fiscal years, or expected amounts.
PROSE = {
    "acquisition": re.compile(
        r"results of operations[^.!?]{0,200}?(?:are|were) included[^.!?]{0,220}?(?:date of acquisition|acquisition dates?|"
        r"dates of the respective acquisitions)|financial results.{0,120}?included.{0,120}?post-acquisition|"
        r"acquisition closed on [a-z]+ \d{1,2}, \d{4}|we acquired .{0,100}?businesses during the years ended|"
        r"acquisitions,? net of divestitures,? increased revenue|"
        r"acquisitions are not material.{0,250}?no pro forma financial information", re.I,
    ),
    "divestiture": re.compile(r"divestiture date.{0,80}?not been reclassified to discontinued operations", re.I),
    "estimate_change": re.compile(r"booking rate adjustments increased net sales", re.I),
    "hedge": re.compile(r"foreign currency forward contracts.{0,300}?recognized in various revenue line items", re.I),
    "loyalty": re.compile(
        r"transaction prices?.{0,100}?points issued.{0,600}?redeemed|"
        r"^\(\d+\).{0,100}?co-branded credit card arrangements|"
        r"^\(\d+\).{0,180}?performance obligations.{0,140}?points.{0,100}?no effect on revenues", re.I,
    ),
    "sales_model": re.compile(
        r"sales incentives.{0,360}?reduction to subscription revenue|"
        r"new transaction model.{0,650}?transaction occurs directly", re.I,
    ),
}
REVENUE_TOTAL = re.compile(r"total (?:net )?(?:revenues?|sales)", re.I)
TABLE_END = re.compile(r"</table\s*>", re.I)


def table_topic(context: str, labels: list[str]) -> str | None:
    row_labels = set(labels)
    if ({"net sales by contract type", "net sales by customer", "net sales by geographic region"} <= row_labels
            or {"intersegment sales", "total intersegment sales"} <= row_labels):
        return "revenue_breakdown"
    if any(REVENUE_TOTAL.fullmatch(label) for label in labels) and re.search(
        r"disaggregat\w+|components of .{0,50}?net revenue from contracts with customers|"
        r"sales, cost of sales and operating profit for each of our business segments|"
        r"revenues for our reportable segments, reconciled to consolidated amounts", context, re.I,
    ):
        return "revenue_breakdown"
    if "net revenue" in labels and "derivatives designated as hedging instruments" in context:
        return "hedge"
    if "contract liabilities" in context and any(label.startswith("revenue recognized") for label in labels):
        return "loyalty"
    return None


def candidate_sites(inventory: FilingInventory) -> Iterator[Record]:
    """Identify evidence that needs an applicability decision before opening its HTML."""
    for block in inventory.document.blocks:
        if block.end is not None:
            for topic, pattern in PROSE.items():
                if pattern.search(block.text):
                    yield {"topic": topic, "kind": "paragraph", "locator": {
                        "start": block.locator(), "end_exclusive": EvidenceText(block.end).locator(),
                    }}
    for table in inventory.document.visible_tables:
        if table.nested or not table.complete:
            continue
        context = " ".join(block.text.casefold() for block in table.nearby)
        labels = [next((cell.text.casefold() for cell in row if cell.text), "") for row in table.rows]
        table_disclosure = table_topic(context, labels)
        if table_disclosure is None:
            continue
        line, column = table.position
        for line_index in range(line - 1, len(inventory.lines)):
            end = TABLE_END.search(inventory.lines[line_index], column if line_index == line - 1 else 0)
            if end:
                yield {"topic": table_disclosure, "kind": "table", "locator": {
                    "start": EvidenceText(table.position).locator(),
                    "end_exclusive": EvidenceText((line_index + 1, end.end())).locator(),
                }}
                break
        else:
            raise ValueError("The visible table cannot be reopened from the original.")


def retrieve(inventory: FilingInventory) -> list[Record]:
    candidates = sorted(candidate_sites(inventory), key=location_sort_key)
    return [site | {"excerpt": original_span(inventory.lines, site["locator"]["start"], site["locator"]["end_exclusive"])}
            for site in candidates]


def location_sort_key(record: Record) -> tuple[int, int, str]:
    start = record["locator"]["start"]
    return start["line"], start["character"], record["topic"]


# Positions identify the reviewed passage or table within the pinned original.
# They are one-based lines and zero-based character offsets from the HTML
# parser. Periods and disclosure groups follow the frozen #88 and #89 reviews.
Location = tuple[str, int, int]
Targets = dict[str, tuple[Location, ...]]
REVIEWED: dict[str, dict[int, Targets]] = {
    "ADSK": {
        year: {
            "disaggregation": (("revenue_breakdown", 8, 1745953),),
            "hedges": (("hedge", 8, 2453409),),
            "transaction_model": (("sales_model", 8, 695483), ("sales_model", 8, 696239)),
            "acquisitions": (("acquisition", 8, acquisition),),
        }
        for year, acquisition in ((2025, 2312541), (2024, 2350723), (2023, 2355060))
    },
    "HLT": {
        year: {
            "honors": (("loyalty", 8, 1520958),) + (
                (("loyalty", 8, 1574447), ("loyalty", 8, 1580370), ("loyalty", 8, 1580923))
                if year == 2024 else ()
            ),
            "segment_reconciliation": (("revenue_breakdown", 8, 2340410),),
            "revenue_hedges": (("hedge", 8, 2333966),),
            **({"acquisitions": (("acquisition", 8, 1567853), ("acquisition", 8, 1572605))}
               if year == 2024 else {}),
        }
        for year in (2024, 2023, 2022)
    },
    "LMT": {
        year: {
            "booking_rate_adjustments": (("estimate_change", 8, 1357591),),
            "disaggregation": (("revenue_breakdown", 8, 1450130), ("revenue_breakdown", 8, 1512452),
                               ("revenue_breakdown", 8, detailed_sales)),
            "ces_divestiture": (("divestiture", 8, 635503),),
            **({"terran_orbital": (("acquisition", 8, 1328491),)} if year == 2024 else {}),
        }
        for year, detailed_sales in ((2024, 1528456), (2023, 1615899), (2022, 1684836))
    },
    "RSG": {
        year: {
            "disaggregation": (("revenue_breakdown", 8, 2827262),),
            "acquisitions_and_divestitures": {
                2024: (("acquisition", 8, 1783179), ("acquisition", 8, 1823360), ("acquisition", 8, 760696)),
                2023: (("acquisition", 8, 1783179), ("acquisition", 8, 1823360)),
                2022: (("acquisition", 8, 693384),),
            }[year],
        }
        for year in (2024, 2023, 2022)
    },
}
INAPPLICABLE = {"ADSK": {"cash_flow_reclassification": (8, 1474297)},
                "RSG": {"next_year_acquisition": (8, 1823713)}}


def location(record: Record) -> Location:
    start = record["locator"]["start"]
    return record["topic"], start["line"], start["character"] - 1


def run() -> Record:
    cases, core_filings = compare_opened_cases()
    filings = {}
    scores = {}
    controls = {}
    for filing, original, questions in sources():
        ticker = filing["ticker"]
        if ticker not in core_filings:
            continue
        inventory = filing_inventory(original)
        candidates = retrieve(inventory)
        reviewed_locations = {site for year in REVIEWED[ticker].values() for sites in year.values() for site in sites}
        locations = {location(candidate) for candidate in candidates}
        for name, (line, column) in INAPPLICABLE.get(ticker, {}).items():
            block, = (item for item in inventory.document.blocks if item.position == (line, column))
            controls[name] = {"ticker": ticker, "locator": block.locator(), "text": block.text,
                              "retrieved": any(site[1:] == block.position for site in locations)}
        filings[ticker] = {
            "original_sha256": inventory.original_sha256,
            "source_url": filing["source_url"],
            "ancillary_candidates": [{**candidate, "matches_review": location(candidate) in reviewed_locations}
                                     for candidate in candidates],
            "unmatched_ancillary_candidates": len(locations - reviewed_locations),
        }
        for question in questions:
            case_id, year = question["case_id"], question["fiscal_year"]
            if case_id not in cases:
                continue
            case = cases[case_id]
            core = case["candidate"]["covered_groups"]
            targets = REVIEWED[ticker][year]
            if set(targets) != set(case["applicable_groups"]) - {"consolidation", "recognition"}:
                raise ValueError(f"Ancillary review does not account for all groups in {case_id}.")
            ancillary = sorted(group for group, sites in targets.items() if locations.issuperset(sites))
            scores[case_id] = {
                "applicable_groups": case["applicable_groups"],
                "ordinary": case["baseline"]["covered_groups"],
                "core_only": core,
                "expanded": sorted([*core, *ancillary]),
                "reviewed_ancillary_locations": targets,
                "missing_ancillary_locations": {group: [site for site in sites if site not in locations]
                                               for group, sites in targets.items() if group not in ancillary},
                "supported_applicability": case["candidate"]["supported_groups"],
                "verified_fact": case["candidate"]["verified_fact"],
                "numeric_answer": case["candidate"]["numeric_answer"],
                "incorrect_or_unsupported_numeric": case["candidate"]["incorrect_or_unsupported_numeric"],
            }
    if scores.keys() != cases.keys():
        raise ValueError("A case is missing from the expanded replay.")
    return {"runner_sha256": RUNNER_SHA, "cases": scores, "filings": filings, "controls": controls}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    write_new(args.output, gzip.compress(json_bytes(run()), mtime=0))


if __name__ == "__main__":
    main()
