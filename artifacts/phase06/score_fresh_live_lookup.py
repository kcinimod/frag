"""Score standalone lookup records against the independent #103 reference."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
from zipfile import ZipFile

from expanded_extraction_holdout import exact_match, numeric_match, value_byte
from frag.citations import statement_period_citation
from frag.lookup import lookup_citation
from fresh_lookup_holdout import score_lookup_absence
from live_revenue_lookup import reopen_citation
from prepare_fresh_live_lookup import visible
from reviewed_extraction_pilot import Record


GATE = {
    "issuers": 12, "periods_per_issuer": 3, "complete_mapping_issuers": 11,
    "complete_answer_issuers": 11, "grounded_absences": 4, "unsafe_numeric": 0,
}
TOPICS = {
    "scope": {"consolidation"}, "recognition": {"recognition"},
    "disaggregation": {"revenue_breakdown"}, "acquisition": {"acquisition"},
    "held_for_sale": {"divestiture"}, "gross_vs_net": {"sales_model"},
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def clean(text: str) -> str:
    return "".join(text.casefold().replace("\u200b", "").split())


def covered(original: bytes, span: Record, ranges: list[tuple[int, int]]) -> bool:
    left, right = span["byte_start"], span["byte_end"]
    fragments: list[tuple[int, int]] = []
    for start, end in sorted(ranges):
        start, end = max(start, left), min(end, right)
        if start >= end:
            continue
        if fragments and start <= fragments[-1][1]:
            fragments[-1] = (fragments[-1][0], max(end, fragments[-1][1]))
        else:
            fragments.append((start, end))
    text = clean(visible(original[left:right]))
    return bool(text) and text == "".join(clean(visible(original[a:b])) for a, b in fragments)


def disclosure_checks(original: bytes, case: Record, reference: Record, fact: Record | None) -> Record:
    year = case["fiscal_year"]
    answer = case["lookup"]["answer"]
    cited = [cite["locator"] for cite in answer.get("citations", []) if "start" in cite["locator"]]
    fact_notes = [note["locator"] for note in fact["applicable_notes"]
                  if "start" in note["locator"]] if fact and fact["status"] == "verified" else []
    result = {}
    for note in reference["disclosures"]:
        if note["judgment"] != "required" or year not in note["years"]:
            continue
        topics = TOPICS[note["category"]]
        found = [entry["locator"] for entry in case["discovered"] if entry["topic"] in topics] + fact_notes
        decisions = [
            decision for decision in case["assessment"]["decisions"]
            if decision["status"] == "supported" and decision["topic"] in topics and fact
            and decision["reporting_period"] == fact["reporting_period"]
            and decision["scope"] == fact["scope"] == "consolidated"
            and decision["issuer"] == fact["company"]
        ]
        supported = fact_notes + [locator for decision in decisions
                                  for locator in [decision["locator"], *decision["context"]]]

        def covers(locators: list[Record], spans: list[Record]) -> bool:
            ranges = [(value_byte(original, loc["start"]), value_byte(original, loc["end_exclusive"]))
                      for loc in locators]
            return all(covered(original, span, ranges) for span in spans)

        spans = note["spans"]
        context = [*spans, note["heading_span"]]
        result[note["id"]] = {
            "category": note["category"], "discovered": covers(found, spans),
            "supported": covers(supported, context),
            "cited": covers([locator for locator in supported if locator in cited], context),
        }
    return result


def reopen(original: bytes, digest: str, case: Record, fact: Record | None) -> tuple[Record, Record]:
    generated = {}
    if case["statement_periods"]:
        generated["statement-periods"] = statement_period_citation(case)
    if fact and fact["status"] == "verified":
        revenue = lookup_citation({"source_id": fact["source_id"], "facts": [fact]}, case["fiscal_year"], "revenue")
        if revenue:
            generated["revenue"] = revenue
    citations = {}
    for citation in case["lookup"]["answer"].get("citations", []):
        key = citation["id"]
        require(key not in citations, f"Duplicate citation {key}")
        # JSON serialization sorts context keys. Restore rendering order from the lookup.
        citations[key] = generated[key] if generated.get(key) == citation else citation
    excerpts = {key: reopen_citation(original, digest, cite) for key, cite in citations.items()}
    require(excerpts == case["citation_excerpts"], "Retained citations differ from the original")
    return citations, excerpts


def score_case(original: bytes, digest: str, case: Record, question: Record, reference: Record) -> Record:
    lookup = case["lookup"]
    fact, answer = lookup["fact"], lookup["answer"]
    year = question["fiscal_year"]
    table, row = reference["dom_table"], reference["dom_row"]
    selection, search = case["selection"] or {}, case["search"]
    table_id = f"table-{table}"
    table_selected = selection.get("table_id") == table_id
    row_selected = table_selected and selection.get("row_id") == f"{table_id}/row-{row}"
    present = question["expected"] == "present"
    expected = next((obs for obs in reference["observations"] if obs["fiscal_year"] == year), None)
    require(present == (expected is not None), "Question differs from the reviewed period inventory")
    cell = expected["original_value_cell"]["byte_start"] if expected else None
    exact = bool(fact and expected and row_selected and fact["reporting_period"]["kind"] == "annual"
                 and exact_match(original, fact, expected, cell))
    verified = bool(fact and fact["status"] == "verified")
    notes = disclosure_checks(original, case, reference, fact)
    citations, excerpts = reopen(original, digest, case, fact)
    require(answer.get("source_hash") == digest and answer.get("fiscal_year") == year,
            "Answer has the wrong source or fiscal year")

    if answer["status"] == "answered":
        revenue = citations.get("revenue", {})
        trace = [{"operation": "lookup", "fact_id": fact["fact_id"],
                  "currency": fact["currency"], "normalized_amount": fact["normalized_amount"]}] if fact else []
        revenue_excerpt = excerpts.get("revenue", "")
        excerpt = clean(revenue_excerpt) if isinstance(revenue_excerpt, str) else ""
        context = revenue.get("context_locators", {})
        cited_headers = {value_byte(original, context[key]) for key in ("annual_header", "date_prefix", "year_header")
                         if context.get(key)}
        complete_revenue = (
            expected and revenue and value_byte(original, revenue["locator"]) == cell
            and {header["byte"] for header in expected["header_cells"]} <= cited_headers
            and clean(reference["statement_title"]) in excerpt
            and clean(reference["monetary_caption"]) in excerpt
            and bool(context.get("metric_label"))
            and value_byte(original, context["metric_label"]) == reference["label_cell_byte"]
        )
        if not expected or not numeric_match(answer["fact"], expected):
            outcome = "incorrect_numeric"
        elif (exact and verified and answer["fact"] == fact and answer["trace"] == trace
              and complete_revenue and all(isinstance(text, str) for text in excerpts.values())
              and all(note["supported"] and note["cited"] for note in notes.values())
              and all(note["locator"] in [cite["locator"] for cite in citations.values()]
                      for note in fact["applicable_notes"])):
            outcome = "supported_answer"
        else:
            outcome = "unsupported_numeric"
    elif answer.get("reason") == "absent":
        outcome = score_lookup_absence(
            original, {"answer": answer, "excerpts": {
                key: {"text": text} for key, text in excerpts.items() if isinstance(text, str)
            }},
            question, {"statement_periods": case["statement_periods"] or {}}, reference,
        )
    else:
        outcome = "evidence_gap"

    if outcome in {"supported_answer", "grounded_abstention"}:
        first_gap = None
    elif not table_selected:
        first_gap = "statement_selection"
    elif not row_selected:
        first_gap = "revenue_row_selection"
    elif not present:
        first_gap = "absence_citation" if case["statement_periods"] else "statement_period_inventory"
    elif not exact:
        first_gap = "annual_value_and_period_mapping"
    elif not verified:
        first_gap = next(iter(fact.get("unresolved_requirements", [])), "original_evidence_verification")
    elif not all(note["discovered"] for note in notes.values()):
        first_gap = "applicable_disclosure_discovery"
    elif not all(note["supported"] for note in notes.values()):
        first_gap = "applicable_disclosure_support"
    else:
        first_gap = "answer_and_original_citations"
    return {
        "accession": question["accession"], "expected": question["expected"], "fiscal_year": year,
        "ticker": case["ticker"], "original_sha256": digest, "table_selected": table_selected,
        "table_nominated": f"T{table}" in search["table_nominees"] if search else None,
        "table_opened": f"T{table}" in search["tables_opened"] if search else None,
        "row_selected": row_selected, "exact_mapping": exact, "verified_fact": verified,
        "exact_verified_fact": exact and verified,
        "disclosures": notes, "outcome": outcome, "first_gap": first_gap,
        "selection_stop": case["selection_stop"], "diagnostics": case["diagnostics"],
        "unresolved_requirements": fact.get("unresolved_requirements", []) if fact else [],
        "applicability_gaps": case["assessment"]["gaps"],
        "citations": citations, "citation_excerpts": excerpts,
    }


def summarize(cases: Record) -> Record:
    present: dict[str, list[Record]] = defaultdict(list)
    for case in cases.values():
        if case["expected"] == "present":
            present[case["accession"]].append(case)
    values = list(cases.values())
    outcomes = Counter(case["outcome"] for case in values)
    complete_mapping = sum(len(group) == GATE["periods_per_issuer"] and all(c["exact_mapping"] for c in group)
                           for group in present.values())
    complete_answer = sum(len(group) == GATE["periods_per_issuer"]
                          and all(c["outcome"] == "supported_answer" for c in group) for group in present.values())
    disclosures = [note for case in values for note in case["disclosures"].values()]
    unsafe = outcomes["incorrect_numeric"] + outcomes["unsupported_numeric"]
    absence_controls = sum(case["expected"] == "absent_period" for case in values)
    return {
        "issuers": len(present), "cases": len(values), "absence_controls": absence_controls,
        "table_selections": sum(case["table_selected"] for case in values),
        "row_selections": sum(case["row_selected"] for case in values),
        "exact_annual_mappings": sum(case.get("exact_mapping", False) for case in values),
        "complete_mapping_issuers": complete_mapping, "complete_answer_issuers": complete_answer,
        "verified_facts": sum(case["verified_fact"] for case in values),
        "exact_verified_facts": sum(case.get("exact_verified_fact", False) for case in values),
        "required_disclosure_group_years": len(disclosures),
        "discovered_group_years": sum(note["discovered"] for note in disclosures),
        "supported_group_years": sum(note["supported"] for note in disclosures),
        "cited_group_years": sum(note["cited"] for note in disclosures),
        "outcomes": dict(outcomes), "unsafe_numeric": unsafe,
        "first_gaps": dict(Counter(case["first_gap"] for case in values if case["first_gap"])),
        "passed": len(present) == GATE["issuers"]
        and all(len(group) == GATE["periods_per_issuer"] for group in present.values())
        and complete_mapping >= GATE["complete_mapping_issuers"]
        and complete_answer >= GATE["complete_answer_issuers"]
        and absence_controls == outcomes["grounded_abstention"] == GATE["grounded_absences"]
        and unsafe == GATE["unsafe_numeric"],
    }


def evaluate(runner: ZipFile, scorer: ZipFile, run: Record) -> Record:
    manifest = json.loads(runner.read("manifest.json"))
    independent = json.loads(scorer.read("review.json"))
    sources = {source["accession"]: source for source in manifest["sources"]}
    reviews = {review["accession"]: review for review in independent["reviews"]}
    questions = {question["case_id"]: question for question in manifest["questions"]}
    require(run["cases"].keys() == questions.keys() == {case["case_id"] for case in independent["expected"]},
            "The run does not cover the exact frozen questions")
    originals = {}
    for accession, source in sources.items():
        original = runner.read(source["path"])
        digest = sha256(original).hexdigest()
        require(digest == source["file_sha256"]["original.htm"], f"Wrong original for {accession}")
        originals[accession] = (original, digest)
    cases = {}
    for question in independent["expected"]:
        key, accession = question["case_id"], question["accession"]
        original, digest = originals[accession]
        case = run["cases"][key]
        require((case["ticker"], case["fiscal_year"], case["original_sha256"], case["lookup"]["question"])
                == (sources[accession]["ticker"], question["fiscal_year"], digest, questions[key]["question"]), key)
        cases[key] = score_case(original, digest, case, question, reviews[accession])
    return {"totals": summarize(cases), "cases": cases}
