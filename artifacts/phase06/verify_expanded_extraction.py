"""Verify the #65 evidence seals from scorer custody without network access."""

import argparse
from collections import Counter, deque
from datetime import date
from decimal import Decimal
from hashlib import sha256
from html import unescape
from html.parser import HTMLParser
from io import BytesIO
import json
from pathlib import Path
import re
from typing import Any
from zipfile import ZipFile


PHASE = Path(__file__).resolve().parent
PUBLIC = PHASE / "expanded-extraction"
Record = dict[str, Any]


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def load(data: bytes) -> Record:
    record: Record = json.loads(data)
    return record


def require(condition: bool, detail: object) -> None:
    if not condition:
        raise ValueError(f"Cohort verification failed: {detail}")


def issuer_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def identity(source: Record) -> dict[str, set[str]]:
    hashes = source.get("file_sha256")
    return {
        "issuer_family": set(source.get("family_names", ()))
        | {issuer_key(name) for name in source.get("issuer_names", ())},
        "cik": {source["cik"], *source.get("family_ciks", ())},
        "accession": {source["accession"]},
        "original_sha256": {hashes["original.htm"] if hashes else source["sha256"]},
    }


def disjointness(
    prior: list[Record], development: list[Record], held_out: list[Record]
) -> Record:
    report = {}
    for name, cohort, earlier in (
        ("development_vs_prior", development, prior),
        ("held_out_vs_prior", held_out, prior),
        ("held_out_vs_development", held_out, development),
        ("within_development", development, []),
        ("within_held_out", held_out, []),
    ):
        seen: dict[str, set[str]] = {key: set() for key in identity(cohort[0])}
        overlaps = {key: 0 for key in seen}
        for source in earlier:
            for key, values in identity(source).items():
                seen[key].update(values)
        for source in cohort:
            for key, values in identity(source).items():
                overlaps[key] += len(seen[key] & values)
                if name.startswith("within_"):
                    seen[key].update(values)
        require(not any(overlaps.values()), (name, overlaps))
        report[name] = overlaps
    return report


def verify_observation(
    original: bytes, facts: Record, accession: str, observation: Record
) -> None:
    start, end = observation["start"], observation["end"]
    days = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
    amount = Decimal(observation["raw_amount"].replace(",", "")) * observation["scale"]
    require((days, amount, "USD", "consolidated") == (
        observation["days"], Decimal(observation["normalized_amount"]),
        observation["currency"], observation["scope"],
    ), (accession, observation["fiscal_year"], "observation"))
    prefix = original[observation["original_byte_offset"]:]
    tag = re.match(rb"<ix:nonfraction\b[^>]*>", prefix, re.I)
    require(tag is not None, (accession, "original inline tag"))
    if tag is None:
        return
    attrs = {key.decode("ascii").lower(): value.decode("ascii") for key, value in
             re.findall(rb"""([\w:-]+)=["']([^"']*)["']""", tag[0])}
    require((attrs["id"], attrs["name"], attrs["contextref"], 10 ** int(attrs["scale"])) == (
        observation["inline_id"], observation["inline_concept"],
        observation["inline_context"], observation["scale"],
    ), (accession, "original value-cell anchor"))
    value, closing, _ = prefix[tag.end():].partition(b"</")
    require(bool(closing) and unescape(value.decode("utf-8")).strip() == observation["raw_amount"],
            (accession, "original value-cell text"))
    context_id = re.escape(attrs["contextref"].encode())
    context = re.search(
        rb"""<xbrli:context\b[^>]*\bid=["']""" + context_id + rb"""["'][^>]*>(.*?)</xbrli:context>""",
        original, re.I | re.S,
    )
    require(context is not None and all(
        f"<xbrli:{field}>{value}</xbrli:{field}>".encode() in context[1].lower()
        for field, value in (("startdate", start), ("enddate", end))
    ), (accession, "original context dates"))
    concept = observation["company_facts_concept"]
    corroboration = facts["facts"]["us-gaap"][concept]["units"]["USD"]
    require(any(
        (fact.get("accn"), fact.get("start"), fact["end"], fact["val"])
        == (accession, start, end, amount) for fact in corroboration
    ), (accession, concept, "SEC Company Facts corroboration"))


class StatementTable(HTMLParser):
    """Read the reviewed table's physical rows and cells independently of FRAG."""

    def __init__(self, table_number: int) -> None:
        super().__init__()
        self.table_number = table_number
        self.tables = 0
        self.stack: list[int] = []
        self.rows: list[list[tuple[int, list[str], dict[str, str]]]] = []
        self.heading: deque[str] = deque(maxlen=500)
        self.cell: tuple[int, list[str], dict[str, str]] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table":
            self.tables += 1
            self.stack.append(self.tables)
        if not self.stack or self.stack[-1] != self.table_number:
            return
        if tag == "tr":
            self.rows.append([])
        if tag in {"td", "th"} and self.rows:
            self.cell = (int(dict(attrs).get("colspan") or 1), [], {})
            self.rows[-1].append(self.cell)
        if tag == "ix:nonfraction" and self.cell is not None:
            attributes = dict(attrs)
            inline_id, concept = attributes.get("id"), attributes.get("name")
            if inline_id and concept:
                self.cell[2][inline_id] = concept

    def handle_endtag(self, tag: str) -> None:
        if self.stack and self.stack[-1] == self.table_number and tag in {"td", "th", "tr"}:
            self.cell = None
        if self.stack and tag == "table":
            self.stack.pop()

    def handle_data(self, data: str) -> None:
        if self.tables < self.table_number and data.strip():
            self.heading.append(data)
        if self.cell is not None:
            self.cell[1].append(data)


def visible_text(text: str) -> str:
    return re.sub(r"[\s\u200b]+", "", text).casefold()


def verify_statement(original: bytes, accession: str, review: Record) -> None:
    table = StatementTable(review["dom_table"])
    table.feed(original.decode("utf-8-sig"))
    row_index = review["dom_row"] - 1
    require(0 <= row_index < len(table.rows), (accession, "statement row"))
    preceding = "".join(table.heading) + "".join(
        "".join(parts) for row in table.rows[:row_index] for _, parts, _ in row
    )
    require(visible_text(review["statement_title"]) in visible_text(preceding),
            (accession, "statement heading"))
    revenue_row = table.rows[row_index]
    labels = (visible_text("".join(parts)) for _, parts, _ in revenue_row)
    require(next((label for label in labels if label), None) == visible_text(review["row_label"]),
            (accession, "statement row label"))
    original_headers = {}
    for number, row in enumerate(table.rows[:row_index], 1):
        cells = [(visible_text("".join(parts)), span) for span, parts, _ in row]
        if any(text for text, _ in cells):
            original_headers[number] = cells
    reviewed_headers = {
        header["row"]: [(visible_text(text), span) for text, span in header["cells"]]
        for header in review["fiscal_columns_and_leading_rows"]
    }
    require(original_headers == reviewed_headers, (accession, "statement header cells"))
    observations = review["observations"]
    concepts = {observation["inline_concept"] for observation in observations}
    actual_ids = {inline_id for _, _, inline in revenue_row
                  for inline_id, concept in inline.items() if concept in concepts}
    require(actual_ids == {obs["inline_id"] for obs in observations},
            (accession, "full annual value-cell inventory"))
    fiscal_focus = re.search(
        rb"""<ix:nonnumeric\b[^>]*\bname=["']dei:DocumentFiscalYearFocus["'][^>]*>(.*?)</ix:nonnumeric>""",
        original, re.I | re.S,
    )
    focus = re.sub(rb"<[^>]*>", b"", fiscal_focus[1]).strip() if fiscal_focus else b""
    require(focus.isdigit() and [obs["fiscal_year"] for obs in observations] == [
        int(focus) - index for index in range(len(observations))
    ], (accession, "original fiscal year inventory"))
    for observation in observations:
        column = observation["dom_cell"] - 1
        require(0 <= column < len(revenue_row) and observation["inline_id"] in revenue_row[column][2],
                (accession, "statement value cell", column + 1))


def verify_cohort(
    runner: ZipFile, scoring: Record, corroboration: ZipFile, name: str
) -> tuple[list[Record], Record]:
    manifest = load(runner.read("manifest.json"))
    sources = manifest["sources"]
    reviews = {review["accession"]: review for review in scoring["reviews"]}
    require(manifest["cohort"] == scoring["cohort"] == name, name)
    require(len(sources) == len(reviews) == 12, (name, "issuer counts"))
    require({source["accession"] for source in sources} == reviews.keys(), name)
    for source in sources:
        accession = source["accession"]
        original = runner.read(source["path"])
        for filename, expected in source["file_sha256"].items():
            archive = corroboration if filename == "companyfacts.json" else runner
            require(digest(archive.read(f"{accession}/{filename}")) == expected, (accession, filename))
        require(digest(original) == source["file_sha256"]["original.htm"], source["path"])
        metadata = load(runner.read(f"{accession}/submissions.json"))
        recent = metadata["filings"]["recent"]
        first = min(
            (filing_date, candidate, primary, report_end)
            for filing_date, candidate, primary, report_end, form in zip(
                recent["filingDate"], recent["accessionNumber"], recent["primaryDocument"],
                recent["reportDate"], recent["form"], strict=True,
            )
            if form == "10-K" and filing_date.startswith("2025")
        )
        require(first == (source["filing_date"], accession, source["source_url"].rsplit("/", 1)[-1],
                          source["report_end"]), (accession, "filing eligibility"))
        require(str(metadata["cik"]).zfill(10) == source["cik"], (accession, "registrant CIK"))
        review = reviews[accession]
        observations = review["observations"]
        require(bool(review["statement_title"] and review["row_label"]
                     and review["fiscal_columns_and_leading_rows"]), accession)
        require(observations[0]["end"] == source["report_end"], (accession, "current period"))
        require(len({o["dom_cell"] for o in observations}) == len(observations), accession)
        verify_statement(original, accession, review)
        facts = load(corroboration.read(f"{accession}/companyfacts.json"))
        for observation in observations:
            verify_observation(original, facts, accession, observation)

    expected = {case["case_id"]: case for case in scoring["expected"]}
    questions = manifest["questions"]
    require(len(questions) == len(expected) == len(scoring["expected"]), name)
    seen: set[tuple[str, int]] = set()
    absent_issuers = set()
    for question in questions:
        accession, year = question["accession"], question["fiscal_year"]
        inventory = [observation["fiscal_year"] for observation in reviews[accession]["observations"]]
        outcome = "present" if year in inventory else "absent_period"
        require((accession, year) not in seen, (name, "duplicate question"))
        seen.add((accession, year))
        require(expected[question["case_id"]] == {
            "case_id": question["case_id"], "accession": accession, "fiscal_year": year,
            "expected": outcome, "statement_period_inventory": inventory,
        }, question["case_id"])
        if outcome == "absent_period":
            require(year == min(inventory) - 1, question["case_id"])
            absent_issuers.add(accession)
    observations = {(accession, observation["fiscal_year"])
                    for accession, review in reviews.items() for observation in review["observations"]}
    require(observations <= seen, (name, "question coverage"))
    require(len(absent_issuers) == (4 if name == "held_out" else 0), (name, "absent periods"))
    return sources, {
        "issuer_families": len(sources),
        "observations": len(observations),
        "questions": len(questions),
        "absent_period_questions": len(questions) - len(observations),
        "layout_counts": dict(sorted(Counter(
            label for review in reviews.values() for label in review["layout"]
        ).items())),
    }


def audit(custody: Path) -> Record:
    """Recompute archive hashes, prior disjointness, and the summarized review."""
    paths = {
        "protocol": PHASE / "EXPANDED_EXTRACTION_PROTOCOL.md",
        "prior_inventory": PUBLIC / "prior-inventory.json",
        "development_inputs": PUBLIC / "development-inputs.zip",
        "development_review": PUBLIC / "development-review.json",
        "held_out_inputs": custody / "runner/inputs.zip",
        "held_out_scoring": custody / "scorer/expected.zip",
    }
    require(not paths["held_out_inputs"].resolve().is_relative_to(PHASE.parents[1]), custody)
    require(not paths["held_out_scoring"].resolve().is_relative_to(PHASE.parents[1]), custody)
    payloads = {name: path.read_bytes() for name, path in paths.items()}
    prior = load(payloads["prior_inventory"])["originals"]
    hashes = {name: digest(payload) for name, payload in payloads.items()}
    with (
        ZipFile(BytesIO(payloads["development_inputs"])) as development,
        ZipFile(BytesIO(payloads["held_out_inputs"])) as runner,
        ZipFile(BytesIO(payloads["held_out_scoring"])) as scorer,
    ):
        dev_sources, dev_report = verify_cohort(
            development, load(payloads["development_review"]), development, "development"
        )
        held_sources, held_report = verify_cohort(runner, load(scorer.read("review.json")), scorer, "held_out")
        selection = scorer.read("selection.json")
        order = load(selection)
        require([source["ticker"] for source in dev_sources] == order["development"][:12], "development order")
        require({source["ticker"] for source in held_sources} == set(order["held_out"][:12]), "held-out order")
        require(set(scorer.namelist()) == {
            "review.json", "selection.json", *(f'{source["accession"]}/companyfacts.json' for source in held_sources)
        }, "held-out scoring archive members")
        require(set(runner.namelist()) == {"manifest.json", *(
            f'{source["accession"]}/{filename}' for source in held_sources
            for filename in ("original.htm", "submissions.json")
        )}, "held-out runner archive members")
        hashes["selection_plan"] = digest(selection)
    return {
        "sha256": hashes,
        "prior_ciks": len({source["cik"] for source in prior}),
        "prior_originals": len(prior),
        "development": dev_report,
        "held_out": held_report,
        "disjointness": disjointness(prior, dev_sources, held_sources),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("custody", type=Path)
    args = parser.parse_args()
    receipt = load((PUBLIC / "receipt.json").read_bytes())
    actual = audit(args.custody)
    require(actual == receipt["audit"], "sealed receipt")
    print("Verified 12 development and 12 held-out filings, four absent-period controls, and both custody seals.")


if __name__ == "__main__":
    main()
