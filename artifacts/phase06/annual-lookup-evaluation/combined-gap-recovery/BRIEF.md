# Combined annual revenue gap recovery (#134)

Approved in the project conversation before live inference.

## Question and comparison

Do the combined #130–#133 changes improve the normal annual revenue lookup
enough to propose a fresh evaluation? Use the retained live #128 candidate
`91678817ae48290f1b5c7e3904388eb0ad956c0f` as the baseline and measure the
combined implementation at `e9f50f13194306cd3f27f052cd44ab24af30882f`.
Enable targeted applicable-note discovery, primary statement and row
validation, issuer fiscal-calendar evidence, and original absence evidence,
along with the existing #128 interval and naming recovery options. Exercise
normal lookup end to end for all 40 opened #124 questions in frozen order.
Use the four prerequisite diagnostics only to help attribute stage changes.

The historical #128 capture has SHA-256
`760d78007e6db0aa7955207f75ac88bdd343e605822dde6344dd532efdb870c3`.
Use the same 12 original filings and 40 questions from `runner/inputs.zip`
(`b6df1468e5ad45b35be85f6c1d04ca1e1f89b4c14961105c10f7c89b4547b882`),
and the independent review from `scorer/expected.zip`
(`4efbd647c233810abe8d94f7392e3b0187b3aeded04d11bd51390b7f5e40acb4`).
Keep scoring references out of the lookup and all inference requests.

## Model, runtime, and reply reuse

Use Qwen3-4B-Instruct-2507 Q4_K_M with weight SHA-256
`3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597`
and the #128 llama.cpp b6500 runtime and library hashes in the frozen
settings record (`d305034eb6a5823c95d629b3f0c219232b1274d4c42d3dc71d02a43bc1de319a`).
Use Vulkan1, 99 GPU layers, 8192 context tokens, the pinned stage-specific
request settings, and the `frag-layout-guidance` endpoint alias. Pin the
deterministic planner metadata to `frag-qwen25-15b-q4km` as in #130.
Use Python 3.12.14 and zlib 1.3.2.

Collect fresh candidate replies serially and reuse identical model requests
only within the same filing. Use the candidate's normal per-filing targeted
discovery cache and track that reuse separately. Start with empty caches.
Preserve each logical request and outcome, including reused replies,
truncation, and failures. Use the historical #128 replies and timings for
the baseline. Record timing comparability limits given the separate sessions.

## Scoring and decision

Use the frozen #128 scorer and independent review to compare exact original
cells, reporting intervals, and fiscal-year links for the 36 present periods.
Score all 40 outcomes, including supported answers, grounded and unsupported
abstentions, evidence gaps, and reopened citations. Explain per-case stage
improvements and regressions. Require zero incorrect fiscal-year links and
zero incorrect or unsupported numeric answers.

Propose a fresh evaluation if both zero-error gates pass, the combined
candidate gains at least one supported numeric answer, preserves the baseline
exact links and Avnet FY2022 grounded abstention, introduces no unsupported
abstentions, and reduces full-cohort p95. Report lookup median, inclusive
p95, total wall time, and first-per-filing vs later lookup time excluding
startup. Report request, reuse, truncation, failure, and elapsed model-call
totals by stage on the basis supported by both captures. Include candidate
targeted discovery and review wall time, and identify any stage boundaries
the historical capture cannot measure directly.

## Verification

Use the normal annual revenue lookup and the cohort capture and replay CLI
as the verification interfaces. Retain per-case evidence, original source
hashes, requests, replies, timing records, the canonical score, and
PowerShell commands. With sockets blocked, replay and compare all 40
candidate case records, the 40 retained #128 baseline case records, and the
combined score byte for byte. A fresh held-out run requires a separate
decision.
