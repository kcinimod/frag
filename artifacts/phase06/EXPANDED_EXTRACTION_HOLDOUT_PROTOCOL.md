# Expanded revenue extraction holdout protocol

Issue #68 compares the #66 baseline at `3f02b8d72f9c141f5cfdd5d063712777dbdf0066`
with the #67 candidate at `a7a301627ca1cd25649fa9ca60a44da69f176e48`.
Before release, record both source trees, the committed evaluation code,
this protocol, the dependency lock, and the #65 custody receipt and seals.
Verify the sealed archives, original references, and issuer-family, CIK,
accession, and original-hash disjointness using the #65 custody verifier.

Load the archived production code for each revision in a fresh Python
process with sockets blocked. Give both processes the same sealed runner
archive. Workers receive only runner metadata, originals, and questions.
The scorer uses the independent references after both worker runs.

Run the standalone rules selector on each original without reviewed
locators. Score the selected statement and row and then each expected
annual observation. Exact extraction requires the reviewed fiscal year,
start, end, original value-cell position, raw amount, normalized decimal
amount, currency, scale, and scope. Score verification separately.

Run the filing workflow's original inspection, lookup, and citation
functions on the same questions. Also pass the standalone inspector's
evidence through those lookup and citation functions. Supply a
deterministic lookup plan using only the verified evidence offered by the
workflow. Both revisions use the same plan adapter. This measures the
filing-to-answer path under a fixed planner and requires no model server.

An answer is supported when the verified amount matches the review, its
revenue citation points to the reviewed cell, and its citations open
against the original. A numeric answer for an absent period, or one with
the wrong amount, reporting period, currency, or scope, is incorrect.
Track correct numeric answers with unsupported evidence separately. An
absent-period control passes when the standalone path withholds the
amount, establishes the complete reviewed period inventory on the reviewed
row, and opens the original statement-period citation. Track other
withholding as an evidence gap or an unsupported absence claim.

The checkpoint requires all reviewed annual observations to be exact for
at least 11 of 12 issuers, all four standalone absent-period controls to
pass, and zero incorrect numeric answers in either candidate lookup path.
Repeat the full run offline and compare the raw result and score byte for
byte. Publish the available results and replay evidence regardless of the
checkpoint. A pass allows maintainers to consider browser and CLI
integration in a later issue.
