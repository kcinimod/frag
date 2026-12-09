# Combined annual revenue evidence recovery (#140)

Approved in the project conversation before live inference.

## Question and decision

Do the combined #136–#139 changes add a supported numeric answer while
preserving #134's verified results on all 40 opened #124 questions? Use the
result to decide whether the combined candidate meets the evidence gates
in #135. Report latency regressions and attribute them to cases and stages.

## Fixed inputs and changed variable

- Baseline is the retained live #134 candidate at
  `e9f50f13194306cd3f27f052cd44ab24af30882f`. Its archive has SHA-256
  `5c8461d1c104b5881cb6e425b69daccc5ddcef76d9dc69a437a6fbb345bec144`.
- Run the normal annual revenue lookup at
  `5ea8bfa92be36982847198f93c54d603b7cd901d` with #134's lookup options plus
  scoped interval headers and tagged fiscal-year naming. This combines
  the focused note, interval, naming, and absence work. Apply the same
  issuer naming requirements to every established interval.
- Use the twelve original filings and 40 questions in frozen manifest
  order from `runner/inputs.zip` (SHA-256
  `b6df1468e5ad45b35be85f6c1d04ca1e1f89b4c14961105c10f7c89b4547b882`).
  Keep the independent `scorer/expected.zip` (SHA-256
  `4efbd647c233810abe8d94f7392e3b0187b3aeded04d11bd51390b7f5e40acb4`)
  out of lookup requests. Use the same frozen scoring rules as #134.
- Use Qwen3-4B-Instruct-2507 Q4_K_M (weight SHA-256
  `3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597`),
  llama.cpp b6500 with the library hashes in the #134 settings record
  (SHA-256 `d305034eb6a5823c95d629b3f0c219232b1274d4c42d3dc71d02a43bc1de319a`),
  Vulkan1, 99 GPU layers, an 8192-token context, and stage-specific
  generation settings. Use the `frag-layout-guidance` endpoint and the
  `frag-qwen25-15b-q4km` deterministic planner metadata. Use Python 3.12.14
  and zlib 1.3.2.
- Start empty candidate caches, collect fresh replies serially, and reuse
  identical requests only within the same filing. Track normal per-filing
  targeted discovery reuse separately. Preserve every logical request and
  reply, including reused replies, truncations, and failures. Use #134's
  retained replies and timings for the baseline.

## Scoring and replay

- Require at least one additional supported numeric answer. Preserve all
  36 exact cells, 24 exact intervals, 18 exact fiscal-year links, all
  credited disclosure groups, Sprouts FY2024's supported answer, and both
  grounded abstentions. Require zero incorrect fiscal-year links, zero
  incorrect or unsupported numeric answers, zero unsupported abstentions,
  and reopening of every emitted citation.
- Report evidence and first stopping point changes per case. Record
  alternate evidence locators for independent review alongside the frozen
  score when they explain a discrepancy. Report first-per-filing and later
  times, median, inclusive p95, stage costs excluding startup, calls,
  reuse, truncations, and failures. Use per-case and stage deltas to assess
  any latency increase. Flag regressions separately from the evidence
  gates because the historical timing came from a separate session.
- Retain source hashes, original citations, all case records, requests and
  replies, live timings, and exact PowerShell commands. Reproduce all 40
  candidate case records and the frozen score byte for byte with sockets
  blocked.
