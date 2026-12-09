# Combined annual revenue evidence recovery (#140)

[Approved evaluation brief](BRIEF.md)

The combined candidate **missed the #135 evidence gates**. It added five
supported numeric answers and preserved both grounded abstentions and all
29 disclosure citations credited in #134. Becton Dickinson lost three
previously verified intervals and fiscal-year links. Jacobs assigned FY2025
to its FY2024 interval, and that link appeared in all three Jacobs records.

| Measure | Retained #134 | Combined #140 |
| --- | ---: | ---: |
| Exact original revenue cells | 36/36 | 36/36 |
| Exact annual intervals | 24/36 | 33/36 |
| Exact issuer fiscal-year links | 18/36 | 18/36 |
| Credited required disclosure groups | 29/120 | 47/120 |
| Supported numeric answers | 1 | 6 |
| Grounded abstentions | 2 | 2 |
| Evidence gaps | 37 | 32 |
| Incorrect fiscal-year links | 0 | 3 |
| Incorrect or unsupported numeric answers | 0 | 0 |
| Unsupported abstentions | 0 | 0 |
| Reopened citations | 532/532 | 427/427 |

The new supported answers were CAVA FY2022 ($564,119,000) and FY2023
($728,700,000), Deckers FY2025 ($4,985,612,000), and Sprouts FY2022
($6,404,223,000) and FY2023 ($6,837,384,000). Sprouts FY2024 remained
supported at $7,719,290,000. Sprouts FY2021 and Avnet FY2022 remained
grounded abstentions.

## Evidence and first stopping points

- AbbVie, Align, Jacobs, and Xylem recovered all twelve scoped annual
  intervals. Their present-period cases still stop at fiscal-year naming
  in the frozen score. The Jacobs FY2025 lookup proceeded to monetary and
  disclosure review using the misnamed observation, then withheld the answer.
- Becton Dickinson's scoped response cited the three year cells from Table
  39. The validator rejected each chain because the response omitted the
  governing **Years Ended September 30** heading at line 8, character
  1154646. All three cases moved from note review back to interval verification.
- The Jacobs filing passage at line 8, characters 901169–902089, mentions
  fiscal 2025 earnings and the SpinCo divestiture on September 27, 2024.
  The candidate accepted that date as evidence linking FY2025 to the interval
  ending September 27, 2024. That date identifies the divestiture in this
  passage. The frozen review identifies the interval as FY2024.
- HEICO gained the three FY2023–FY2025 names. The monetary reply returned
  the caption text and dollar sign in the source reference fields. The
  lookup withheld all three amounts because it lacked valid source locators
  for currency and scale. CDW retained its dated cells and naming gaps.
  The AbbVie and CDW FY2021 lookups retained all six dated intervals and
  withheld abstention because issuer naming remained unresolved.
- Avnet gained one gross-versus-net citation group per year. CAVA gained two
  recognition groups per year. Sprouts added disaggregation for FY2022 and
  FY2023. Wingstop gained recognition and scope for all three years and
  disaggregation for FY2024. Each previously credited group survived.

The archive contains the score for every case, with its original filing
hash, citation excerpts, per-case changes in evidence and first stopping
point, and request and reply records. The baseline is the retained
[#134 capture](../combined-gap-recovery/README.md). The original source
bytes and frozen review are in [custody.zip](../custody.zip).

## Lookup cost

| Measure | Retained #134 | Combined #140 |
| --- | ---: | ---: |
| Total lookup wall time | 442.79 s | 456.09 s |
| First lookup per filing, total | 360.00 s | 379.76 s |
| Later lookups, total | 82.78 s | 76.33 s |
| Median lookup | 4.14 s | 4.09 s |
| Inclusive p95 lookup | 33.34 s | 35.68 s |
| Live model calls | 275 | 285 |
| Reused model replies | 485 | 499 |
| Truncations | 6 | 6 |
| Other failed model calls | 1 | 0 |

| Model stage | Call wall time #134 / #140 | Live calls #134 / #140 | Reused replies #134 / #140 | Truncations #134 / #140 | Other failures #134 / #140 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Statement selection | 59.73 / 66.95 s | 54 / 54 | 122 / 122 | 0 / 0 | 0 / 0 |
| Annual interval and naming | 218.04 / 205.48 s | 140 / 140 | 327 / 327 | 6 / 6 | 1 / 0 |
| Monetary verification | 41.75 / 56.21 s | 15 / 21 | 36 / 50 | 0 / 0 | 0 / 0 |
| Disclosure discovery | 0 / 0 s | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Disclosure review | 109.41 / 109.28 s | 66 / 70 | 0 / 0 | 0 / 0 | 0 / 0 |

Discovery and review stage wall times were 0.27 s and 109.58 s in #134,
and 0.39 s and 109.45 s in #140. The targeted discovery cache was reused
on 12 and 10 lookups, respectively. Lookup times exclude server startup.

The median fell by 0.05 s while p95 rose by 2.34 s. Jacobs FY2025 took
19.68 s longer after reaching monetary (+5.16 s in model calls) and
disclosure review (+14.58 s). AbbVie FY2024 took 15.12 s longer, with
5.67 s of new monetary calls and 9.63 s more selection call time even
though the selection call count stayed fixed. AbbVie FY2024 was the
third-slowest candidate lookup and Jacobs FY2025 the second-slowest, so
both influenced the inclusive p95. The two arms ran in separate sessions.
The brief treats latency changes as measurements alongside the evidence
gates. The archive records each first-per-filing and later lookup time.

[Candidate records, score, comparison, and live timings](captures.zip)

Capture SHA-256
`091d90cafaab3e18c466640cdbc9606559a671ea1b46d4003eba94d71d31ff82`.

## Capture and replay

Run from the repository root in Windows PowerShell with Python 3.12.14
and zlib 1.3.2. Live capture verifies the original inputs, weights, and
runtime, then starts the pinned local llama.cpp server. It uses the
ordinary annual revenue lookup and writes a case record and timing
record for each question.

```powershell
$python = '.venv/Scripts/python.exe'
$live = Join-Path build ('post-134-live-' + [guid]::NewGuid())
& $python scripts/compare_post_134_revenue_evidence.py $live
if ($LASTEXITCODE -ne 0) { throw 'Post-134 annual revenue capture failed.' }
```

Replay loads the candidate's retained replies, blocks sockets in the
lookup worker and comparison process, verifies each candidate case
record, and computes the score and comparison again using retained live
timings. All 40 candidate records, the frozen score, and the comparison
reproduced byte for byte.

```powershell
$python = '.venv/Scripts/python.exe'
$evidence = 'artifacts/phase06/annual-lookup-evaluation/post-134-evidence-recovery'
$retained = Join-Path build ('post-134-retained-' + [guid]::NewGuid())
$replay = Join-Path build ('post-134-replay-' + [guid]::NewGuid())
Expand-Archive -LiteralPath "$evidence/captures.zip" -DestinationPath $retained
& $python scripts/compare_post_134_revenue_evidence.py $replay --replay $retained
if ($LASTEXITCODE -ne 0) { throw 'Post-134 annual revenue replay failed.' }
```
