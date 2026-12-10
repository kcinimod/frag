"""Record dispositions for the 32 evidence gaps in the passing #141 repeat."""


def case_evidence(record, score):
    case = record["case"]
    lookup = case["lookup"]
    answer = lookup["answer"]
    fact = lookup["fact"] or {}
    notes = case["notes_interpretation"] or {}
    stages = record["stages"]
    return {
        "outcome": score["outcome"],
        "first_stopping_point": score["stage"],
        "monetary_review_attempted": any(stage.startswith("money-") for stage in stages),
        "original_fact_recovered": bool(fact),
        "applicable_notes_reached": bool(notes),
        "statement_period_inventory": case["statement_periods"],
        "answer_message": answer.get("message"),
        "unresolved_requirements": fact.get("unresolved_requirements", []),
        "applicable_notes_gap": fact.get("applicable_notes_gap"),
        "diagnostics": case["diagnostics"],
        "observations": score["observations"],
        "reviewed_fiscal_naming_cited": score["reviewed_fiscal_naming_cited"],
        "required_disclosure_citations": score["required_disclosure_citations"],
        "filing_sha256": case["original_sha256"],
        "original_citations": answer["citations"],
    }


def frozen_evidence(score):
    evidence = {field for field in ("exact_cell", "exact_interval", "exact_fiscal_year") if score[field]}
    evidence.update(f"disclosure:{group}" for group, credited in score["required_disclosure_citations"].items()
                    if credited)
    outcome = score["outcome"]
    if outcome in {"supported_answer", "grounded_abstention"}:
        evidence.add(outcome)
    return evidence


def followup_report(output, before, after, *, records, order):
    from annual_lookup_measurement import require

    dispositions = {}
    for question, _ in order:
        key = question["case_id"]
        if before[key]["outcome"] != "evidence_gap":
            continue
        baseline = frozen_evidence(before[key])
        candidate = frozen_evidence(after[key])
        dispositions[key] = {
            "question": question,
            "gains": sorted(candidate - baseline),
            "losses": sorted(baseline - candidate),
            "baseline": case_evidence(records(output / "baseline" / f"{key}.json.gz"), before[key]),
            "candidate": case_evidence(records(output / "candidate" / f"{key}.json.gz"), after[key]),
        }
    require(len(dispositions) == 32, "The passing #141 repeat must contribute exactly 32 evidence-gap cases.")
    return {
        "dispositions": dispositions,
        "frozen_evidence_gains": {key: case["gains"] for key, case in dispositions.items() if case["gains"]},
        "run_order": [question["case_id"] for question, _ in order],
    }
