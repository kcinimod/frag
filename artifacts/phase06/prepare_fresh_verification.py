"""Inspect SEC originals independently and seal the manually reviewed #77 cohort."""

import argparse
from collections import deque
from datetime import date
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
import re
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile

from expanded_extraction_holdout import json_bytes
from verify_expanded_extraction import PHASE, digest, issuer_key, load, require, verify_cohort


Record = dict[str, Any]
PUBLIC = PHASE / "fresh-verification"
REVENUE = re.compile(r"\b(?:revenue|revenues|sales)\b", re.I)


class OriginalTables(HTMLParser):
    """Read physical HTML coordinates and inline facts without importing FRAG."""

    def __init__(self, original: bytes) -> None:
        super().__init__()
        self.text = original.decode("utf-8-sig")
        self.line_starts = [0, *(match.end() for match in re.finditer("\n", self.text))]
        self.bom = len(original) - len(self.text.encode())
        self.tables: list[Record] = []
        self.stack: list[Record] = []
        self.preceding: deque[str] = deque(maxlen=32)
        self.feed(self.text)
        self.close()

    def position(self) -> int:
        line, character = self.getpos()
        return self.line_starts[line - 1] + character

    def byte_at(self, index: int) -> int:
        return self.bom + len(self.text[:index].encode())

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "table":
            table = {"heading": " ".join(self.preceding), "rows": [], "cell": None}
            self.tables.append(table)
            self.stack.append(table)
        if not self.stack:
            return
        table = self.stack[-1]
        if tag == "tr":
            table["rows"].append([])
        elif tag in {"td", "th"} and table["rows"]:
            cell = {"text": [], "inline": [], "span": int(attributes.get("colspan") or 1),
                    "rowspan": int(attributes.get("rowspan") or 1),
                    "position": self.position()}
            table["rows"][-1].append(cell)
            table["cell"] = cell
        elif tag == "ix:nonfraction" and table["cell"] is not None:
            table["cell"]["inline"].append((self.position(), attributes))

    def handle_endtag(self, tag: str) -> None:
        if self.stack and tag in {"tr", "td", "th"}:
            self.stack[-1]["cell"] = None
        elif self.stack and tag == "table":
            self.stack.pop()

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.preceding.append(data.strip())
        if self.stack and self.stack[-1]["cell"] is not None:
            self.stack[-1]["cell"]["text"].append(data)


def cell_text(cell: Record) -> str:
    return " ".join("".join(cell["text"]).split())


def discover(folder: Path) -> None:
    for ticker in sorted(folder.iterdir()):
        path = ticker / "original.htm"
        if not path.exists():
            continue
        print(ticker.name)
        original = OriginalTables(path.read_bytes())
        for table_num, table in enumerate(original.tables, 1):
            for row_num, row in enumerate(table["rows"], 1):
                if not row or not REVENUE.search(cell_text(row[0])):
                    continue
                facts = [(index, attrs["name"], cell_text(cell))
                         for index, cell in enumerate(row, 1) for _, attrs in cell["inline"]
                         if REVENUE.search(attrs.get("name", "").split(":")[-1])
                         or "revenue" in attrs.get("name", "").lower()
                         or "sales" in attrs.get("name", "").lower()]
                if len(facts) < 3:
                    continue
                print(table_num, row_num, cell_text(row[0]), facts)
                print("  Heading:", table["heading"][-650:])
                print("  Rows:", [(index, [(col, cell_text(cell)) for col, cell in enumerate(header, 1)
                                            if cell_text(cell)])
                                  for index, header in enumerate(table["rows"][:row_num - 1], 1)
                                  if any(cell_text(cell) for cell in header)][-10:])


def first_filing(submissions: Record) -> tuple[str, str, str, str]:
    recent = submissions["filings"]["recent"]
    return min((filed, accession, primary, end) for filed, accession, primary, end, form in zip(
        recent["filingDate"], recent["accessionNumber"], recent["primaryDocument"],
        recent["reportDate"], recent["form"], strict=True,
    ) if form == "10-K" and filed.startswith("2025"))


def cover_incorporation(original: bytes) -> str:
    cover = re.search(
        rb"""<ix:nonnumeric\b[^>]*\bname=["']dei:EntityIncorporationStateCountryCode["'][^>]*>(.*?)</ix:nonnumeric>""",
        original, re.I | re.S,
    )
    require(cover is not None, "cover incorporation")
    assert cover is not None
    return re.sub(rb"<[^>]*>", b"", cover[1]).decode().strip()


def review_filing(original: OriginalTables, selection: Record, company_facts: Record, accession: str) -> Record:
    table_num, row_num = selection["table"], selection["row"]
    rows = original.tables[table_num - 1]["rows"]
    row = rows[row_num - 1]
    observations = []
    for fiscal_year, value_column, header_cells in selection["periods"]:
        cell = row[value_column - 1]
        (index, attrs), = cell["inline"]
        concept = attrs["name"].split(":")[-1]
        scale = 10 ** int(attrs["scale"])
        amount = Decimal(cell_text(cell).removeprefix("$").strip().replace(",", "")) * scale
        context = re.search(r'<xbrli:context\b[^>]*\bid=["\']' + re.escape(attrs["contextref"])
                            + r'["\'][^>]*>(.*?)</xbrli:context>', original.text, re.I | re.S)
        require(context is not None, (accession, attrs["contextref"]))
        assert context is not None
        start, end = (context[1].split(f"<xbrli:{name}>")[1].split("<")[0] for name in ("startDate", "endDate"))
        api = company_facts["facts"]["us-gaap"][concept]["units"]["USD"]
        require(any((item.get("accn"), item.get("start"), item["end"], item["val"]) == (
            accession, start, end, amount,
        ) for item in api), (accession, fiscal_year, concept))
        observations.append({
            "fiscal_year": fiscal_year, "start": start, "end": end,
            "days": (date.fromisoformat(end) - date.fromisoformat(start)).days + 1,
            "raw_amount": cell_text(cell), "normalized_amount": str(amount),
            "currency": "USD", "scope": "consolidated", "scale": scale,
            "dom_cell": value_column, "original_byte_offset": original.byte_at(index),
            "inline_id": attrs["id"], "inline_concept": attrs["name"],
            "inline_context": attrs["contextref"], "company_facts_concept": concept,
            "header_cells": [
                {"row": r, "cell": c, "text": cell_text(rows[r - 1][c - 1]),
                 "byte": original.byte_at(rows[r - 1][c - 1]["position"])}
                for r, c in header_cells
            ],
        })
    label = next(cell for cell in row if cell_text(cell))
    return {
        "accession": accession, "dom_table": table_num, "dom_row": row_num,
        "statement_title": selection["title"], "row_label": cell_text(label),
        "label_cell_byte": original.byte_at(label["position"]),
        "layout": selection["layout"], "observations": observations,
        "fiscal_columns_and_leading_rows": [
            {"row": index, "cells": [(cell_text(cell), cell["span"]) for cell in header]}
            for index, header in enumerate(rows[:row_num - 1], 1) if any(cell_text(cell) for cell in header)
        ],
    }


def seal(downloads: Path, selections: Path, custody: Path) -> None:
    order = load((PUBLIC / "order.json").read_bytes())
    decisions = load(selections.read_bytes())
    require(len(decisions["reviewed"]) == 12, "reviewed issuer count")
    sources, reviews, questions, expected = [], [], [], []
    (custody / "runner").mkdir(parents=True)
    (custody / "scorer").mkdir()
    with (ZipFile(custody / "runner/inputs.zip", "x", ZIP_DEFLATED) as runner,
          ZipFile(custody / "scorer/expected.zip", "x", ZIP_DEFLATED) as scorer):
        for ticker, cik in order["primary"] + order["reserves"]:
            if ticker in decisions["excluded"]:
                continue
            choice = decisions["reviewed"].get(ticker)
            require(choice is not None, (ticker, "missing review or eligibility decision"))
            payloads = {filename: (downloads / ticker / filename).read_bytes()
                        for filename in ("original.htm", "submissions.json", "companyfacts.json")}
            submissions = load(payloads["submissions.json"])
            filing_date, accession, document, report_end = first_filing(submissions)
            review = review_filing(OriginalTables(payloads["original.htm"]), choice,
                                   load(payloads["companyfacts.json"]), accession)
            reviews.append(review)
            issuer = submissions["name"]
            sources.append({
                "issuer": issuer, "ticker": ticker, "cik": str(cik).zfill(10), "accession": accession,
                "family_names": sorted({issuer_key(issuer),
                                        *(issuer_key(entry["name"]) for entry in submissions["formerNames"]),
                                        *(issuer_key(name) for name in choice.get("family_names", []))}),
                "family_ciks": [str(cik).zfill(10) for cik in choice.get("family_ciks", [])],
                "incorporation": cover_incorporation(payloads["original.htm"]),
                "form": "10-K", "filing_date": filing_date, "report_end": report_end,
                "source_url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{document}",
                "path": f"{accession}/original.htm",
                "file_sha256": {name: digest(payload) for name, payload in payloads.items()},
            })
            years = [obs["fiscal_year"] for obs in review["observations"]]
            for year in years + ([min(years) - 1] if len(sources) <= 4 else []):
                case = {"case_id": f"{ticker}-{year}", "accession": accession, "fiscal_year": year}
                questions.append(case | {"question": f"What was revenue in FY{year}?"})
                expected.append(case | {"expected": "present" if year in years else "absent_period",
                                        "statement_period_inventory": years})
            for filename, payload in payloads.items():
                target = scorer if filename == "companyfacts.json" else runner
                target.writestr(f"{accession}/{filename}", payload)
            if len(sources) == 12:
                break
        runner.writestr("manifest.json", json_bytes({
            "cohort": "held_out", "sources": sources, "questions": questions,
        }))
        reference = {"cohort": "held_out", "reviews": reviews, "expected": expected}
        scorer.writestr("review.json", json_bytes(reference))
        scorer.writestr("selection.json", json_bytes(decisions))
    with ZipFile(custody / "runner/inputs.zip") as runner, ZipFile(custody / "scorer/expected.zip") as scorer:
        verify_cohort(runner, reference, scorer, "held_out")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("downloads", type=Path)
    parser.add_argument("--seal", type=Path)
    parser.add_argument("--selections", type=Path)
    args = parser.parse_args()
    if args.seal:
        if not args.selections:
            parser.error("--seal requires --selections")
        seal(args.downloads, args.selections, args.seal)
    else:
        discover(args.downloads)
