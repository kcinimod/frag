# Reconcile annual revenue breakdowns with undimensioned component tags

## Problem

Forestar's FY2025 Note 4 presents the complete revenue breakdown in the same annual column as its total. Its tagged components are undimensioned, so the current dimension-based verifier withholds an otherwise supported observation.

## Approved behavior

- On the exact provisional annual Ask path, allow an undimensioned original revenue table to qualify when the local model confirms that its given rows form a complete, non-overlapping breakdown of reported consolidated revenue. Model judgment establishes applicability.
- Verify each original selected-column component mechanically. Require unique labels and distinct tagged concepts, trustworthy original locators, and matching issuer, annual interval, currency and scale. Accept an original dash as zero only when the tag explicitly encodes zero. Withhold for extra unexplained component rows, subtotal duplication, inconsistent tags, or a mismatch.
- Require the component sum to match the original note total exactly, and independently tie that total to the statement. Preserve dimension-based verification, recognition coverage and other release checks, original citations, complete-review reuse and recorded replay.

## Acceptance

- Verify the normal Ask flow with Forestar's preserved FY2025 10-K, expecting USD 1,662,400,000 and original Note 4 evidence. Capture the normal local-model result, warm behavior and offline replay.
- Add controls for a wrong-year component, an untagged dash and a duplicate subtotal, plus failure to establish complete scope. Exercise the dimension-based route and historical replay checks.

This follows [the model-led consolidation review](https://github.com/kcinimod/frag/issues/224).
