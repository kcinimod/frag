# Discover consolidation disclosures from original filing passages

## Problem

For Nike FY2025, Ask establishes the exact statement observation. Its original
consolidation policy appears beneath an unnumbered heading, so the prior
numbered-or-lettered heading gate excludes it before the model can review it.

## Approved behavior

- In exact provisional annual Ask reviews, present bounded original narrative
  passages and their local context to the model without requiring a heading
  pattern or consolidation wording for eligibility. Use original filing
  position and layout to bound and order the passes. Inline XBRL locations
  may prioritize context, with a positional fallback for untagged passages.
- Let the model identify the consolidation policy and nominate original
  references. Validate the references against the actual pool and reopen the
  original passages. Review applicability and retain existing recognition,
  reconciliation, conflict and other release gates.
- Keep a bounded subsequent pass when the opening evidence is insufficient.
  Record the passes and reasons in the Ask trace. Preserve complete review
  reuse, original citations, legacy receipt handling and historical replay.

## Verification brief

Compare the existing heading-gated path and the new model-led path using
the preserved original Nike and Forestar filings, the same local model and
unchanged release gates. Include the existing synthetic lettered and late
Forestar layouts, plus a control with no supporting original policy. Check
the original reference selected, review and release outcomes, warm reuse,
and exact offline replay. Retain the inputs and results for evaluating layout
coverage without loosening verification.

## Results

The heading-gated baseline withheld Nike FY2025 because it offered no
consolidation passages. With the same preserved original and Qwen3-4B Q4_K_M,
the model selected the unnumbered original paragraph at HTML 8:1640319.
The verifier accepted it and Ask returned USD 46,309,000,000. The warm
lookup reused the completed review. Both the old withheld collection record
and the new verified collection record reproduced from the reviewed store.

Original Forestar and Urban Outfitters retained their verified amounts.
The synthetic lettered Forestar control verified in the opening pass. The
synthetic later control rejected a paragraph about who owns Forestar,
verified the relocated policy at HTML 8:888869 on the later pass, and
returned the original statement amount. The control with the policy
removed withheld the amount. Offline replay reproduced responses,
citations and review outcomes.

The verified inputs, model captures and paired replays are retained under
`build/ask-model-note-discovery-231` in the workspace.
