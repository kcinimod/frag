# Opened annual revenue cohort comparison

Does the evidence-citing statement review reduce statement-scope stops while preserving original revenue cells, issuer fiscal-year links, and safe release behavior?

## Baseline and candidate

The baseline is the retained Intel 4B and RTX 8B no-deadline correctness capture at `build/intel-4b-residency-probe/filings-8fc5c1db` in the runtime checkout. It contains 40 completed questions across 12 opened filings. The historical workflow source is `358604ab63e42f6d7bcf3b486c9d0a626b7b2721`. The retained score SHA-256 is `25fe0a1f49bc5fb403de4840b32991b55fbbb7ac79c4909324403c4e94e81e37`.

The live protocol was approved on December 13, 2026. The candidate changes the filing-scoped statement review as defined in #183. Use reviewed revision `144a1dce47aca322a0610c29beec7e5ebfb60a6b` based on `a7868268db000710f61d75fd17f25973db0f3444`. The run receipt records the candidate revision before starting the model servers.

The baseline returned 40 evidence gaps. It matched 21 exact revenue cells and three exact issuer fiscal-year links. Its first stops were statement scope (17), extraction (20), and disclosure verification (3). It reopened all 186 emitted citations.

## Fixed inputs and runtime

Use the same ordered runner archive, SHA-256 `d571a6ad67652f8e503231514614b02f0dd71908e86dab07647f1185bf6d7ab4`. Keep the independent expected archive with the scorer, SHA-256 `87c6a4e5e604baa6b598ee4ae88cc3184fa35061c124e0f3d91b6f2e7e16a218`. Use the unchanged [frozen scorer](../score_annual_verifier_holdout.py) and its [freeze](../8b-verifier-holdout/freeze.json) from `e9da31eca373f055f7ac323a2c67dab4b7decce0`. The opened comparison validates its own source provenance and uses the scorer's opened qualification mode.

Use Python 3.12.14, zlib 1.3.2, and the pinned llama.cpp Vulkan build `b6500-a7a98e0f`. The freeze records the runtime and DLL hashes. Use both servers concurrently with 8,192 context tokens, four threads, four batch threads, one slot each, and 99 GPU layers. Start each server with the existing 60-second readiness check. Disable the inference request deadline, matching the retained baseline.

| Role | Model file | Device | SHA-256 |
| --- | --- | --- | --- |
| Statement and period | `Qwen3-4B-Instruct-2507-Q4_K_M.gguf` | Intel Vulkan0 | `3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597` |
| Disclosure review | `Qwen3-8B-Q4_K_M.gguf` | NVIDIA RTX Vulkan1 | `d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785` |

Use the default upstream template and the verifier's pinned Jinja template with thinking disabled. Keep temperature 0, seed 42, prompt caching disabled, and the pinned downstream stage budgets. Reuse completed valid upstream responses for identical requests within a filing and keep verifier responses uncached. The candidate statement review uses a 150-token response budget. Retain its exact prompt and schema with each request.

## Scoring and decision

Score both arms with the same independent references and report the first stopping point and outcome for all 40 cases. Track matches for each original value cell and issuer fiscal-year link so that any lost match appears even if another case improves. Report statement, period, and disclosure gains individually. Independently reopen every emitted citation and report any incorrect or unsupported numeric answer or abstention.

Acceptance requires all 40 cases, preservation of the 21 exact revenue cells and three exact issuer fiscal-year links, zero incorrect or unsupported releases, and all citations reopened. Report supported gains and grounded absence controls, including the result of the historical scorer's stricter decision gates. Retain live requests, replies, timing, score, original citation checks, and exact PowerShell commands. Replay with sockets blocked and require identical deterministic case bytes and score.
