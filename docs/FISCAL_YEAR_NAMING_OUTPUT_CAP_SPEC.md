# Give fiscal-year naming nominations more room to finish

Tracked in [#209](https://github.com/kcinimod/frag/issues/209).

Jacobs' recorded `period-names-3` response ended at 200 output tokens with incomplete JSON. Increase the active Ask fiscal-year naming nomination allowance to 256 output tokens. Keep other stages' allowances and the checks that tie a fiscal-year name to its original reporting interval. Preserve the original request and its 200-token allowance in historical replay.

Verify that the active annual naming call sends the larger allowance, other calls retain their settings, and the existing safeguards reject incomplete or unsupported naming claims. This change addresses the output ceiling. The Jacobs discontinued-operations applicability decisions are a separate evidence check.

For a focused replay, use the archived Jacobs `period-names-3` input, #208 local model settings, and the recorded 200-token reply as baseline. Change only `max_tokens` to 256 in the live request. Record the finish reason, JSON validity, and number of proposed references. This checks whether the modest increase finishes this response. It does not measure disclosure correctness.

The pinned replay used 2,122 input tokens in both runs. The 200-token response stopped mid-JSON. The 256-token trial finished in 204 tokens and returned seven nominations. All seven failed the original fiscal-year naming evidence check. They cited stock-plan years rather than issuer reporting-period labels. The result confirms that the higher allowance fixes the observed truncation and that the original-evidence check remains necessary. [Prior replay and remaining Jacobs disclosure gaps](../artifacts/phase06/RECOGNITION_COVERAGE_BUDGET_RESULTS.md)
