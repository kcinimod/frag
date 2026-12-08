"""Build and check independent annual revenue cohort seals."""

import argparse
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
import gzip
from html import unescape
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import quote
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from expanded_extraction_holdout import json_bytes
from prepare_fresh_verification import OriginalTables, cell_text, first_filing, review_filing
from verify_expanded_extraction import PHASE, Record, digest, identity, issuer_key, load, require


PUBLIC = PHASE / "fresh-live-lookup"
WHOLE_FILING = PHASE / "whole-filing-cohort"
HISTORY = {
    "earlier": ("expanded-extraction/prior-inventory.json", ("originals",)),
    "issue65_development": ("fresh-verification/prior-inventory.json", ("development",)),
    "issue65_holdout": ("fresh-verification/prior-inventory.json", ("previous_holdout",)),
    "issue77": ("fresh-verification/freeze.json", ("cohort", "filings")),
    "issue85": ("fresh-lookup/freeze.json", ("cohort", "filings")),
    "later_development": ("revenue-selection-acceptance/final-development-inventory.json", ("sources",)),
}
TAG = re.compile(rb"<(/?)([\w:-]+)\b[^>]*>")
ATTRIBUTE = re.compile(rb"""([\w:-]+)=["']([^"']*)["']""")
YEAR_HEADER = re.compile(r"(?:[A-Za-z]+\s+\d{1,2},\s*)?(20\d{2})")
AMOUNT_CELL = re.compile(r"\(?\s*[+-]?\s*\$?\s*\d[\d,]*(?:\.\d+)?\s*\)?")
DOMESTIC = frozenset(
    "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT "
    "NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split()
)
STATE_NAMES = frozenset(
    "Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia|"
    "Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|"
    "Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|"
    "New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|"
    "South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West Virginia|"
    "Wisconsin|Wyoming|District of Columbia".split("|")
)


def visible(payload: bytes) -> str:
    # Join text within inline formatting and preserve separation between blocks.
    payload = re.sub(rb"</?(?:div|p|td|th|br|tr)\b[^>]*>", b" ", payload, flags=re.I)
    return " ".join(unescape(TAG.sub(b"", payload).decode("utf-8")).replace("\u200b", "").split())


def marker(payload: bytes, start: int, end: int) -> Record:
    require(0 <= start < end <= len(payload), (start, end))
    return {"byte_start": start, "byte_end": end, "sha256": digest(payload[start:end])}


def cover_date(text: str) -> str:
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        return datetime.strptime(re.sub(r",\s*", ", ", text), "%B %d, %Y").date().isoformat()


def filing_url(cik: int, accession: str, document: str) -> str:
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{quote(document, safe='')}"


class OriginalEvidence(OriginalTables):
    def __init__(self, payload: bytes) -> None:
        self.payload = payload
        super().__init__(payload)
        self.elements: dict[str, int] = {}
        self.facts: dict[str, list[int]] = {}
        for tag in re.finditer(rb"<(?:ix:nonnumeric|ix:continuation|xbrli:context|xbrli:unit)\b[^>]*>", payload, re.I):
            attrs = self.attributes(tag[0])
            if "id" in attrs:
                self.elements[attrs["id"]] = tag.start()
            if "name" in attrs:
                self.facts.setdefault(attrs["name"].lower(), []).append(tag.start())

    @staticmethod
    def attributes(tag: bytes) -> dict[str, str]:
        return {key.decode().lower(): value.decode() for key, value in ATTRIBUTE.findall(tag)}

    def element(self, start: int) -> tuple[Record, dict[str, str]]:
        opening = TAG.match(self.payload, start)
        require(opening is not None, ("opening tag", start))
        assert opening is not None
        name = opening[2].lower()
        depth = 1
        pattern = re.compile(rb"<(/?)" + re.escape(name) + rb"\b[^>]*>", re.I)
        for tag in pattern.finditer(self.payload, opening.end()):
            depth += -1 if tag[1] else int(not tag[0].endswith(b"/>"))
            if depth == 0:
                return marker(self.payload, start, tag.end()), self.attributes(opening[0])
        raise ValueError(f"Unclosed element at {start}")

    def text_at(self, span: Record) -> str:
        return visible(self.payload[span["byte_start"]:span["byte_end"]])

    def tagged(self, start: int) -> list[Record]:
        spans: list[Record] = []
        visited: set[int] = set()
        while start not in visited:
            visited.add(start)
            span, attrs = self.element(start)
            spans.append(span)
            if "continuedat" not in attrs:
                return spans
            start = self.elements[attrs["continuedat"]]
        raise ValueError(f"Cyclic inline continuation at {start}")

    def fact(self, name: str) -> Record:
        spans = [self.element(start)[0] for start in self.facts[f"dei:{name}".lower()]]
        require(len({self.text_at(span) for span in spans}) == 1, (name, "cover fact agreement"))
        return spans[0]

    def cell_span(self, cell: Record) -> Record:
        return self.element(self.byte_at(cell["position"]))[0]


def history() -> tuple[dict[str, list[Record]], dict[str, str]]:
    inventories: dict[str, list[Record]] = {}
    hashes: dict[str, str] = {}
    for label, (path, keys) in HISTORY.items():
        payload = (PHASE / path).read_bytes()
        hashes[path] = digest(payload)
        data = load(payload)
        for key in keys:
            data = data[key]
        require(isinstance(data, list) and all(isinstance(entry, dict) for entry in data), path)
        assert isinstance(data, list)
        inventories[label] = data
    return inventories, hashes


def whole_filing_history() -> tuple[dict[str, list[Record]], dict[str, str]]:
    inventories, hashes = history()

    def record(path: str) -> Record:
        payload = (PHASE / path).read_bytes()
        hashes[path] = digest(payload)
        return load(payload)

    opened = record("opened-live-lookup/freeze.json")["opened_originals"]
    from_issue85 = {source["ticker"]: source for source in inventories["issue85"]}
    inventories["issue102"] = [from_issue85[ticker] for ticker in opened]

    def original_hash(source: Record) -> str:
        return source["file_sha256"]["original.htm"]

    require(all(original_hash(from_issue85[ticker]) == sha for ticker, sha in opened.items()),
            "issue102 opened identities")

    directory = "fresh-live-lookup"
    receipt = record(f"{directory}/receipt.json")
    freeze = record(f"{directory}/evaluation-freeze.json")
    measurement = record(f"{directory}/measurement/hashes.json")
    require(freeze["receipt_sha256"] == hashes[f"{directory}/receipt.json"]
            and measurement["freeze_sha256"] == hashes[f"{directory}/evaluation-freeze.json"]
            and receipt["archives"] == freeze["archives"] == measurement["archives"],
            "issue103 and issue104 custody provenance")
    custody = PHASE / directory / "custody"
    for name, sha in receipt["archives"].items():
        require(archive_hash(custody / name) == sha, ("prior custody seal", name))
    with ZipFile(custody / "runner/inputs.zip") as runner, ZipFile(custody / "scorer/expected.zip") as scorer:
        sources = load(runner.read("manifest.json"))["sources"]
        choices = load(scorer.read("selection.json"))["reviewed"]
        inventories["issue103_issue104"] = [
            source | family_metadata(
                load(runner.read(f"{source['accession']}/submissions.json")), choices[source["ticker"]],
            )
            for source in sources
        ]
    require({(source["ticker"], source["accession"], original_hash(source)) for source in sources} == {
        (source["ticker"], source["accession"], source["sha256"]) for source in measurement["originals"]
    } and len(sources) == len(measurement["originals"]) == 12, "issue104 measured identities")

    opened_sources = from_issue85 | {source["ticker"]: source for source in inventories["issue103_issue104"]}
    qualification = []
    for ticker in ("ADSK", "LYFT", "NKE", "UBER", "WDAY"):
        path = f"whole-filing-lookup/{ticker}.json.gz"
        payload = (PHASE / path).read_bytes()
        hashes[path] = digest(payload)
        source = opened_sources[ticker]
        require(load(gzip.decompress(payload))["original_sha256"] == original_hash(source),
                ("issue108 original identity", ticker))
        qualification.append(source)
    inventories["issue108"] = qualification
    return inventories, hashes


@dataclass(frozen=True)
class CustodyProtocol:
    issue: int
    directory: Path
    eligibility: Path
    qualification: str
    release: str
    history: Callable[[], tuple[dict[str, list[Record]], dict[str, str]]]


LIVE_LOOKUP_PROTOCOL = CustodyProtocol(
    103, PUBLIC, PHASE / "FRESH_LIVE_LOOKUP_PROTOCOL.md", "issue102",
    "held pending the #104 scorer and acceptance freeze", history,
)
WHOLE_FILING_PROTOCOL = CustodyProtocol(
    109, WHOLE_FILING, WHOLE_FILING / "PROTOCOL.md", "issue108",
    "held pending qualification and the freeze of both arms and the scorer", whole_filing_history,
)


def statement_columns(rows: list[list[Record]]) -> dict[tuple[int, int], tuple[int, int]]:
    """Map physical cell coordinates to columns, accounting for spanning cells."""
    spans_until: dict[int, int] = {}
    columns = {}
    for row_index, row in enumerate(rows, 1):
        col = 0
        for cell_index, cell in enumerate(row, 1):
            while spans_until.get(col, 0) >= row_index:
                col += 1
            end = col + cell["span"]
            for covered in range(col, end):
                require(spans_until.get(covered, 0) < row_index, "overlapping statement cells")
                spans_until[covered] = row_index + cell["rowspan"] - 1
            columns[row_index, cell_index] = (col, end)
            col = end
    return columns


def verify_fiscal_inventory(original: OriginalEvidence, review: Record) -> tuple[list[int], str]:
    rows = original.tables[review["dom_table"] - 1]["rows"]
    leading, revenue = rows[:review["dom_row"] - 1], rows[review["dom_row"] - 1]
    observations = review["observations"]
    years = [obs["fiscal_year"] for obs in observations]
    year_by_end = {obs.get("end"): obs["fiscal_year"] for obs in observations}
    header_rows: list[list[tuple[str, int, int]]] = []
    for row_index, row in enumerate(leading, 1):
        labels = [(label[0], row_index, cell_index) for cell_index, cell in enumerate(row, 1)
                  if (label := YEAR_HEADER.fullmatch(cell_text(cell)))]
        if len(labels) >= 2:
            header_rows.append(labels)
    require(len(header_rows) == 1, "unique original fiscal-year heading row")
    labels = header_rows[0]
    dates = [len(label) > 4 for label, _, _ in labels]
    dated_headers = all(dates)
    require(dated_headers or not any(dates), "consistent fiscal header format")
    headers = {
        year_by_end.get(cover_date(label), -1) if dated_headers else int(label): (row, cell)
        for label, row, cell in labels
    }
    require(len(header_rows[0]) == len(headers) == len(years) == 3 and set(headers) == set(years),
            "complete original fiscal-year heading inventory")
    require({obs["dom_cell"] for obs in observations} == {
        index for index, cell in enumerate(revenue, 1) if AMOUNT_CELL.fullmatch(cell_text(cell))
    }, "complete original revenue amount inventory")
    columns = statement_columns(rows[:review["dom_row"]])
    for obs in observations:
        year = obs["fiscal_year"]
        row, cell = headers[year]
        require((row, cell) in {(header["row"], header["cell"]) for header in obs["header_cells"]},
                (year, "reviewed fiscal header"))
        amount_start, amount_end = columns[review["dom_row"], obs["dom_cell"]]
        header_start, header_end = columns[row, cell]
        require(header_start <= amount_start < amount_end <= header_end,
                (year, "fiscal header and value column alignment"))
    return years, "printed dates" if dated_headers else "printed year labels"


def verify_monetary_scale(caption: str, scales: list[int]) -> int:
    caption = caption.strip().removeprefix("(")
    matches = [scale for word, scale in (("thousands", 1000), ("millions", 1000000))
               if re.search(rf"\bin {word}\b|^{word}\b", caption, re.I)]
    require(len(matches) == 1 and bool(scales) and all(scale == matches[0] for scale in scales),
            (caption, "statement monetary scale"))
    return matches[0]


def add_statement_evidence(original: OriginalEvidence, choice: Record, review: Record) -> None:
    table = original.tables[choice["table"] - 1]
    rows = table["rows"]
    row = rows[choice["row"] - 1]
    first_cell = next(cell for header in rows for cell in header)
    first = original.byte_at(first_cell["position"])
    first_amount_column = min(obs["dom_cell"] for obs in review["observations"])
    end = original.byte_at(row[first_amount_column - 1]["position"])
    # The title, registrant, and monetary caption can sit outside the table.
    # Align the left edge to a tag so the excerpt always decodes as UTF-8.
    start = original.payload.find(b"<", max(0, first - 5500), first)
    context = marker(original.payload, start, end)
    context_text = issuer_key(original.text_at(context))
    require(issuer_key(choice["title"]) in context_text, (review["accession"], "statement title"))
    issuer_spans = [context] if "issuer_note_byte" not in choice else original.tagged(choice["issuer_note_byte"])
    require(any(issuer_key(choice["statement_issuer"]) in issuer_key(original.text_at(span))
                for span in issuer_spans), (review["accession"], "statement issuer"))
    require(issuer_key(choice["monetary_caption"]) in context_text, (review["accession"], "monetary caption"))
    review["statement_context"] = context
    review["statement_issuer"] = choice["statement_issuer"]
    review["statement_issuer_spans"] = issuer_spans
    review["monetary_caption"] = choice["monetary_caption"]
    if "monetary_caption_byte" in choice:
        position = choice["monetary_caption_byte"]
        caption, _ = original.element(position)
        require(context["byte_start"] <= position < caption["byte_end"] <= end
                and issuer_key(original.text_at(caption)) == issuer_key(choice["monetary_caption"]),
                (review["accession"], "original monetary caption span"))
        review["monetary_caption_span"] = caption
        caption_cells = [original.byte_at(cell["position"]) for header in rows[:choice["row"] - 1]
                         for cell in header]
        if position in caption_cells:
            review["caption_layout"] = "inside statement table"
        else:
            # Check that the reviewed preamble follows the previous table and
            # precedes the statement's first cell.
            previous_table = original.payload.lower().rfind(b"</table>", 0, first)
            require(previous_table < position < first, (review["accession"], "owned preamble caption"))
            review["caption_layout"] = "outside statement table"
    review["registrant"] = original.fact("EntityRegistrantName")
    review["fiscal_focus"] = original.fact("DocumentFiscalYearFocus")
    review["period_end"] = original.fact("DocumentPeriodEndDate")
    review["document_type"] = original.fact("DocumentType")
    review["incorporation"] = original.fact("EntityIncorporationStateCountryCode")
    review["scope_note"] = choice["scope_note"]
    review["label_span"] = original.cell_span(next(cell for cell in row if cell_text(cell).strip("\u200b")))
    review["fiscal_calendar"] = choice["calendar"]
    review["fiscal_year_end"] = original.fact("CurrentFiscalYearEndDate")
    if "calendar_note" in choice:
        note = choice["calendar_note"]
        spans = original.tagged(note["byte"])
        require(any(issuer_key(note["anchor"]) in issuer_key(original.text_at(span)) for span in spans),
                (review["accession"], "fiscal calendar disclosure"))
        review["fiscal_calendar_disclosure"] = {"spans": spans, "reason": note["reason"]}
    review["unresolved_judgments"] = choice.get("unresolved_judgments", [])
    review["fiscal_focus_review"] = choice.get("fiscal_focus_review")
    focus = int(original.text_at(review["fiscal_focus"]))
    observations = review["observations"]
    verify_monetary_scale(choice["monetary_caption"], [obs["scale"] for obs in observations])
    years, header_layout = verify_fiscal_inventory(original, review)
    review["statement_period_inventory"] = years
    if "monetary_caption_span" in review:
        review["fiscal_header_layout"] = header_layout
    require(years == list(range(years[0], years[0] - 3, -1)), (review["accession"], "year order"))
    require(years[0] == focus or bool(review["fiscal_focus_review"]), (review["accession"], "fiscal focus"))
    require(cover_date(original.text_at(review["period_end"])) == observations[0]["end"],
            (review["accession"], "report end"))
    for obs, expected in zip(observations, choice["checked_amounts"], strict=True):
        value_cell = row[obs["dom_cell"] - 1]
        (_, attrs), = value_cell["inline"]
        obs["original_value_cell"] = original.cell_span(value_cell)
        obs["original_reporting_interval"] = original.element(original.elements[attrs["contextref"]])[0]
        obs["original_unit"] = original.element(original.elements[attrs["unitref"]])[0]
        require("USD" in original.text_at(obs["original_unit"]), (review["accession"], "USD unit"))
        require(b"<xbrldi:" not in original.payload[
            obs["original_reporting_interval"]["byte_start"]:obs["original_reporting_interval"]["byte_end"]
        ].lower(), (review["accession"], "unsegmented context"))
        require(obs["raw_amount"] == expected, (review["accession"], obs["fiscal_year"], "visible amount"))
        for header in obs["header_cells"]:
            header["span"] = original.cell_span(rows[header["row"] - 1][header["cell"] - 1])
        if "actual_week_ends" in choice:
            obs["actual_week_end"] = choice["actual_week_ends"][str(obs["fiscal_year"])]


def disclosures(original: OriginalEvidence, choice: Record, years: list[int]) -> list[Record]:
    results = []
    for note in choice["notes"]:
        scope = note.get("years", years)
        require(bool(scope) and set(scope) <= set(years), (note["id"], "disclosure years"))
        spans = original.tagged(note["byte"])
        heading, _ = original.element(note["heading_byte"])
        require(bool(note["heading"]) and issuer_key(note["heading"]) in issuer_key(original.text_at(heading)[:230]),
                (note["id"], "disclosure context heading"))
        require(any(issuer_key(note["anchor"]) in issuer_key(original.text_at(span)) for span in spans),
                (note["id"], "disclosure text"))
        results.append({
            "id": note["id"], "category": note["category"], "years": scope,
            "judgment": note["judgment"], "reason": note["reason"], "anchor": note["anchor"],
            "spans": spans, "heading": note["heading"], "heading_span": heading,
        })
    require(len({entry["id"] for entry in results}) == len(results), "unique disclosure IDs")
    require(any(note["category"] == "recognition" and note["judgment"] == "required"
                and note["years"] == years for note in results), "reporting basis for each period")
    return results


def write_member(archive: ZipFile, name: str, data: bytes) -> None:
    member = ZipInfo(name)
    member.compress_type = ZIP_DEFLATED
    archive.writestr(member, data, compresslevel=9)


def archive_hash(path: Path) -> str:
    return digest(path.read_bytes())


def selection_hashes(protocol: CustodyProtocol, revision: str) -> dict[str, str]:
    paths = {"order_sha256": protocol.directory / "order.json", "protocol_sha256": protocol.eligibility}
    hashes = {key: archive_hash(path) for key, path in paths.items()}
    if protocol is WHOLE_FILING_PROTOCOL:
        require(re.fullmatch(r"[0-9a-f]{40}", revision) is not None, "full selection freeze revision")
        repository = PHASE.parents[1]
        for key, path in paths.items():
            relative = path.relative_to(repository).as_posix()
            frozen = subprocess.check_output(
                ["git", "cat-file", "blob", f"{revision}:{relative}"], cwd=repository,
            )
            require(digest(frozen) == hashes[key], ("selection freeze revision", relative))
    return hashes


def verify_entry_allowlist(archive: ZipFile, expected: set[str]) -> None:
    entries = archive.namelist()
    require(len(entries) == len(expected) and set(entries) == expected, "archive entry allowlist")


def verify_archives(root: Path, receipt: Path, protocol: CustodyProtocol = LIVE_LOOKUP_PROTOCOL) -> Record:
    published = load(receipt.read_bytes())
    require(set(published["archives"]) == {"runner/inputs.zip", "scorer/expected.zip"}, "archive paths")
    require(published["issue"] == protocol.issue, "cohort issue")
    for path, expected in published["archives"].items():
        require(archive_hash(root / path) == expected, path)
    prior, histories = protocol.history()
    require(published["prior_inventory_sha256"] == histories, "historical inventory hashes")
    for key, sha in selection_hashes(protocol, published["selection_revision"]).items():
        require(published[key] == sha, ("frozen eligibility and order", key))
    with ZipFile(root / "runner/inputs.zip") as runner, ZipFile(root / "scorer/expected.zip") as scorer:
        regenerated = validate_members(runner, scorer, prior, protocol)
    require(regenerated == published["audit"], "independent audit")
    return published


def validate_members(
    runner: ZipFile, scorer: ZipFile, prior: dict[str, list[Record]],
    protocol: CustodyProtocol = LIVE_LOOKUP_PROTOCOL,
) -> Record:
    manifest = load(runner.read("manifest.json"))
    reference = load(scorer.read("review.json"))
    choices = load(scorer.read("selection.json"))
    sources = manifest["sources"]
    require(set(manifest) == {"cohort", "sources", "questions"} and manifest["cohort"] == "held_out",
            "runner manifest allowlist")
    require(reference["cohort"] == "held_out", "scorer cohort")
    require(len(sources) == len(reference["reviews"]) == 12, "12 accepted issuers")
    require(len(manifest["questions"]) == len(reference["expected"]) == 40, "40 questions")
    order = load((protocol.directory / "order.json").read_bytes())
    planned = [(ticker, f"{cik:010}") for ticker, cik in order["primary"] + order["reserves"]]
    exclusions = choices["excluded"]
    require(set(exclusions) <= {ticker for ticker, _ in planned}
            and all(isinstance(reason, str) and reason.strip() for reason in exclusions.values()),
            "documented eligibility exclusions")
    accepted = [(source["ticker"], source["cik"]) for source in sources]
    require(accepted == [entry for entry in planned if entry[0] not in exclusions][:12]
            and set(choices["reviewed"]) == {ticker for ticker, _ in accepted},
            "frozen registrant and decision order")
    expected_runner, expected_scorer = {"manifest.json"}, {"review.json", "selection.json"}
    audited_sources = []
    questions = []
    outcomes = []
    for index, (source, review) in enumerate(zip(sources, reference["reviews"], strict=True)):
        accession = source["accession"]
        base = f"{accession}/"
        expected_runner.update({base + "original.htm", base + "submissions.json"})
        expected_scorer.add(base + "companyfacts.json")
        payload = runner.read(source["path"])
        submissions = runner.read(base + "submissions.json")
        facts = scorer.read(base + "companyfacts.json")
        choice = choices["reviewed"][source["ticker"]]
        require(make_source(source["ticker"], int(source["cik"]), payload, submissions) == source,
                (accession, "source manifest"))
        audited_sources.append(source | family_metadata(load(submissions), choice))
        require(json_bytes(make_review(source, payload, facts, choice)) == json_bytes(review),
                (accession, "reopened review"))
        actual_questions, actual_expected = cases(source, review, index < 4)
        questions.extend(actual_questions)
        outcomes.extend(actual_expected)
    require(questions == manifest["questions"] and outcomes == reference["expected"],
            "frozen questions and period inventory")
    for archive, expected in ((runner, expected_runner), (scorer, expected_scorer)):
        verify_entry_allowlist(archive, expected)
    report = audit_sources(prior, audited_sources)
    if protocol is LIVE_LOOKUP_PROTOCOL:
        qualification_path = PHASE / "opened-live-lookup/freeze.json"
        opened = load(qualification_path.read_bytes())["opened_originals"]
        opened_overlaps = {source["ticker"] for source in sources} & opened.keys()
        opened_hash_overlaps = {source["file_sha256"]["original.htm"] for source in sources} & set(opened.values())
        require(not (opened_overlaps or opened_hash_overlaps), "issue102 opened originals")
        report["issue102_opened"] = {
            "prior_originals": len(opened), "ticker": len(opened_overlaps),
            "original_sha256": len(opened_hash_overlaps), "inventory_sha256": archive_hash(qualification_path),
        }
    reviews = reference["reviews"]
    calendars = Counter(review["fiscal_calendar"] for review in reviews)
    required = Counter(note["category"] for review in reviews for note in review["disclosures"]
                       if note["judgment"] == "required")
    require(set(calendars) == {"calendar year", "fixed noncalendar year", "52/53-week year"},
            "fiscal calendar coverage")
    require("recognition" in required and bool(required.keys() - {"recognition", "scope", "disaggregation"}),
            "material reporting-basis coverage")
    audit = {
        "disjointness": report,
        "issuer_families": len(sources),
        "present_period_questions": sum(case["expected"] == "present" for case in reference["expected"]),
        "absent_period_questions": sum(case["expected"] == "absent_period" for case in reference["expected"]),
        "calendars": dict(calendars),
        "required_disclosure_groups": dict(required),
        "required_disclosure_group_years": sum(
            len(note["years"]) for review in reviews for note in review["disclosures"]
            if note["judgment"] == "required"
        ),
        "unresolved_judgments": sum(len(review["unresolved_judgments"]) for review in reviews),
        "exclusions": choices["excluded"],
    }
    if protocol is WHOLE_FILING_PROTOCOL:
        captions = Counter(review["caption_layout"] for review in reviews)
        headers = Counter(review["fiscal_header_layout"] for review in reviews)
        require(set(captions) == {"inside statement table", "outside statement table"}
                and set(headers) == {"printed dates", "printed year labels"}, "statement layout coverage")
        require(all(any(note["category"] == "scope" and note["judgment"] == "required"
                        and note["years"] == review["statement_period_inventory"]
                        for note in review["disclosures"]) for review in reviews), "reviewed consolidation scope")
        audit["statement_layouts"] = {"monetary_caption": dict(captions), "fiscal_header": dict(headers)}
        audit["eligibility_exclusions"] = len(audit.pop("exclusions"))
    return audit


def audit_sources(prior: dict[str, list[Record]], sources: list[Record]) -> Record:
    identities = [identity(source) for source in sources]
    report = {}
    for label, entries in (("within_cohort", []), *prior.items()):
        seen: dict[str, set[str]] = {key: set() for key in identities[0]}
        overlaps = dict.fromkeys(seen, 0)
        for entry in entries:
            if entry.get("issuer"):
                entry = entry | {"issuer_names": [*entry.get("issuer_names", ()), entry["issuer"]]}
            for key, values in identity(entry).items():
                seen[key].update(values)
        for candidate in identities:
            for key, values in candidate.items():
                overlaps[key] += len(seen[key] & values)
                if label == "within_cohort":
                    seen[key].update(values)
        require(not any(overlaps.values()), (label, overlaps))
        report[label] = {"prior_originals": len(entries), **overlaps}
    return report


def make_source(ticker: str, cik: int, payload: bytes, submissions: bytes) -> Record:
    metadata = load(submissions)
    filed, accession, document, end = first_filing(metadata)
    cik_text = f"{cik:010}"
    require(f"{int(metadata['cik']):010}" == cik_text and metadata["stateOfIncorporation"] in DOMESTIC | {""},
            (ticker, "domestic registrant"))
    return {
        "ticker": ticker, "cik": cik_text, "issuer": metadata["name"], "accession": accession,
        "form": "10-K", "filing_date": filed, "report_end": end,
        "source_url": filing_url(cik, accession, document),
        "path": f"{accession}/original.htm",
        "file_sha256": {"original.htm": digest(payload), "submissions.json": digest(submissions)},
    }


def family_metadata(metadata: Record, choice: Record) -> Record:
    return {
        "family_names": sorted({issuer_key(metadata["name"]),
                                *(issuer_key(entry["name"]) for entry in metadata["formerNames"]),
                                *(issuer_key(name) for name in choice["family_names"])}),
        "family_ciks": sorted(choice["family_ciks"]),
    }


def make_review(source: Record, payload: bytes, facts: bytes, choice: Record) -> Record:
    original = OriginalEvidence(payload)
    review = review_filing(original, choice | {"layout": [choice["calendar"]]}, load(facts), source["accession"])
    add_statement_evidence(original, choice, review)
    require(issuer_key(original.text_at(review["registrant"])) in {
        issuer_key(source["issuer"]), *(issuer_key(name) for name in choice["family_names"]),
    },
            (source["accession"], "original cover registrant"))
    require(original.text_at(review["document_type"]) == "10-K"
            and cover_date(original.text_at(review["period_end"])) == source["report_end"],
            (source["accession"], "original form and report end"))
    require(original.text_at(review["incorporation"]) in STATE_NAMES | DOMESTIC,
            (source["accession"], "original domestic incorporation"))
    review["disclosures"] = disclosures(original, choice, [obs["fiscal_year"] for obs in review["observations"]])
    review["company_facts_sha256"] = digest(facts)
    return review


def cases(source: Record, review: Record, absence: bool) -> tuple[list[Record], list[Record]]:
    inventory = review["statement_period_inventory"]
    questions, expected = [], []
    for year in inventory + ([min(inventory) - 1] if absence else []):
        case = {"case_id": f"{source['ticker']}-{year}", "accession": source["accession"], "fiscal_year": year}
        questions.append(case | {"question": f"What was revenue in FY{year}?"})
        expected.append(case | {
            "expected": "present" if year in inventory else "absent_period",
            "statement_period_inventory": inventory,
        })
    return questions, expected


def seal(
    downloads: Path, selection: Path, root: Path, revision: str,
    protocol: CustodyProtocol = LIVE_LOOKUP_PROTOCOL,
) -> Record:
    choices = load(selection.read_bytes())
    order = load((protocol.directory / "order.json").read_bytes())
    sources: list[Record] = []
    reviews: list[Record] = []
    questions: list[Record] = []
    expected: list[Record] = []
    freeze_hashes = selection_hashes(protocol, revision)
    prior, hashes = protocol.history()
    (root / "runner").mkdir(parents=True)
    (root / "scorer").mkdir()
    with ZipFile(root / "runner/inputs.zip", "x") as runner, ZipFile(root / "scorer/expected.zip", "x") as scorer:
        for ticker, cik in order["primary"] + order["reserves"]:
            if ticker in choices["excluded"]:
                continue
            choice = choices["reviewed"][ticker]
            folder = downloads / ticker
            payload, submissions, facts = ((folder / name).read_bytes() for name in
                                            ("original.htm", "submissions.json", "companyfacts.json"))
            source = make_source(ticker, cik, payload, submissions)
            print(f"Reviewing {ticker}", flush=True)
            review = make_review(source, payload, facts, choice)
            case_questions, case_expected = cases(source, review, len(sources) < 4)
            base = f"{source['accession']}/"
            write_member(runner, base + "original.htm", payload)
            write_member(runner, base + "submissions.json", submissions)
            write_member(scorer, base + "companyfacts.json", facts)
            sources.append(source)
            reviews.append(review)
            questions.extend(case_questions)
            expected.extend(case_expected)
            if len(sources) == 12:
                break
        write_member(runner, "manifest.json", json_bytes({"cohort": "held_out", "sources": sources, "questions": questions}))
        write_member(scorer, "review.json", json_bytes({
            "cohort": "held_out", "reviews": reviews, "expected": expected,
            "method": "Independent desk review of the audited HTML and linked applicable notes, "
                      "corroborated against accession-specific SEC Company Facts without FRAG or candidate output.",
        }))
        write_member(scorer, "selection.json", json_bytes(choices))
    archive_paths = ("runner/inputs.zip", "scorer/expected.zip")
    with ZipFile(root / archive_paths[0]) as runner, ZipFile(root / archive_paths[1]) as scorer:
        audit = validate_members(runner, scorer, prior, protocol)
    receipt = {
        "issue": protocol.issue, "selection_revision": revision,
        "qualification": protocol.qualification, "release": protocol.release,
        **freeze_hashes,
        "prior_inventory_sha256": hashes,
        "archives": {name: archive_hash(root / name) for name in archive_paths},
        "audit": audit,
    }
    (root / "receipt.json").write_bytes(json_bytes(receipt))
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--whole-filing", action="store_true", help="Use the #109 freeze and historical audit.")
    subcommands = parser.add_subparsers(dest="command", required=True)
    prepare = subcommands.add_parser("seal")
    prepare.add_argument("downloads", type=Path)
    prepare.add_argument("selection", type=Path)
    prepare.add_argument("root", type=Path)
    prepare.add_argument("--selection-revision", required=True)
    verify = subcommands.add_parser("verify")
    verify.add_argument("root", type=Path)
    verify.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    protocol = WHOLE_FILING_PROTOCOL if args.whole_filing else LIVE_LOOKUP_PROTOCOL
    sys.addaudithook(block_sockets)
    if args.command == "seal":
        receipt = seal(args.downloads, args.selection, args.root, args.selection_revision, protocol)
    else:
        receipt = verify_archives(args.root, args.receipt or protocol.directory / "receipt.json", protocol)
    sys.stdout.buffer.write(json_bytes(receipt))


def block_sockets(event: str, _args: tuple[object, ...]) -> None:
    if event.startswith("socket."):
        raise RuntimeError("Cohort verification is offline.")


if __name__ == "__main__":
    main()
