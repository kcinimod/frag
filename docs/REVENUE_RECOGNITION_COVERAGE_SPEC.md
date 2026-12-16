# Verify revenue recognition coverage for consolidated revenue

Status — Approved and tracked in [#198](https://github.com/kcinimod/frag/issues/198), with tickets [#199](https://github.com/kcinimod/frag/issues/199), [#200](https://github.com/kcinimod/frag/issues/200), and [#201](https://github.com/kcinimod/frag/issues/201). The [semantic disclosure experiment](../artifacts/phase06/SEMANTIC_DISCLOSURE_BY_TOPIC_RESULTS.md) supplies the regression cases.

## Problem

The model-assisted annual lookup clears the revenue-recognition requirement when any passage on that topic is supported. The CAVA FY2022–FY2024 experiment returned the correct amounts with incomplete notes. For FY2024 the model accepted passages about packaged products and loyalty rewards, while the complete policies for restaurant and digital sales and packaged products were absent from the review. The verifier needs evidence that applies to the whole revenue observation.

The failure was reproduced in the model-assisted lookup replay. The browser's Ask workflow can serve facts from a separate filing extraction and cache path. Validation starts at the failing verifier and must demonstrate the corrected outcome through Ask before release. This follows the existing decision to establish verified facts against original filings and applicable disclosures. [Original evidence decision](adr/0003-verify-unseen-filings-from-original-evidence.md)

## Behavior

- Anchor review to the selected consolidated amount, original filing, reporting interval, and reporting basis. Establish the applicable revenue streams from the original filing. Reuse a checked breakdown when its rows represent the streams the recognition policies cover. A breakdown by a different dimension, such as geography, cannot establish that those are the streams covered by the policies.
- Ask the local reviewer to identify the original passages that establish the streams and link each applicable policy to the streams it covers. A policy can cover the whole consolidated observation when its original wording and surrounding context establish that scope. Use structured outcomes for complete coverage, incomplete coverage, and unresolved scope. Validate every source reference and link against the same filing and observation. Require independent evidence that the identified streams cover the total before accepting per-stream policy coverage. A model's claim of completeness by itself does not clear the requirement.
- Keep a fact provisional if an applicable stream is uncovered, the scope is unresolved, or the original policies conflict. Keep the supported cell, notes, and source references available. Describe the specific gap, such as missing recognition evidence for restaurant and digital revenue, when the filing establishes that stream.
- For a known coverage gap, use one targeted recovery pass under the existing bounded disclosure-review limits. Look up the uncovered stream in the original filing using its source references and surrounding note context. Re-run the coverage check with any recovered evidence. Leave the fact provisional if the gap remains or the model fails. Search and review must work from original filing evidence without stored issuer-specific phrase or business-line lists.

## Acceptance and replay

- Through the model-assisted annual lookup, replay all three CAVA partial-evidence cases from #197. Require a coverage gap and a citable provisional observation. Replay the independently reviewed complete disclosures for the same fiscal years and require the original verified amounts with reopenable policy citations.
- Exercise a filing-wide policy that covers several streams, distinct policies that jointly cover the whole total, and a policy fragment that supports only one stream. Exercise conflicting policies, a wrong period or scope, missing or malformed references, and exhausted recovery. A supported fragment cannot clear an uncovered or unresolved stream. Preserve the existing consolidation and amount reconciliation requirements.
- Use the frozen #197 inputs and a pinned original-evidence baseline. Keep source hashes, upstream amount and reporting period, and independent review fixed. Compare exact coverage evidence, answer status, citation reopening, and calls used for recovery. Keep frozen review annotations on the scoring side. Save deterministic replay commands. Require zero unsupported numeric answers and preservation of independently supported complete-policy controls before release.
- Through Ask, exercise both a newly acquired filing and a saved filing under the new verification contract. A safe cached answer can be reused if its evidence establishes the required scope. Recheck affected older cached facts on demand from their originals. Preserve historical capture replay under the contract version that produced it. Where an observation remains provisional, omit it as a verified growth operand and retain its evidence gap through the existing outcomes.

## Proposed GitHub tickets

### 1. Require source-backed recognition coverage in annual lookup

Introduce the coverage claim and validation at the shared model-assisted applicable-note verification gate. Preserve the existing fact and citation handling. Deliver the CAVA partial and complete replays and the whole-company, multiple-policy, invalid-reference, and unresolved-scope controls. Acceptance is deterministic replay through the same lookup path that emitted the three unsupported amounts.

### 2. Recover missing recognition evidence from the original filing

Depends on ticket 1. Carry the uncovered stream or unresolved source scope into bounded disclosure review. Reopen original note context, validate any new coverage, and retain the gap when the configured bounds are exhausted. Deliver replay records for recovered and unresolved cases.

### 3. Apply the coverage check in Ask and verify cached evidence

Depends on tickets 1 and 2. Trace the paths that produce and reuse verified annual revenue facts in Ask, and apply the checked contract before an affected fact can supply an answer. Version the affected evidence and cache inputs, and verify fresh and saved filing routes. In Ask, incomplete evidence should show a specific recognition gap with the available original citations. Complete evidence should show the verified figure and citations covering its applicable policies. Use the frozen regression results as the release check.
