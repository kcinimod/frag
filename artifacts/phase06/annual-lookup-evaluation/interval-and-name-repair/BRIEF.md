# Annual interval and fiscal-year naming repair (#141)

Both runs were approved in the project conversation before their live inference.

## Question and decision

Does the normal annual revenue lookup restore the three original
Becton Dickinson intervals and names and eliminate the Jacobs mislink
while preserving the supported evidence from #134 and #140? Use the
result to decide whether #141 meets its opened-cohort acceptance gates.

## Candidate and retained arms

| Arm | Lookup revision | Retained capture SHA-256 |
| --- | --- | --- |
| #134 | `e9f50f13194306cd3f27f052cd44ab24af30882f` | `5c8461d1c104b5881cb6e425b69daccc5ddcef76d9dc69a437a6fbb345bec144` |
| #140 | `5ea8bfa92be36982847198f93c54d603b7cd901d` | `091d90cafaab3e18c466640cdbc9606559a671ea1b46d4003eba94d71d31ff82` |
| #141 initial candidate | `89cbc1cc08f383bef24bfc304619865174325c87` | `ff639a110917fc441a68685e70d612af94dd9e732931777b45c7de61fb936c31` |
| #141 follow-up candidate | `781ae0b658eb0ce683a1322c42f4916b9db7b82b` | `7fa433a6ad32ddcc5ee588f00cf3657a4c772553069bfa239700384780a6138e` |

The initial candidate repaired the Becton Dickinson and Jacobs cases.
It dropped a CAVA FY2022 fiscal-year link and the independently reviewed
naming citation for CAVA FY2023. The follow-up revision recognizes multiple
explicit name-to-date pairs governed by one annual-period phrase. Keep the
questions, filings, scorer, model, runtime, and reply-reuse policy fixed.

Use #140's combined lookup options. Change the validation of the original
annual header chain, issuer fiscal-year evidence, and the prerequisite
for monetary review. Use the 40 questions in frozen manifest order
and the 12 original filings in `runner/inputs.zip` from
[custody.zip](../custody.zip). The archive SHA-256 is
`b6df1468e5ad45b35be85f6c1d04ca1e1f89b4c14961105c10f7c89b4547b882`.
The manifest pins each filing's original HTML SHA-256. The lookup
verifies those digests before opening the originals.

Use Qwen3-4B-Instruct-2507 Q4_K_M with weight SHA-256
`3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597`.
Use llama.cpp b6500 and the runtime and library hashes in the frozen
settings record, SHA-256
`d305034eb6a5823c95d629b3f0c219232b1274d4c42d3dc71d02a43bc1de319a`.
Keep Vulkan1, 99 GPU layers, 8192 context tokens, the
`frag-layout-guidance` endpoint, stage-specific request settings,
and `frag-qwen25-15b-q4km` deterministic planner metadata. Use
Python 3.12.14 and zlib 1.3.2.

Start the candidate with empty caches and run serially. Reuse identical
model requests within the same filing and count targeted discovery
cache reuse separately. Retain every logical request and reply,
including reuse, truncation, and failure. Use the historical replies and
timings for the retained arms.

## Scoring and replay

Use freeze revision `5a62023f7f2dc1ed0848df231f3cd11a37b64763` and the
same scoring rules as #140. The independent `scorer/expected.zip`
SHA-256 is `4efbd647c233810abe8d94f7392e3b0187b3aeded04d11bd51390b7f5e40acb4`.
Give the lookup worker only the runner inputs. Use the independent
review when scoring the completed case records.

Check the six focused questions and controls before live inference.
On the full cohort, preserve each exact original cell, accepted
interval and fiscal-year link from either retained arm, all #140
credited disclosure groups, all six supported answers, and both
grounded abstentions. Require zero incorrect fiscal-year links, zero
incorrect or unsupported numeric answers, zero unsupported abstentions,
and reopening of every emitted citation.

Report evidence changes and first stopping points for each case. Report
median, inclusive p95, total wall time, first-per-filing and later
lookup times, stage costs, calls, reuse, truncations, and failures.
Exclude startup from lookup timing. Record that the arms ran in separate
sessions. Preserve the original source custody, all candidate records,
the frozen score, the comparison, and the exact PowerShell commands.
Replay all 40 candidate case records, the score, and the comparison
byte for byte with sockets blocked.
