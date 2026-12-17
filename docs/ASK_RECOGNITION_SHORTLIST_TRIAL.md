# Model-selected shortlist for annual recognition evidence

Can the local model recover original recognition timing evidence that Ask's
current shortlist misses, while preserving the policies already supported?

## Baseline and changed variable

Replay the annual Ask pipeline at `c01b304` for the frozen filings. Compare
the current recognition shortlist with one selected by the same local
Qwen3-4B-Instruct-2507 Q4_K_M model from a broader set of original notes.
Change the input to the recognition nomination stage. Keep its nomination
and downstream review, original citation checks, reconciliation, filing
selection, remaining discovery roles, and release gates fixed.

The trial scans original narrative around and after the statement in
filing order. Keep whole paragraphs and their source locators. Use original
note and policy container boundaries to divide the scan. Apply no revenue
keyword requirement to the scanned passages. Ask the model for explicit
timing policies and the streams they govern, with a stable original passage
ID for each choice. Send up to 32 distinct nominated passages to the
existing recognition agent. Cap the scan at 12 additional model calls per
filing and report how much original narrative those calls covered.

## Fixed inputs and scoring

- CDW FY2024 and Dollar Tree FY2024 test the two remaining recognition
  gaps. Credit a gain only if the exact original passage establishes
  recognition timing for the residual stream and passes the unchanged
  applicability and citation checks.
- Nike FY2025, Forestar FY2025, and Nucor FY2024 are verified controls.
  Preserve their amounts and operative recognition policies. Record
  whether the same source spans survived.
- The missing-consolidation Forestar control must stay withheld.
- Use archived original filing bytes and frozen non-recognition model
  replies where the requests are identical. Record all changed requests
  and replies and reproduce the run offline. Record the recognition
  outcomes, exact reopened citations, candidate and nomination counts,
  call counts, scan coverage, and elapsed time for each case. Treat an
  unfinished scan as incomplete.

## Decision

Advance to an Ask integration proposal only if at least one unresolved
stream gains a verified original timing policy, all controls pass, and
the bounded scan and offline replay reproduce. Record whether a gain
arose from examining a passage outside the current shortlist. Leave the
serving configuration as it is during this trial.
