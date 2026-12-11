# Bounded disclosure review pilot (#168)

Approved in the project conversation before live inference.

## Question and decision

Can bounded access to original context resolve any of the 19 applicable
disclosure gaps while preserving the verified results? Use the evidence
gate to decide whether the pilot warrants further development.

## Baseline and fixed inputs

- Use the retained #163/#164 run at
  `cb5279e8192489cc0a811a3446e9115ab241527e`. The frozen baseline score
  SHA-256 is `b829697d7750d5e3934501acba88a97c2f6c2957f82b80c6068e0a17b5f35cd6`.
  It has 17 verified numeric answers, four grounded abstentions, 19 gaps,
  and 1,675 reopened citations. [The baseline archive](baseline.zip) holds
  the original case files, timings and score. Its SHA-256 is
  `522528ae309d731f4df11cb7e1f7160b05ed77684f4a33cf8f99f46ee107eca5`.
- Use the same 40 questions, 12 original filings, manifest order, and
  independently frozen scorer. The runner and scorer archives in
  [custody.zip](../custody.zip) have SHA-256
  `b6df1468e5ad45b35be85f6c1d04ca1e1f89b4c14961105c10f7c89b4547b882`
  and `4efbd647c233810abe8d94f7392e3b0187b3aeded04d11bd51390b7f5e40acb4`.
  Check each original against the manifest digest.
- Use the #163/#164 Qwen3-4B-Instruct-2507 Q4_K_M weights, llama.cpp b6500
  runtime, Vulkan and context settings, endpoint alias, and planner metadata.
  Verify the [frozen model settings](../../qwen3-4b-comparison/q4-k-m-run.json.gz)
  and runtime hashes.
- Enable the disclosure graph as the single lookup change. Hold all existing
  model replies fixed, including recorded failures, for the matching case,
  stage and exact request. Send only new graph requests to the pinned local
  model. Reuse identical successful graph replies within a filing and record
  reuse. Keep #165, #166, and #167 out of the candidate.
- Start review from an unresolved nominated disclosure and the verified
  statement observation. Allow up to two read-only context opens per
  nomination and six model calls per observation. Python restricts reads
  to eligible original locators for headings, adjacent paragraphs and
  referenced tables in the selected filing. Review unresolved narrative
  applicability decisions. Keep explicit conflicts and
  missing or invalid decisions unresolved. Apply the existing Python
  observation and answer-release checks.

## Scoring and replay

Use the filing-scoped annual lookup and the existing request-and-reply
ledger as the public verification seam. Cover a reviewed case that resolves
with added context, an unresolved control, a rejected locator and an
exhausted budget. Verify each accepted change against independent original
evidence. Preserve all 17 numeric answers and four grounded abstentions,
reopen every citation, require zero incorrect or unsupported numeric
answers and zero unsupported abstentions, and require at least one
independently supported resolution. Report a missed gate explicitly.

Retain exact requests and replies, requested actions, locators returned,
final decisions, scoring data and commands. Require byte-for-byte replay of
all 40 candidate records and the score with sockets blocked. Report
per-case changes, evidence-open frequency, live and reused calls, and
lookup median and inclusive p95. Timing describes a selective-reuse run.
