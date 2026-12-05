# Standalone disclosure recovery across the opened cohort

The project owner approved the two variants before execution. See [#115](https://github.com/kcinimod/frag/issues/115) and the [#112 spec](https://github.com/kcinimod/frag/issues/112).

## Question and baseline

Can discovery and applicability rules expressed in terms of original filing evidence recover additional annual consolidated revenue lookups? Use #110 as the historical baseline and the #114 applicability variant as the preservation baseline. The #113 trace identifies ten remaining cases, Gilead FY2022–FY2024, Hershey FY2024, Intuitive Surgical FY2022–FY2024, and KLA FY2023–FY2025. Treat them as opened development cases. [Trace](../applicable-note-gap-trace/README.md) · [Hershey pilot](../hershey-note-recovery/README.md)

## Variants

1. Extend discovery using original note headings, accounting policy passages, acquisition dates and reporting terms, and captions and row labels for revenue disaggregation and hedge effects. Cover consolidation and recognition, dated acquisitions and business combinations, and annual segment, geographic, and revenue hedge tables. Keep the #114 and original applicability rules active, including the acquisition check established in the #114 control, and record what opens and what still needs support.
2. Hold the original passages and discovery candidates fixed. Test original annual column and consolidated total reconciliation for disaggregation, annual reclassification into a consolidated revenue line for hedges, and fiscal interval and consolidated reporting basis for policy and acquisition disclosures. Preserve the original checks for issuer, reporting interval, currency, scale, and scope wherever the evidence is numeric. An acquisition date alone earns no support without original terms connecting it to consolidated reporting. If the evidence leaves any required qualification unresolved, retain the provisional observation and record the gap.

Candidate rules use filing text and structure. The lookup worker receives the frozen #109 runner archive, #110 recorded requests and replies, and unchanged selected row, annual mapping, statement checks, and lookup rules. Use the independent review, expected values, and reviewed byte spans only in the scorer. Exercise the variants through standalone lookup and original citation reopening, the acceptance boundary already specified in #112.

## Scoring and replay

- Use the same independent group-year scorer for the preservation baseline and both variants. Require the right topic, issuer, interval, and consolidated scope, and reopen the original statement and each required note citation. Record discovery, applicability, verification, and citation gaps for each of the ten cases.
- Exercise isolated missing, conflicting, out-of-period, and wrong-scope disclosure evidence. Confirm unresolved material evidence prevents a numeric answer and an out-of-period passage supplies no support for the requested year.
- Preserve the 24 exact mappings, Lam Research FY2022 grounded absence, and both #114 Hershey answers on the 40-question replay. Exercise all 12 #100 positive controls with the final variant active. Require zero incorrect or unsupported numeric answers.
- Retain case outcomes, reopened excerpts, SHA-256 hashes, and exact replay commands. Reproduce canonical outputs byte for byte with Python sockets blocked.

## Decision

Publish the measured outcome and remaining gaps even if recovery fails. An additional fully cited answer with no preservation or safety regression supports consideration of a separate fresh issuer-disjoint evaluation. Production adoption, UI changes, and growth are outside the experiment.
