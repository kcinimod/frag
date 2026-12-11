# Recognition headings and bounded batch recovery

Approved in the project conversation before inference.

Can original heading evidence and one retry for a malformed batch
restore the three Align Technology releases and the two Wingstop
regressions? Run those five cases first. Advance to all 40 if the
frozen scorer marks all five supported. Compare both the latest
full-batch run and the original 19 #168 gaps.

Keep the pinned [full-batch capture](../full-batch-transfer/README.md),
filings, order, scorer, lookup code, evidence boundaries, model
checkpoint, template, and prompts. Reuse retained replies whenever
the exact request is unchanged.

- Supply a detached recognition heading only when it is a visible,
  visually marked heading governing all the recognition paragraphs
  in that candidate. Require the same original numbered note and an
  uninterrupted section at the visually marked heading level. Add
  its original span to the evidence before the model and ordinary
  answer-release checks.
- Validate targeted review batches for one valid claim per candidate
  ID. On a malformed reply, send the original evidence once more,
  requiring exactly the supplied IDs, in order. Keep both replies in
  the ledger. Withhold if the retry fails the same validation.

Audit every newly supported observation, preserve all supported
answers and grounded abstentions, and require zero incorrect or
unsupported answers or abstentions. Retain limits, provenance,
counts, timing, frozen scores, and exact socket-blocked replay.
The two changes are tested together for cohort regression coverage.

The first implementation passed the frozen scorer, but independent
review found that attaching the heading to a future-obligations paragraph
changed its classification from inapplicable to supported. Retest with
heading enrichment limited to candidates that contain an explicit
recognition trigger inside a numbered note. Preserve the earlier
captures to document why the stricter scope check was introduced.
