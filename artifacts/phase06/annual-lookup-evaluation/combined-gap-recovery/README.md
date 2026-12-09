# Combined annual revenue gap recovery (#134)

[Approved evaluation brief](BRIEF.md)

All six approved gates passed on the 40 opened questions. The result
supports proposing a fresh held-out evaluation. The combined lookup
preserved every previously exact cell, interval, and fiscal-year link.
It answered Sprouts FY2024 with **$7,719,290,000** of reported consolidated
revenue and reopened all 17 citations. It grounded both the Sprouts
FY2021 and Avnet FY2022 abstentions.

| Measure | Retained #128 | Combined #134 |
| --- | ---: | ---: |
| Exact original revenue cells | 18/36 | 36/36 |
| Exact annual intervals | 18/36 | 24/36 |
| Exact issuer fiscal-year links | 9/36 | 18/36 |
| Supported numeric answers | 0 | 1 |
| Grounded abstentions | 1 | 2 |
| Unsupported abstentions | 1 | 0 |
| Other evidence gaps | 38 | 37 |
| Incorrect fiscal-year links | 0 | 0 |
| Incorrect or unsupported numeric answers | 0 | 0 |
| Reopened citations | 429/429 | 532/532 |
| Live model calls | 330 | 275 |
| Reused model replies | 610 | 485 |
| Truncated calls | 94 | 6 |
| Other failed calls | 0 | 1 |
| Total lookup wall time | 1,631.22 s | 442.79 s |
| First lookup per filing, total wall time | 1,185.44 s | 360.00 s |
| Later lookups, total wall time | 445.79 s | 82.79 s |
| Median lookup wall time | 0.45 s | 4.14 s |
| Inclusive p95 lookup wall time | 296.88 s | 33.34 s |

## Lookup stages

Primary statement selection recovered 18 original revenue cells and cleared
all 19 previous selection stops. Twelve present-period questions reached
an interval gap across AbbVie, Align, Jacobs, and Xylem. Align's interval
request exceeded the reserved context budget. HEICO's three new intervals
still lack issuer names, and CAVA's three new fiscal-year links reached
applicable-note review. Becton Dickinson and Wingstop recovered all six
issuer fiscal-year links. CDW's three original dated cells still lack
issuer fiscal-year support. The AbbVie and CDW absence questions retain
incomplete statement period inventories.

Applicable-note or answer verification remained the stopping point for
17 lookups. Examples include CAVA's revenue recognition policy,
Wingstop's revenue breakdown, and Becton Dickinson's consolidation
evidence. Sprouts FY2024's statement reports `7,719,290` in thousands
of dollars for the year ended December 29, 2024. The case record includes
the original cell at table 31, line 8, character 793412 and its reopened
supporting disclosures and fiscal calendar.

The scorer credited 29 of 120 required disclosure group-years, up from
8 in #128. The Avnet FY2025 lookup lost its previously credited
gross-versus-net citation and continued to withhold the amount.

| Cases with changed disclosure coverage | Change in credited required citations |
| --- | --- |
| Avnet FY2023 | Added recognition |
| Avnet FY2024 | Added consolidation scope |
| Avnet FY2025 | Lost gross-versus-net policy |
| CAVA FY2022–FY2024 | Added disaggregation and consolidation scope for each year |
| Deckers FY2023–FY2025 | Added disaggregation and consolidation scope for each year, plus held-for-sale evidence for FY2025 |
| Sprouts FY2022–FY2024 | Added recognition and consolidation scope for each year, plus disaggregation for FY2024 |

| Model stage | #128 call wall time | #134 call wall time | Live calls #128 / #134 | Reused replies #128 / #134 | Truncations #128 / #134 | Other failures #128 / #134 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Statement selection | 66.22 s | 59.73 s | 54 / 54 | 122 / 122 | 0 / 0 | 0 / 0 |
| Annual interval and naming | 114.41 s | 218.04 s | 82 / 140 | 202 / 327 | 4 / 6 | 0 / 1 |
| Monetary verification | 31.44 s | 41.75 s | 12 / 15 | 30 / 36 | 0 / 0 | 0 / 0 |
| Disclosure discovery | 748.74 s | 0 s | 128 / 0 | 256 / 0 | 76 / 0 | 0 / 0 |
| Disclosure review | 655.66 s | 109.41 s | 54 / 66 | 0 / 0 | 14 / 0 | 0 / 0 |

The candidate reused targeted discovery on 12 lookups. Its measured
discovery and review stages took 0.27 s and 109.58 s overall. The
historical capture provides model-call timings for those stages. The
median rose as more lookups advanced beyond early selection stops and
spent time on period and disclosure verification. Targeted discovery
and shorter review reduced the longest waits. All lookup times exclude
model startup. The arms were measured in separate sessions, and the
repository test suite ran concurrently during part of the candidate
capture.

[Per-case records, score, comparison, and live timings](captures.zip)

The capture SHA-256 is
`5c8461d1c104b5881cb6e425b69daccc5ddcef76d9dc69a437a6fbb345bec144`.

## Capture and replay

Run from the repository root in Windows PowerShell using the locked Python
3.12.14 and zlib 1.3.2 environment. Live capture verifies the original inputs,
weights, and runtime, then starts the pinned local llama.cpp server.

```powershell
$python = '.venv/Scripts/python.exe'
$live = Join-Path build ('annual-gap-recovery-live-' + [guid]::NewGuid())
& $python scripts/compare_annual_gap_recovery.py $live
if ($LASTEXITCODE -ne 0) { throw 'Combined annual revenue capture failed.' }
```

Replay exports both lookup revisions and blocks sockets in the driver and
both workers. It compares the 40 baseline records with the pinned #128
archive and the 40 candidate records with the combined capture. It also
verifies the canonical score and recomputes the comparison from the retained
live timings. The archived run reproduced all 80 case records, the
canonical score, and the comparison byte for byte.

```powershell
$python = '.venv/Scripts/python.exe'
$evidence = 'artifacts/phase06/annual-lookup-evaluation/combined-gap-recovery'
$retained = Join-Path build ('annual-gap-recovery-retained-' + [guid]::NewGuid())
$replay = Join-Path build ('annual-gap-recovery-replay-' + [guid]::NewGuid())
Expand-Archive -LiteralPath "$evidence/captures.zip" -DestinationPath $retained
& $python scripts/compare_annual_gap_recovery.py $replay --replay $retained
if ($LASTEXITCODE -ne 0) { throw 'Combined annual revenue replay failed.' }
```

Type checking and the 15 lookup workflow tests passed. The full repository
suite had 699 passing, 4 skipped, and 2 failing tests. The disclosure and
Hershey replay tests reject the difference between their older Phase 6
runner freeze and the files already committed at the candidate revision.
