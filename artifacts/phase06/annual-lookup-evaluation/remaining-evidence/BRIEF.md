# Combined annual revenue evidence comparison (#152)

The user approved this brief in the project conversation before live inference.

## Question and decision

Do the integrated #144–#151 changes advance any of the 32 lookups that
withheld an answer in the passing #141 repeat while preserving its verified
evidence and outcomes? Use the 40-question result to decide whether the
combined follow-up meets #152. The questions are from the opened cohort.

## Fixed inputs and changed variable

- Candidate lookup revision `245b138506f66b16c311bba1d28d1a0083cda235`,
  the published #144–#151 integration. Use the same combined lookup options
  as #141. Only the lookup revision changes.
- Baseline lookup revision `781ae0b658eb0ce683a1322c42f4916b9db7b82b`.
  Use the passing [#141 repeat capture](../interval-and-name-repair/captures.zip)
  with SHA-256 `7fa433a6ad32ddcc5ee588f00cf3657a4c772553069bfa239700384780a6138e`.
  Retain its observed replies and timings.
- Use the 12 original filings and all 40 questions in runner manifest order.
  `runner/inputs.zip` in [custody.zip](../custody.zip) has SHA-256
  `b6df1468e5ad45b35be85f6c1d04ca1e1f89b4c14961105c10f7c89b4547b882`.
  Verify each filing against the original HTML digest in the manifest.
- Use Qwen3-4B-Instruct-2507 Q4_K_M, weight SHA-256
  `3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597`,
  with llama.cpp b6500 and binary and library hashes from the frozen
  settings record, SHA-256
  `d305034eb6a5823c95d629b3f0c219232b1274d4c42d3dc71d02a43bc1de319a`.
  Retain Vulkan1, 99 GPU layers, 8192 context tokens, the
  `frag-layout-guidance` endpoint, stage-specific request settings, and
  `frag-qwen25-15b-q4km` planner metadata. Use Python 3.12.14 and zlib 1.3.2.
- Start the candidate serially with empty caches. Reuse identical model
  requests only within the same filing. Count targeted discovery cache
  reuse separately. Preserve every logical request and reply, including
  reuse, truncations, and failures. Historical replies are inputs to the
  retained baseline only.
- Use the same frozen scorer as #141 and freeze revision
  `5a62023f7f2dc1ed0848df231f3cd11a37b64763`. The independent
  `scorer/expected.zip` has SHA-256
  `4efbd647c233810abe8d94f7392e3b0187b3aeded04d11bd51390b7f5e40acb4`.
  Give the lookup worker only runner inputs. Record independently reviewed
  alternate original locators alongside the frozen score.

## Scoring and replay

Preserve each of the 36 exact cells and intervals, 21 exact issuer links,
59 credited disclosure groups, six supported numeric answers, and two
grounded abstentions. Require zero incorrect issuer links, incorrect or
unsupported numeric answers, and unsupported abstentions. Reopen every
emitted citation and document at least one independently supported gain.
Record the preservation gates in the replayable comparison. Confirm each
claimed gain against the independent review or an independently reopened
alternate original locator and record the acceptance decision in the
result narrative alongside the frozen comparison.

For every baseline evidence gap, report evidence gains and losses,
original citations or unresolved requirements, both outcomes and first
stopping points, and downstream gates reached. For each remaining gap,
identify the original evidence inspected and the exact requirement it
leaves unresolved.

Use the normal annual revenue lookup and existing cohort capture and replay
as the verification seam. Compare per-case and aggregate stage costs,
median, inclusive p95, total lookup time, live calls, reuse, truncations,
and failures. Report startup separately and document the limits of timing
comparisons across separate sessions.

Retain original inputs by reference to their verified custody archive,
all requests and replies, case and timing records, the frozen score, and
verified PowerShell commands. Require all 40 candidate records and the
frozen score to reproduce byte for byte with sockets blocked.
