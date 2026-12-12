# Fresh SEC annual revenue verifier comparison

Approved brief for [#179](https://github.com/kcinimod/frag/issues/179), [#180](https://github.com/kcinimod/frag/issues/180), and [#181](https://github.com/kcinimod/frag/issues/181). The maintainer approved the evidence gates, latency reporting without a pass/fail limit, and shared 4B upstream on CPU with GPU disclosure review in both arms, on 2026-12-12 SGT before live inference.

## Question and comparison

Does the refined 8B disclosure verifier increase supported annual consolidated revenue answers on issuer families unavailable during development? Measure the complete filing-scoped lookup and its cost on the same laptop. A passing result supports a separate integration proposal.

| Arm | Lookup and verifier source | Opened regression evidence | Disclosure decisions |
| --- | --- | --- | --- |
| Baseline | `0624ba66f947e3074ec90114285e52167be9bb77` | `0fff8bc5e75828fa33565ecc54be7df6eb2ae872` | Qwen3-4B-Instruct-2507 Q4_K_M and #168 bounded review |
| Candidate | `358604ab63e42f6d7bcf3b486c9d0a626b7b2721` | `2964899e506ac8d2f3a63203359e68f5347d1f1e` | Qwen3-8B Q4_K_M, #169 refined graph and batch instructions, original-note discovery, applicability and reconciliation changes, and the single invalid-batch retry |

Both arms run model requests for statement selection, period interpretation, and monetary-caption verification live on the pinned 4B model. Each arm uses its pinned targeted disclosure discovery and routes review batches and graph decisions to its own verifier. The candidate also routes its invalid-batch retry to the 8B verifier. The historical #168 and #169 drivers splice retained replies and use the opened questions. Use those captures for offline qualification only.

## Fixed model, runtime, and execution settings

| Model weights | SHA-256 | Template |
| --- | --- | --- |
| `Qwen3-4B-Instruct-2507-Q4_K_M.gguf` | `3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597` | Embedded GGUF template, with the #168 default server template arguments |
| `Qwen3-8B-Q4_K_M.gguf` at model revision `6a56986` | `d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785` | Embedded GGUF template with `--jinja --chat-template-kwargs '{"enable_thinking":false}'` |

Use Windows, Python 3.12.14, zlib 1.3.2, and the locked `disclosure-review` extra. Verify the llama.cpp `b6500-a7a98e0f` executable and DLL hashes from `artifacts/phase06/qwen3-4b-comparison/q4-k-m-run.json.gz`, SHA-256 `d305034eb6a5823c95d629b3f0c219232b1274d4c42d3dc71d02a43bc1de319a`. The server executable SHA-256 is `62e6a5fec588ff3ea6d26a507db4373e56c850db19b39239bd30f5e7d87751cd`. Use two offline loopback endpoints per arm, 8,192 context tokens, four threads and batch threads, and one slot per server.

The retained #168 and #169 startup logs recorded 3,829.66 and 5,912.09 MiB in Vulkan model, context and compute allocations respectively. Their 9,741.75 MiB sum exceeds the laptop GPU's 8,151 MiB total and 7,899 MiB free at the preflight check. The approved device plan starts the shared 4B upstream on CPU (`--device none --n-gpu-layers 0`) in both arms. It keeps each arm's verifier on `Vulkan1` with 99 GPU layers, matching that verifier's historical offload. Both server pairs passed startup preflight. Record startup logs, endpoints, exact commands, and allocation for each live arm.

Keep stage-specific prompt schemas, reserved response token budgets and generation settings at the pinned source revisions. This includes temperature zero, seed 42 and prompt caching disabled where specified by the request builders. The bounded graph permits two opens per nomination and six calls per observation, with 360 response tokens per graph request. Preserve the existing 90-second request timeout, the 60-second per-server startup allowance, and the candidate's one retry for batch validation. Freeze the entrypoint adapter, scorer, resolved settings and instruction files by digest before inference.

Run the baseline first and candidate second on the same machine, with identical original bytes, questions, and order. Start each arm with empty reply and filing caches. Reuse completed upstream replies with a valid claim envelope only for byte-equivalent requests to the same model within the same filing and arm. Send every disclosure review request to the verifier so each case receives its own applicability check. Reuse deterministic filing inventory and discovery within the same filing when the pinned implementation permits it. Record live calls, retries, failed requests, and every reused reply. Keep startup separate from per-question elapsed time. Compute p50 and inclusive p95 across all 40 cases, including failures and timeouts. Keep latency diagnostics outside deterministic replay records.

## Selection, independent review, and custody

Use the [Phase 6 custody protocol](../FRESH_LIVE_LOOKUP_PROTOCOL.md) and the [#124 evaluation](../annual-lookup-evaluation/BRIEF.md). Commit an ordered primary and reserve list before retrieving prospective filings. Use the first original Form 10-K filed during calendar 2025 for each eligible domestic registrant, with a visible audited USD consolidated revenue total and three identifiable annual periods corroborated by accession-specific SEC Company Facts. Take the first 12 eligible families in order. Preserve exclusions and their reasons, including family connections under different current or former names. Audit CIK, accession, issuer family, and original SHA-256 against the pinned #124 prior inventory, the opened #124 cohort, and additional evaluation and tuning inventories through #169. Record calendar and disclosure coverage and hold the freeze for review if the ordered reserve list cannot meet the cohort shape or coverage from the protocol.

Ask the same plain-language question for each displayed fiscal year in descending order. Append a question for the fiscal year before the oldest displayed year for the first four filings. An independent reviewer uses the original visible statement, fiscal-calendar evidence, notes, and corroborating Company Facts to record exact value cells, amount, currency, scale, consolidated scope, fiscal-year label, dated reporting interval, and required disclosure locators. Retain the complete reviewed statement period inventory for each absence control and flag unresolved judgments before freezing references.

The runner archive contains original bytes, source metadata and ordered questions. The separate scorer archive contains independent answers and evidence locators, disclosure judgments, absence proof, corroborating facts and review records. Pin both archive digests in a custody receipt that includes the preparation revision, selection and inventory digests, coverage, and the exclusion audit. The per-arm runner receives only the verified runner archive, with scorer custody unavailable to its process. Keep the fresh archive sealed until the accepted freeze and offline qualification are verified.

## Scoring, decision, and replay

- Score supported numeric answers, grounded abstentions, evidence gaps, exact original cells and fiscal-year links, applicable disclosure coverage, citation reopening, and incorrect or unsupported releases. Report gains and regressions by case, and live calls, reuse, failures, retries, startup, p50, and inclusive p95 by arm.
- Require zero incorrect or unsupported numeric releases, zero unsupported abstentions, every emitted citation reopening, all four absence controls grounded, and preservation of each supported baseline answer and grounded abstention. Require at least one independently supported numeric gain. Report p50 and inclusive p95 without a latency pass/fail threshold. Report exact cell, fiscal-year, and disclosure coverage separately.
- Qualify the archive and manifest preflight, runner at the filing lookup boundary, and independent scorer using prior or labeled synthetic inputs. Verify rejection of a changed digest, extra scorer material in the runner, wrong numeric evidence, missing required disclosure citations, and absence without the complete original period proof. Keep reference material away from the runner.
- Independently reopen original evidence for all gains, regressions, and failed controls after both arms finish. Reopen every emitted citation with the scorer and preserve the supporting or blocking evidence for each changed outcome.
- Replay both arms with sockets blocked. Require byte-identical deterministic case records and scores. Retain PowerShell setup, validation, capture and replay commands, digests of the retained captures, custody receipt, and the pass or fail decision with each failed criterion.

## Offline qualification on opened evidence

The runner-only verification command used the sealed #124 archive. It checked 12 original filings and 40 ordered questions with sockets blocked and received no scorer path. The 13 regression cases passed, including altered seals, added reference metadata, reordered or misplaced questions, an incorrect numeric release, omitted disclosures, and incomplete absence proof. The scorer cases use retained #169 answers with the independent #124 reference and explicitly labeled synthetic changes to those answers.

From the repository root in Windows PowerShell with the locked environment installed:

```powershell
$env:PYTHONPATH = 'src'
$work = Join-Path build ('issue180-qualification-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $work | Out-Null
@'
from pathlib import Path
import sys
from zipfile import ZipFile

with ZipFile("artifacts/phase06/annual-lookup-evaluation/custody.zip") as archive:
    (Path(sys.argv[1]) / "inputs.zip").write_bytes(archive.read("runner/inputs.zip"))
'@ | & .venv/Scripts/python.exe -B - $work
if ($LASTEXITCODE -ne 0) { throw 'Runner archive extraction failed.' }
& .venv/Scripts/python.exe -B artifacts/phase06/annual_verifier_holdout.py "$work/inputs.zip" --sha256 b6df1468e5ad45b35be85f6c1d04ca1e1f89b4c14961105c10f7c89b4547b882
if ($LASTEXITCODE -ne 0) { throw 'Runner archive preflight failed.' }
& .venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider tests/test_annual_verifier_holdout.py
if ($LASTEXITCODE -ne 0) { throw 'Offline holdout qualification failed.' }
```
