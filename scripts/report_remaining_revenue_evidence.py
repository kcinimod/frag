"""Record dispositions for the 32 evidence gaps in the passing #141 repeat."""


def case_evidence(record, score):
    case = record["case"]
    lookup = case["lookup"]
    answer = lookup["answer"]
    fact = lookup["fact"] or {}
    notes = case["notes_interpretation"] or {}
    period = case["period_interpretation"] or {}
    stages = record["stages"]
    return {
        "outcome": score["outcome"],
        "first_stopping_point": score["stage"],
        "monetary_review_attempted": any(stage.startswith("money-") for stage in stages),
        "original_fact_recovered": bool(fact),
        "original_fact_locators": fact.get("locators"),
        "applicable_notes_reached": bool(notes),
        "statement_period_inventory": case["statement_periods"],
        "answer_message": answer.get("message"),
        "unresolved_requirements": fact.get("unresolved_requirements"),
        "applicable_notes_gap": fact.get("applicable_notes_gap"),
        "diagnostics": case["diagnostics"],
        "selection_stop": case["selection_stop"],
        "observations": score["observations"],
        "rejected_interval_nominations": period.get("rejected_interval_nominations"),
        "rejected_naming_nominations": period.get("rejected_naming_nominations"),
        "reviewed_fiscal_naming_cited": score["reviewed_fiscal_naming_cited"],
        "required_disclosure_citations": score["required_disclosure_citations"],
        "discovery_candidates": notes.get("discovery", {}).get("locators"),
        "disclosure_review": notes.get("outcomes"),
        "filing_sha256": case["original_sha256"],
        "original_citations": answer["citations"],
    }


def frozen_evidence(score):
    evidence = {field for field in ("exact_cell", "exact_interval", "exact_fiscal_year") if score[field]}
    for observation in score["observations"]:
        year = observation["expected_fiscal_year"]
        evidence.add(f"exact_cell:{year}")
        if observation["exact_interval"]:
            evidence.add(f"exact_interval:{year}")
            if observation["assigned_fiscal_year"] == year:
                evidence.add(f"exact_fiscal_year:{year}")
    evidence.update(f"disclosure:{group}" for group, credited in score["required_disclosure_citations"].items()
                    if credited)
    outcome = score["outcome"]
    if outcome in {"supported_answer", "grounded_abstention"}:
        evidence.add(outcome)
    return evidence


def followup_report(output, before, after, *, records, order, expected_gaps=32):
    from annual_lookup_measurement import require

    dispositions = {}
    for question, _ in order:
        key = question["case_id"]
        if before[key]["outcome"] != "evidence_gap":
            continue
        baseline = frozen_evidence(before[key])
        candidate = frozen_evidence(after[key])
        old = case_evidence(records(output / "baseline" / f"{key}.json.gz"), before[key])
        new = case_evidence(records(output / "candidate" / f"{key}.json.gz"), after[key])
        dispositions[key] = {
            "question": question,
            "gains": sorted(candidate - baseline),
            "losses": sorted(baseline - candidate),
            "original_fact_recovered_change": old["original_fact_recovered"] != new["original_fact_recovered"],
            "baseline": old,
            "candidate": new,
        }
    require(len(dispositions) == expected_gaps,
            f"The passing baseline must contribute exactly {expected_gaps} evidence-gap cases.")
    return {
        "dispositions": dispositions,
        "frozen_evidence_gains": {key: case["gains"] for key, case in dispositions.items() if case["gains"]},
        "run_order": [question["case_id"] for question, _ in order],
    }
