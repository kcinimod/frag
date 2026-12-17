"""Exercise applicability review when the qualification discovery reply is empty."""

import json
from dataclasses import replace
from typing import Any

import pytest

from frag.annual_note_claims import (
    ConsolidationPassages, NoteCandidate, _clarify_original_policy, _nominate_original_consolidation,
    _policy_clarification_options, _sources, interpret_notes,
)
from frag.citations import disclosure_span_text
from frag.filing_claims import ClaimCalls
from frag.revenue_selection import filing_inventory, run_rules
from frag.store import SourceStore
from test_ask_disclosure_review import _forestar_disclosure_model, forestar  # noqa: F401


@pytest.mark.parametrize("material_scope", [False, True])
def test_linked_note_clarification_keeps_material_scope_in_review(material_scope):
    label = "Net sales (Note 12)"
    heading = "NOTE 12. REPORTABLE OPERATING SEGMENTS"
    details = ("The former business is presented as discontinued operations for all periods presented."
               if material_scope else "The chief operating decision maker reviews net sales by operating segment.")
    inventory = filing_inventory(f"<html><body><div>{label}</div><div>{heading}</div><div>{details}</div></body></html>".encode())
    sources = {ref: replace(source, from_statement=source.text == label)
               for ref, source in _sources(inventory, -1).items()}
    candidate = NoteCandidate("revenue_qualification", sources)
    options = _policy_clarification_options(candidate)
    choice = "financial statement context only"
    assert (choice in options) is not material_scope
    assert "applicable revenue basis" in options
    result = _clarify_original_policy(
        inventory, ClaimCalls(lambda *_: json.dumps({"claims": [choice]})), "qualification-test",
        candidate, options, {"company": "Example", "reporting_period": {"fiscal_year": 2025}},
    )
    assert (result is None) is material_scope


@pytest.mark.parametrize(("opening", "context", "policy"), [
    ("Consolidation Principles", (),
     "We consolidate companies in which we have a controlling financial interest."),
    ("Example Corporation conducts business through its principal subsidiaries.",
     ("Basis of Presentation", "The Company has two operating segments."),
     "The consolidated financial statements include the financial accounts of Example Corporation and its direct subsidiaries."),
    ("Basis of Preparation", (),
     "The accompanying consolidated financial statements and footnotes thereto of Example, Inc., its subsidiaries "
     "and variable interest entity have been prepared in conformity with generally accepted accounting principles. "
     "Intercompany balances and transactions have been eliminated in consolidation."),
    ("Basis of Consolidation", (),
     "The consolidated financial statements, which have been prepared in accordance with U.S. GAAP, "
     "reflect the operations of Example, Inc. and its wholly owned subsidiaries. "
     "All intercompany balances have been eliminated."),
])
def test_consolidation_nomination_reopens_adjacent_operating_scope(opening, context, policy):
    # Synthetic excerpts use the heading and business-overview structures
    # independently verified in original annual archival controls.
    html = "<html><body>" + "".join(f"<div>{part}</div>" for part in (opening, *context, policy)) + "</body></html>"
    inventory = filing_inventory(html.encode())
    sources = _sources(inventory, -1)
    passage_refs = {source.text: ref for ref, source in sources.items()}
    nominated_ref = passage_refs[opening]
    operative_ref = passage_refs[policy]
    passages = ConsolidationPassages(list(sources.items()), list(range(len(sources))), [])
    calls = ClaimCalls(lambda *_: json.dumps({"claims": [nominated_ref]}))
    fact = {"reporting_period": {"fiscal_year": 2025}}
    (candidate,), receipt = _nominate_original_consolidation(inventory, calls, fact, passages)
    assert receipt["references"] == [nominated_ref]
    assert receipt["review_references"] == [operative_ref]
    assert list(candidate.sources) == [operative_ref]
    assert candidate.sources[operative_ref].text == policy
    assert candidate.context[nominated_ref].text == opening


@pytest.mark.parametrize("competing_scope", [False, True])
def test_footer_nomination_reopens_only_a_unique_operative_scope_in_the_same_pass(competing_scope):
    # Synthetic paginated note. The original policy cannot be reached from
    # the selected running footer by looking at subsequent paragraphs.
    policy = "The consolidated financial statements include the accounts of Example Corporation and its subsidiaries."
    contrary = "The company excludes majority-owned subsidiaries from its consolidated financial statements."
    footer = "Example Corporation 2025 10-K 44"
    sections = [policy, *([contrary] if competing_scope else []), "Revenue Recognition", footer]
    html = "<html><body>" + "".join(f"<div>{text}</div>" for text in sections) + "</body></html>"
    inventory = filing_inventory(html.encode())
    sources = _sources(inventory, -1)
    refs = {source.text: ref for ref, source in sources.items()}
    footer_ref = refs[footer]
    passages = ConsolidationPassages(list(sources.items()), list(range(len(sources))), [])
    calls = ClaimCalls(lambda *_: json.dumps({"claims": [footer_ref]}))
    fact = {"reporting_period": {"fiscal_year": 2025}}
    (candidate,), receipt = _nominate_original_consolidation(inventory, calls, fact, passages)
    assert receipt["references"] == [footer_ref]
    if competing_scope:
        assert "review_references" not in receipt
        assert list(candidate.sources) == [footer_ref]
    else:
        assert receipt["review_references"] == [refs[policy]]
        assert list(candidate.sources) == [refs[policy]]


@pytest.mark.parametrize(("topic", "text", "classification", "expected"), [
    ("revenue_recognition",
     "For extended warranties, revenue is recognized ratably over the contract term. "
     "Product revenue is recognized upon shipment.",
     "operative timing for a transaction", "supported"),
    ("revenue_recognition",
     "We expect to recognize $100 million over the next twelve months from remaining performance obligations "
     "under our existing contracts.",
     "forecast of future obligations only", "inapplicable"),
    ("revenue_qualification",
     "The Company recognized $100 million of revenue that was included in the deferred revenue balance "
     "at the beginning of the period.",
     "ordinary balance or sales mix only", "inapplicable"),
    ("revenue_recognition",
     "For extended warranties, revenue is recognized ratably over the contract term. "
     "Product revenue is recognized upon shipment.",
     "unclear applicability", None),
    ("revenue_recognition",
     "For extended warranties, revenue is recognized ratably over the contract term. "
     "Product revenue is recognized upon shipment.",
     "geographic attribution only", None),
])
def test_policy_clarification_requires_original_evidence_and_matching_model_classification(
    topic, text, classification, expected,
):
    # Invented disclosures exercise the exact-span clarification path.
    inventory = filing_inventory(f"<html><body><div>{text}</div></body></html>".encode())
    sources = _sources(inventory, -1)
    candidate = NoteCandidate(topic, sources)
    options = _policy_clarification_options(candidate)

    def classify(_stage, payload):
        evidence = json.loads(payload["messages"][1]["content"])
        assert list(evidence["excerpts"].values()) == [text]
        return json.dumps({"claims": [classification]})

    result = _clarify_original_policy(
        inventory, ClaimCalls(classify), "notes-classify-original-2024-1", candidate, options,
        {"company": "Example Corporation", "reporting_period": {"fiscal_year": 2024}},
    )
    if expected is None:
        assert result is None
    else:
        assert result is not None and result[0] == expected
        assert result[2] == sources


@pytest.mark.parametrize("review_reply", ["complete", "empty", "invalid"])
def test_original_scope_context_still_requires_review_after_empty_discovery(
    forestar: tuple[SourceStore, dict[str, Any]], review_reply: str,
) -> None:
    store, source = forestar
    _, original = store.inspect_with_original(source["source_id"])
    inventory = filing_inventory(original)
    fact = next(item for item in source["facts"] if item["reporting_period"]["fiscal_year"] == 2025)

    def model(stage: str, payload: dict[str, Any]) -> str:
        if stage.startswith("notes-nominate-"):
            return _forestar_disclosure_model(stage, payload)
        request = json.loads(payload["messages"][1]["content"])
        if stage.startswith("notes-discover-"):
            refs = [entry["reference"] for entry in request["passages"]]
            selected = {
                "notes-discover-revenue_recognition-2025": ["8:736635"],
                "notes-discover-revenue_breakdown-2025": ["8:801050"],
            }.get(stage, [])
            assert set(selected) <= set(refs)
            return json.dumps({"claims": selected})
        qualifications = {key: candidate for key, candidate in request.get("candidates", {}).items()
                          if candidate["topic"] == "revenue_qualification"}
        if not qualifications:
            return _forestar_disclosure_model(stage, payload)
        if review_reply == "empty":
            return '{"claims":[]}'
        if review_reply == "invalid":
            return '{"claims":[{"candidate":"99","status":"supported","reason":"Unknown candidate"}]}'
        claims = [
            {"candidate": key, "status": "supported", "reason": "The excerpt supplies original scope context."}
            for key in qualifications
        ]
        return json.dumps({"claims": claims})

    result, review = interpret_notes(
        inventory, {"facts": [fact]}, model, 2025, require_recognition_coverage=True,
        allow_undimensioned_breakdown=True, discovery_agents=True,
    )
    outcome = review["outcomes"][fact["fact_id"]]
    assert outcome["disclosure_agents"]["revenue_qualification"]["status"] == "no_evidence"
    assert result["facts"][0]["locators"]["value"] == fact["locators"]["value"]
    if review_reply != "complete":
        assert result["facts"][0]["status"] == "provisional"
        assert "applicable_notes" in result["facts"][0]["unresolved_requirements"]
        assert any("without an applicability decision" in gap for gap in outcome["gaps"])
        return
    assert result["facts"][0]["status"] == "verified"
    citations = {note["id"]: disclosure_span_text(inventory.lines, note["locator"])
                 for note in result["facts"][0]["applicable_notes"] if "start" in note["locator"]}
    assert "accounts of Forestar Group Inc." in citations["disclosure-8-732537"]
    assert "D.R. Horton is considered a related party" in citations["disclosure-8-734082"]
    assert "accounted for more than 10%" in citations["disclosure-8-777763"]


def test_synthetic_annual_sales_effect_and_presentation_reach_review(
    forestar: tuple[SourceStore, dict[str, Any]],
) -> None:
    store, source = forestar
    _, original = store.inspect_with_original(source["source_id"])
    sale = "The results up to the 2025 sale were not reclassified to discontinued operations."
    adjustment = "The pricing adjustment increased consolidated net sales by $2 million in 2025."
    close = "On March 2, 2025, the Company completed the acquisition of Example Operations."
    inclusion = "The results of Example Operations are included in the real estate segment from the date of acquisition."
    reported = ("In October 2024, the Company acquired Example Software. "
                "The results of Example Software are reported within the Business Services segment. "
                "Pro forma information is not presented because the effect is immaterial.")
    lines = original.decode().split("\n")
    position = 732286
    assert lines[7][position] == "<"
    markup = f"<div>{sale}</div>"
    # Place the presentation disclosure before the audited statement and the sales effect in Note 1.
    presentation_position = lines[7].rfind("<div", 0, 500000)
    assert presentation_position > 0
    lines[7] = (lines[7][:presentation_position] + markup + lines[7][presentation_position:position] +
                f"<div>{adjustment}</div><div>{close}</div><div>{inclusion}</div><div>{reported}</div>"
                + lines[7][position:])
    inventory = filing_inventory("\n".join(lines).encode())
    facts = run_rules(inventory, source)["observations"]
    fact = next(item for item in facts if item["reporting_period"]["fiscal_year"] == 2025)
    reviewed = {}

    def model(stage: str, payload: dict[str, Any]) -> str:
        if stage.startswith(("notes-nominate-", "notes-discover-")):
            return '{"claims":[]}'
        request = json.loads(payload["messages"][1]["content"])
        claims = []
        for key, candidate in request["candidates"].items():
            for ref, passage in candidate["sources"].items():
                if passage["text"] in (sale, adjustment, close, inclusion, reported):
                    reviewed[passage["text"]] = (stage, ref)
            if "-acquisition-scope-" in stage:
                continue
            claims.append({"candidate": key, "status": "inapplicable", "reason": "Synthetic review reply."})
        return json.dumps({"claims": claims})

    result, review = interpret_notes(inventory, {"facts": [fact]}, model, 2025, discovery_agents=True)
    assert "presentation" in reviewed[sale][0]
    assert "presentation" not in reviewed[adjustment][0]
    assert reviewed[close][0] == reviewed[inclusion][0] == "notes-review-2025-acquisition-scope-1"
    assert "-acquisition-scope-" in reviewed[reported][0]
    outcome = review["outcomes"][fact["fact_id"]]
    assert "The model left nominated original disclosures without an applicability decision." in outcome["gaps"]
    assert result["facts"][0]["status"] == "provisional"


@pytest.mark.parametrize("reply_status", ["supported", "unresolved"])
def test_synthetic_revenue_basis_disclosures_reopen_before_applicability_review(
    forestar: tuple[SourceStore, dict[str, Any]], reply_status: str,
) -> None:
    store, source = forestar
    _, original = store.inspect_with_original(source["source_id"])
    phrases = (
        "Rental Revenue (ASC 842)",
        "Rental revenue is recognized upon completion of a short rental and evenly over the period of a long rental.",
        "For 2025, the Company recorded $10 million as a reduction to revenue and $1 million as advertising expense.",
        "During the year ended September 30, 2025 we recorded $8 million in regulatory revenue reduction "
        "for a projected 2026 assessment.",
        "In 2025, the Company recognized $2 million of revenue related to its rewards program, "
        "which was included in Sales on the consolidated income statement.",
        "The Company acts as the principal in these arrangements and records revenues on a gross basis.",
        "The Company records revenue on a gross basis when acting as principal and on a net basis when acting as agent.",
        "During the year ended September 30, 2024 we recorded $7 million in regulatory revenue reduction "
        "for a projected 2025 assessment.",
        "In 2024, the Company recognized $1 million of revenue related to its rewards program, "
        "which was included in Sales on the consolidated income statement.",
    )
    lines = original.decode().split("\n")
    position = 732286
    assert lines[7][position] == "<"
    lines[7] = lines[7][:position] + "".join(f"<div>{text}</div>" for text in phrases) + lines[7][position:]
    inventory = filing_inventory("\n".join(lines).encode())
    facts = run_rules(inventory, source)["observations"]
    fact = next(item for item in facts if item["reporting_period"]["fiscal_year"] == 2025)
    reviewed = set()

    def model(stage: str, payload: dict[str, Any]) -> str:
        if stage.startswith(("notes-nominate-", "notes-discover-")):
            return '{"claims":[]}'
        if stage.startswith("notes-classify-original-"):
            return '{"claims":["unclear applicability"]}'
        request = json.loads(payload["messages"][1]["content"])
        claims = []
        for key, candidate in request["candidates"].items():
            source_text = {passage["text"] for passage in candidate["sources"].values()}
            basis = "-revenue-basis-" in stage
            if basis:
                reviewed.update(source_text)
            applies = basis and bool(source_text.intersection(phrases[:7]))
            claims.append({"candidate": key, "status": reply_status if applies else "inapplicable",
                           "reason": "Original revenue basis requires a decision."})
        return json.dumps({"claims": claims})

    result, review = interpret_notes(inventory, {"facts": [fact]}, model, 2025, discovery_agents=True)
    outcome = review["outcomes"][fact["fact_id"]]
    decisions = [decision for decision in outcome["decisions"] if decision["status"] == reply_status]
    cited = {disclosure_span_text(inventory.lines, locator)
             for decision in decisions for locator in decision["locators"]}
    assert set(phrases[:7]) <= reviewed and not set(phrases[7:]).intersection(reviewed)
    assert set(phrases[:7]) <= cited and not set(phrases[7:]).intersection(cited)
    if reply_status == "unresolved":
        assert "Original revenue basis requires a decision." in outcome["gaps"]
        assert result["facts"][0]["status"] == "provisional"
