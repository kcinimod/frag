# Verify original comparative periods and segment reconciliations in Ask

## Problem

FIGS's annual operations statement presents a prior revenue amount and its
exact calendar-year dates, but Ask cannot establish the comparative fiscal
year. Camping World reports two segment amounts, their subtotal, a signed
intersegment elimination, and a consolidated total that tie exactly. Ask
locates the table but cannot verify its combination of dimensions and signed
amounts. Both failures occur before the final comparison decision.

## Solution

Use the existing calendar-year inference for an original comparative once
the statement columns, tagged durations, cover-year anchor, issuer, and
absence of conflicting names satisfy its guards. Preserve citable amounts,
periods, monetary units, scope, and applicable notes for each observation.

Verify an original segment subtotal and explicit intersegment elimination
against the reported consolidated total. Reopen the source rows and verify
their issuer, dates, currency, scale, sign, and XBRL dimensions. Check both
reconciliation steps independently. Keep segment arithmetic separate from
recognition coverage. Nominate the operative consolidation statement and
classify a schedule of unsatisfied obligations as a forecast when the
excerpt supplies only expected dates and lacks an operative policy.

## User stories

1. As an Ask user, I want FIGS FY2023 and FY2024 growth to use two
   observations from the FY2024 filing so I can check one reporting basis.
2. As an Ask user, I want Camping World's annual and growth answers to cite
   its operative consolidation statement and the segment reconciliation.
3. As an Ask user, I want an answer to preserve real coverage gaps and
   abstain when statements or reconciling items disagree.
4. As a reviewer, I want the original citations and saved Ask answers to
   reopen after offline replay.

## Testing decisions

- Exercise the normal Ask endpoint with the original FIGS, Camping World,
  and Stabilis inputs from #256. FIGS should return 1.82% from $545,646,000
  and $555,558,000. Camping World FY2024 should support $6,099,974,000, and
  the compatible pair should support −2.03% from $6,226,547,000 and
  $6,099,974,000 when all original disclosures qualify. Both growth inputs
  must come from the FY2024 filing. Keep any genuine remaining gap explicit.
- Reject fiscal naming conflicts, non-calendar intervals, mismatched period
  or issuer, wrong or untagged signs, missing/duplicate segment members,
  wrong subtotals or totals, and eliminated revenue shown as an independent
  stream. Keep the synthetic missing-consolidation control and Stabilis
  residual Other provisional behavior. Reopen citations, replay offline,
  and compare against the 64 archived case outcomes.

## Scope

Use the existing local reviewer, Ask UI and trace. Keep calculation,
recognition coverage, and the recovery budget under their existing
contracts. The diagnostics and baseline are recorded in [#257](https://github.com/kcinimod/frag/issues/257).
