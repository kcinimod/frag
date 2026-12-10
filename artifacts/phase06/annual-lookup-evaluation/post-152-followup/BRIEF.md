# Combined annual revenue follow-up (#161)

The user approved this brief in the project conversation before live inference.

## Question and decision

Does the integrated #154–#160 lookup preserve the passing #152 results and
advance at least one of its 27 remaining evidence gaps? The decision applies
to the same 40 questions from the opened cohort. Compare the lookup revision
as the changed variable. Keep the application workflow and evaluation inputs
fixed.

## Fixed inputs

- The candidate lookup revision is `4528dec8fc7eeffe8d4a9b31729225e31c44a676`.
  Use the pinned #152 lookup revision `245b138506f66b16c311bba1d28d1a0083cda235`
  and the retained observed replies, timings, records and score as the
  baseline. The [#152 capture](../remaining-evidence/captures.zip) has SHA-256
  `f5cf78b9ff51b05d88c248ed2817ab4fd8217da5ee64518134377bfba4d39ca1`.
- Keep the 12 original filings and all 40 questions in runner manifest order.
  Verify each original HTML against its digest in the runner manifest.
  `runner/inputs.zip` in [custody.zip](../custody.zip) has SHA-256
  `b6df1468e5ad45b35be85f6c1d04ca1e1f89b4c14961105c10f7c89b4547b882`.
- Run Qwen3-4B-Instruct-2507 Q4_K_M with weights SHA-256
  `3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597`.
  Use llama.cpp b6500 with the binary and library hashes and per-stage
  request settings in the frozen settings record, SHA-256
  `d305034eb6a5823c95d629b3f0c219232b1274d4c42d3dc71d02a43bc1de319a`.
  Retain Vulkan1, 99 GPU layers, 8192 context tokens, the
  `frag-layout-guidance` endpoint on localhost port 18210, and the
  `frag-qwen25-15b-q4km` planner metadata. Use Python 3.12.14 and zlib 1.3.2.
- Start the candidate serially with empty caches. Reuse identical model
  requests only within each filing. Count targeted disclosure discovery
  reuse separately. Preserve every request and reply, including reuse,
  truncations and failures. The baseline uses its retained replies and timing
  records. The candidate draws its replies from the new session.
- Keep scorer freeze `5a62023f7f2dc1ed0848df231f3cd11a37b64763`. Its
  independent `scorer/expected.zip` has SHA-256
  `4efbd647c233810abe8d94f7392e3b0187b3aeded04d11bd51390b7f5e40acb4`.
  The isolated lookup worker receives only its runner input archive. Reopen
  gain evidence independently against the original cohort filings with the
  [focused reviews](../remaining-evidence/CASES.md) and frozen scorer
  references outside the lookup worker.

## Acceptance and measurements

- Preserve every one of the 36 original cells and intervals, 24 issuer
  fiscal-year links, 62 credited disclosure groups, 11 supported numeric
  answers and two grounded abstentions. Require zero incorrect fiscal-year
  links, zero incorrect or unsupported numeric answers, zero unsupported
  abstentions, and reopening of every emitted citation.
- Require at least one independently corroborated gain. Report a missed
  combined gate if no gain qualifies. Account for all 27 starting gaps with
  baseline and candidate outcomes, first stopping points, downstream gates
  reached, and reopened original citations or precise outstanding evidence.
- Record per-case and aggregate stage costs, median and inclusive p95,
  total lookup time, calls, reuse, truncations and failures. Report startup
  separately and interpret timings as observations from separate sessions.
- Keep verified custody references, case and timing records, the full request
  and reply ledger, frozen score and comparison. Use the normal filing-scoped
  annual lookup through the cohort capture CLI. Replay all 40 case records,
  score and comparison byte for byte with sockets blocked.
