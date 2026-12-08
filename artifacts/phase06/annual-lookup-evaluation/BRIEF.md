# Issuer-disjoint annual revenue lookup evaluation

Approved brief for [issue #124](https://github.com/kcinimod/frag/issues/124) under [spec #118](https://github.com/kcinimod/frag/issues/118). The user approved the brief and thresholds before collection. The evaluation run freeze is pending.

## Question and comparison

Does model-led filing interpretation improve supported annual revenue lookup on new issuers while preserving exact fiscal-year links, exact original cells, and grounded abstentions? Record the cost in local model requests and elapsed time. The decision is whether to propose adoption under #118.

- **Baseline.** Pin the existing question-driven lookup at `029bbff17bf19d24509a2e04b2c0b4a292d42257`, the revision recorded in the [language inventory](../ANNUAL_REVENUE_LANGUAGE_INVENTORY.md). Run its `artifacts/phase06/live_revenue_lookup.py` model path on the new originals. The opened #119 score serves as a regression reference.
- **Candidate.** Start the inventory audit at `472e4c05801294ace788160438a434348e7af980`. Exercise `scripts/lookup_model_periods.py` with statement, monetary and note interpretation enabled, using the regular annual lookup answer entry point. Freeze the final Git revision and runner after the audit, ahead of cohort release.
- **Fixed inputs.** Give each arm the same original bytes, metadata, question text and order. Pin Qwen3-4B-Instruct-2507 Q4_K_M and the runtime from the existing Q4_K_M capture, including its local inference configuration. Freeze each arm's stage-specific prompts, decoding parameters, timeouts and failure handling. Run sequentially on the same machine. Capture startup separately from lookup latency.

## Cohort and custody

Reuse the [fresh lookup custody protocol](../FRESH_LIVE_LOOKUP_PROTOCOL.md) with the [primary and reserve order](order.json). Freeze the order and eligibility rules before collecting originals. Use the first original Form 10-K filed in calendar 2025 for each eligible domestic USD issuer. Require three visible annual consolidated revenue observations corroborated by accession-specific SEC Company Facts. Stop at 12 eligible issuer families. Ask for each of their three displayed fiscal years, plus the immediately preceding fiscal year for the first four filings. Independently review calendar-year, noncalendar and 52/53-week coverage, original header and caption variants, and material disclosures. Keep the exclusion log and withhold cohort release if the reserves cannot supply the required coverage.

Check current and former names, known family relationships, CIKs, accessions and source SHA-256 against previous cohort and development inventories through #123. An independent reviewer records the physical cell, dated interval, issuer's fiscal-year label, currency, scale, scope and required disclosure spans for each observation. For an absent year, retain the complete original statement period inventory. Seal the runner inputs and scorer reference independently. Freeze the code, model settings, scorer and scoring rules before opening the runner archive for measurement. The runner receives originals, metadata and questions. The scorer receives the independent reference after capture.

## Scoring and adoption gates

- Score exact original cells using the original hash and physical table, row and cell. Score accepted fiscal-year assignments against the original dates and fiscal-year names even when no numeric answer was returned. Record unresolved links separately from incorrect ones.
- Count supported numeric answers only when amount, year, interval, unit, scope and relevant reopened citations meet the independent reference. A grounded abstention gives a supported reason and required citations and retains any companion observations specified by the reference. A generic evidence gap records a coverage miss. Count any incorrect or insufficiently supported amount returned as an answer against the numeric gate.
- Report per-case evidence, citation coverage and failures, model call counts and latency for both arms. Include total and per-question elapsed time and p50 and p95. Keep raw timings in a separate capture record so replay does not depend on wall time. Record fixed-evidence diagnostics and authored controls alongside their own scores.
- Require zero incorrect fiscal-year links, zero incorrect or unsupported numeric answers, and a complete migration audit. Preserve every baseline exact cell and fiscal-year mapping, supported answer and grounded abstention. Require at least one additional supported answer or grounded abstention. Report changes in coverage and latency for the adoption review. Latency has no proposed pass threshold.
- Retain both arms' requests, replies, failures and canonical results, plus the original archives, independent reference, scoring output and exact commands. Replay both arms with sockets blocked and require canonical result and score equality before recommending adoption.
