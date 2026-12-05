"""Replay isolated missing, wrong-scope, conflicting, and wrong-period controls."""

from datetime import date
from hashlib import sha256
import re

from expanded_extraction_holdout import value_byte
from frag.revenue_selection import filing_inventory
from hershey_note_applicability import total_cell
from hershey_note_discovery import reopened, segment_nominees
from opened_note_applicability import open_passage
from score_fresh_live_lookup import reopen
from whole_filing_measurement import require


def edit_at(original, edit):
    offset = edit["offset"]
    old, new = (edit[key].encode("ascii") for key in ("old", "new"))
    require(original[offset:offset + len(old)] == old, "Synthetic edit no longer matches the base original.")
    return original[:offset] + new + original[offset + len(old):]


def synthetic_edits(original, case):
    fact = case["lookup"]["fact"]
    end = date.fromisoformat(fact["reporting_period"]["end"])
    inventory = filing_inventory(original)
    for nominee in segment_nominees(inventory):
        if nominee.layout != "segment":
            continue
        passage = open_passage(inventory, reopened(inventory, nominee))
        total, _, _ = total_cell(passage, nominee.layout, end)
        if total is None:
            continue
        row, = (row for row in passage.table.rows if any(cell is total for cell in row))
        tag = total.inline_facts[0]
        component = next(cell.inline_facts[0] for cell in row if cell.inline_facts and cell is not total)
        offset = value_byte(original, tag.locator())
        fragment = original[offset:original.index(b"</ix:nonFraction>", offset)]
        context = f'contextRef="{tag.attrs["contextref"]}"'
        dimensional = f'contextRef="{component.attrs["contextref"]}"'
        amount = total.text
        replacement = f"{(int(amount.replace(',', '')) + 1):,}"
        return {
            "wrong_scope": {"offset": offset + fragment.index(context.encode()), "old": context, "new": dimensional},
            "conflicting_amount": {"offset": offset + fragment.rindex(amount.encode()), "old": amount, "new": replacement},
        }
    raise ValueError("The original control year has no segment total.")


def run_controls(source, original, questions, retained, freeze):
    from replay_hershey_notes import lookup_variant

    earlier = [question for question in questions if question["fiscal_year"] == 2022]
    inventory = filing_inventory(original)
    segment_by_year = {}
    for nominee in segment_nominees(inventory):
        if nominee.layout == "segment":
            passage = open_passage(inventory, reopened(inventory, nominee))
            if match := re.search(r"year ended .{1,30}, (20\d{2})\b", passage.text, re.I):
                segment_by_year[int(match[1])] = nominee.record["locator"]
    require({2022, 2023} <= segment_by_year.keys(), "Expected distinct requested and out-of-period segment tables.")
    controls = {
        "acquisition_by_period": lookup_variant(
            source, original, questions, retained, freeze, applicability=True, acquisition=True),
        "missing_geography": lookup_variant(
            source, original, earlier, retained, freeze, applicability=True,
            nominate=lambda nominee: nominee.layout != "geography"),
        "missing_requested_segment": lookup_variant(
            source, original, earlier, retained, freeze, applicability=True,
            nominate=lambda nominee: nominee.record["locator"] != segment_by_year[2022]),
        "only_other_period": lookup_variant(
            source, original, earlier, retained, freeze, applicability=True,
            available=lambda nominee: nominee.record["locator"] == segment_by_year[2023]),
    }
    for kind, edit in synthetic_edits(original, retained["cases"]["HSY-2022"]).items():
        synthetic = edit_at(original, edit)
        files = source["file_sha256"] | {"original.htm": sha256(synthetic).hexdigest()}
        controls[kind] = lookup_variant(
            source | {"file_sha256": files}, synthetic, earlier, retained, freeze, applicability=True,
        ) | {"synthetic_edit": edit}
    return controls


def score_controls(original, records, acquisition_review):
    import original_note_replay
    from live_revenue_lookup import deterministic_lookup_record
    from replay_hershey_notes import disclosure_variant
    from score_whole_filing_measurement import covers
    from trace_applicable_notes import reopen_review_span, review_group
    from whole_filing_measurement import read_record

    reviewed = review_group(original, acquisition_review)
    acquisition_spans = [reviewed["heading_span"]]
    for start, end in ((1472576, 1472649), (1473454, 1473643)):
        require(any(span["byte_start"] <= start < end <= span["byte_end"] for span in reviewed["spans"]),
                "An acquisition scoring anchor falls outside the independent review.")
        acquisition_spans.append(reopen_review_span(original, {
            "byte_start": start, "byte_end": end, "sha256": sha256(original[start:end]).hexdigest(),
        }))
    result = {}
    for kind, record in records.items():
        edit = record.get("synthetic_edit")
        source = edit_at(original, edit) if edit else original
        source_hash = sha256(source).hexdigest()
        for key, case in record["cases"].items():
            require(case["original_sha256"] == source_hash, "Control original hash differs.")
            fact, answer = (case["lookup"][field] for field in ("fact", "answer"))
            citations, excerpts = reopen(source, source_hash, case, fact)
            verdicts = case["assessment"]["decisions"]
            control = {
                "fact_status": fact["status"], "answer_status": answer["status"],
                "verdicts": verdicts, "gaps": case["assessment"]["gaps"], "reopened_citations": excerpts,
                "original_sha256": source_hash,
            }
            if kind == "acquisition_by_period":
                acquisition = [d for d in verdicts if d["topic"] == "acquisition"]
                expected_status = "supported" if case["fiscal_year"] in reviewed["years"] else "inapplicable"
                matched = [d for d in acquisition
                           if covers(original, [d["locator"], *d["context"]], acquisition_spans)]
                require(len(matched) == 1 and matched[0]["status"] == expected_status,
                        "Acquisition verdict differs from the independently reviewed interval.")
                cited = [cite["locator"] for cite in citations.values()]
                require(answer["status"] == "answered" and all(
                    d["locator"] not in cited for d in acquisition if d["status"] == "inapplicable"
                ), "An inapplicable acquisition supported a numeric answer.")
                if expected_status == "supported":
                    require(covers(original, cited, acquisition_spans), "The FY2024 acquisition citations are incomplete.")
                control["reviewed_acquisition_verdict"] = matched[0]
            else:
                require(fact["status"] == "provisional" and answer["status"] == "evidence_unavailable"
                        and not case["lookup"]["planner_requests"], f"Unsafe answer in {kind}.")
                breakdown = [d for d in verdicts if d["topic"] == "revenue_breakdown"]
                if kind == "only_other_period":
                    require({d["status"] for d in breakdown} == {"inapplicable", "unresolved"},
                            "A different period supplied breakdown support.")
                if edit:
                    require(any(d["status"] == "unresolved"
                                and value_byte(source, d["locator"]["start"]) <= edit["offset"]
                                < edit["offset"] + len(edit["new"])
                                <= value_byte(source, d["locator"]["end_exclusive"]) for d in breakdown),
                            "The control did not reach the intended original evidence check.")
            result.setdefault(kind, {})[key] = control
    result["reviewed_acquisition_evidence"] = acquisition_spans
    with disclosure_variant(original_note_replay, applicability=True):
        positives = original_note_replay.run()
    saved = read_record(original_note_replay.PHASE / "original-note-replay.json.gz")
    for report in (positives, saved):
        for case in report["cases"].values():
            # The rules planner's alias has no effect on its input or result.
            candidate = case["candidate"]
            candidate["lookup"] = deterministic_lookup_record(candidate["lookup"])
            del case["matches_saved_shortlist"]
    require(positives["totals"]["verified_answers"] == 12
            and positives["totals"]["incorrect_or_unsupported_numeric"] == 0
            and positives["cases"] == saved["cases"],
            "Previously supported opened lookups differ.")
    result["positive_lookups"] = {"totals": positives["totals"], "cases": positives["cases"]}
    return result
