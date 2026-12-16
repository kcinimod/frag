# Budget recognition coverage by model tokens

Tracked in [#208](https://github.com/kcinimod/frag/issues/208). [Controlled replay results](../artifacts/phase06/RECOGNITION_COVERAGE_BUDGET_RESULTS.md)

## Controlled replay

Does the current verifier evaluate the policies when the 11,000-character rejection is removed? Use the six preserved HEICO and Jacobs records from #207 as the baseline. Change only whether the recognition coverage call goes past the character gate. Keep the original filings, upstream decisions, prompt construction, model weights, runtime, 8,192-token context, reply limit, and settings fixed. Measure the formatted prompt size before inference. Record every coverage request, reply, token count, verdict, and original citation. Use the existing CAVA partial and complete cases as controls. Passing the character gate establishes eligibility for review. A verified answer still requires every applicable evidence check. Retain the inputs and replies for offline replay.

## Ask behavior

- Use the local review model's effective context size and tokenizer to budget the formatted coverage request and reserve its output allowance. Check both the initial coverage request and independent confirmation. Keep scope and policy evidence together, avoid duplicating sources where practical, and reduce optional context in bounded steps while preserving required evidence and original citation identity.
- If the required evidence and reserved response cannot fit, keep the original observation provisional and report an explicit review-budget stop. A missing tokenizer or unavailable model must leave a separate diagnostic rather than silently submit an oversized request. Keep runtime inference local and reuse the existing coverage, scope, and citation checks.
- Preserve existing recorded replay and verified cache behavior. Recheck eligible saved evidence that stopped under the old coverage limit. Verify the normal Ask path for fresh and preserved originals, valid scope coverage, short/long prompts, no inference when required evidence cannot fit, partial CAVA controls, and byte-stable historical replay where applicable.
