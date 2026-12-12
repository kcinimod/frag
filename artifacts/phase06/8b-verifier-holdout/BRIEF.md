# Fresh SEC annual revenue verifier comparison

Proposed brief for [#179](https://github.com/kcinimod/frag/issues/179), [#180](https://github.com/kcinimod/frag/issues/180), and [#181](https://github.com/kcinimod/frag/issues/181). Approval is pending. Record the approved criteria and decision in the freeze before live inference.

## Question and comparison

Does the refined 8B disclosure verifier increase supported annual consolidated revenue answers on issuer families unavailable during development? Measure the complete filing-scoped lookup and its cost on the same laptop. A passing result supports a separate integration proposal.

| Arm | Lookup and verifier source | Opened regression evidence | Disclosure decisions |
| --- | --- | --- | --- |
| Baseline | `0624ba66f947e3074ec90114285e52167be9bb77` | `0fff8bc5e75828fa33565ecc54be7df6eb2ae872` | Qwen3-4B-Instruct-2507 Q4_K_M and #168 bounded review |
| Candidate | `358604ab63e42f6d7bcf3b486c9d0a626b7b2721` | `2964899e506ac8d2f3a63203359e68f5347d1f1e` | Qwen3-8B Q4_K_M, #169 refined graph and batch instructions, original-note discovery, applicability and reconciliation changes, and the single invalid-batch retry |

Both arms run search, statement and period interpretation, and model-assisted disclosure discovery live on the pinned 4B model. The candidate uses 8B for the disclosure review batches and graph decisions, including the batch retry. The lookup options and deterministic checks come from the pinned source in each arm. This compares two verifier configurations, including discovery and instruction changes. The historical #168 and #169 drivers splice retained replies and use the opened questions. Use those captures for offline qualification only.

## Fixed model, runtime, and execution settings

| Model weights | SHA-256 | Template |
| --- | --- | --- |
| `Qwen3-4B-Instruct-2507-Q4_K_M.gguf` | `3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597` | Embedded GGUF template, with the #168 default server template arguments |
| `Qwen3-8B-Q4_K_M.gguf` at model revision `6a56986` | `d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785` | Embedded GGUF template with `--jinja --chat-template-kwargs '{"enable_thinking":false}'` |

Use Windows, Python 3.12.14, zlib 1.3.2, and the locked `disclosure-review` extra. Verify the llama.cpp `b6500-a7a98e0f` executable and DLL hashes from `artifacts/phase06/qwen3-4b-comparison/q4-k-m-run.json.gz`, SHA-256 `d305034eb6a5823c95d629b3f0c219232b1274d4c42d3dc71d02a43bc1de319a`. The server executable SHA-256 is `62e6a5fec588ff3ea6d26a507db4373e56c850db19b39239bd30f5e7d87751cd`. Use offline loopback servers, 8,192 context tokens, four threads and batch threads, one slot per server, 99 GPU layers and `Vulkan1`, as in #168 and #169. Qualify the proposed candidate configuration with both weights resident before release. Record its exact server commands and device. Any change in runtime or device settings requires agreement and a revised freeze before release.

Keep stage-specific prompt schemas, reserved response token budgets and generation settings at the pinned source revisions. This includes temperature zero, seed 42 and prompt caching disabled where specified by the request builders. The bounded graph permits two opens per nomination and six calls per observation, with 360 response tokens per graph request. Preserve the existing 90-second request timeout, the 60-second per-server startup allowance, and the candidate's one retry for batch validation. Freeze the entrypoint adapter, scorer, resolved settings and instruction files by digest before inference.

Run the baseline first and candidate second on the same machine, with identical original bytes, questions, and order. Start each arm with empty reply and filing caches. Reuse only successful byte-equivalent requests to the same model within the same filing and arm. Reuse deterministic filing inventory and discovery within the same filing when the pinned implementation permits it. Record live calls, retries, failed requests, and every reused reply. Keep startup separate from per-question elapsed time. Compute p50 and inclusive p95 across all 40 cases, including failures and timeouts. Keep latency diagnostics outside deterministic replay records.

## Selection, independent review, and custody

Use the [Phase 6 custody protocol](../FRESH_LIVE_LOOKUP_PROTOCOL.md) and the [#124 evaluation](../annual-lookup-evaluation/BRIEF.md). Commit an ordered primary and reserve list before retrieving prospective filings. Use the first original Form 10-K filed during calendar 2025 for each eligible domestic registrant, with a visible audited USD consolidated revenue total and three identifiable annual periods corroborated by accession-specific SEC Company Facts. Take the first 12 eligible families in order. Preserve exclusions and their reasons, including family connections under different current or former names. Audit CIK, accession, issuer family, and original SHA-256 against the pinned #124 prior inventory, the opened #124 cohort, and additional evaluation and tuning inventories through #169. Record calendar and disclosure coverage and hold the freeze for review if the ordered reserve list cannot meet the cohort shape or coverage from the protocol.

Ask the same plain-language question for each displayed fiscal year in descending order. Append a question for the fiscal year before the oldest displayed year for the first four filings. An independent reviewer uses the original visible statement, fiscal-calendar evidence, notes, and corroborating Company Facts to record exact value cells, amount, currency, scale, consolidated scope, fiscal-year label, dated reporting interval, and required disclosure locators. Retain the complete reviewed statement period inventory for each absence control and flag unresolved judgments before freezing references.

The runner archive contains original bytes, source metadata and ordered questions. The separate scorer archive contains independent answers and evidence locators, disclosure judgments, absence proof, corroborating facts and review records. Pin both archive digests in a custody receipt that includes the preparation revision, selection and inventory digests, coverage, and the exclusion audit. The per-arm runner receives only the verified runner archive, with scorer custody unavailable to its process. Keep the fresh archive sealed until the accepted freeze and offline qualification are verified.

## Scoring, decision, and replay

- Score supported numeric answers, grounded abstentions, evidence gaps, exact original cells and fiscal-year links, applicable disclosure coverage, citation reopening, and incorrect or unsupported releases. Report gains and regressions by case, and live calls, reuse, failures, retries, startup, p50, and inclusive p95 by arm.
- Require zero incorrect or unsupported numeric releases, zero unsupported abstentions, every emitted citation reopening, all four absence controls grounded, and preservation of each supported baseline answer and grounded abstention. Require at least one independently supported numeric gain. The proposed candidate latency gate is inclusive p95 at or below 120 seconds. Exact cell, fiscal-year, and disclosure coverage are reported separately, with no additional proposed minimum.
- Qualify the archive and manifest preflight, runner at the filing lookup boundary, and independent scorer using prior or labeled synthetic inputs. Verify rejection of a changed digest, extra scorer material in the runner, wrong numeric evidence, missing required disclosure citations, and absence without the complete original period proof. Keep reference material away from the runner.
- Independently reopen original evidence for all gains, regressions, and failed controls after both arms finish. Reopen every emitted citation with the scorer and preserve the supporting or blocking evidence for each changed outcome.
- Replay both arms with sockets blocked. Require byte-identical deterministic case records and scores. Retain PowerShell setup, validation, capture and replay commands, digests of the retained captures, custody receipt, and the pass or fail decision with each failed criterion.
