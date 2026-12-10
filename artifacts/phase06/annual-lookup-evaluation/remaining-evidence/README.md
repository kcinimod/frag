# Remaining annual revenue evidence (#152)

The combined comparison passed the evidence gates on all 40 opened
questions. Supported numeric answers rose from six to 11. The candidate
also established three issuer fiscal-year links for Jacobs and verified
currency and scale for all three HEICO observations. All 27 remaining gaps
are documented with the original evidence and exact requirements.
[Approved brief](BRIEF.md) · [All 32 dispositions](CASES.md) · [Original evidence](ORIGINAL_EVIDENCE.md)

| Frozen measure | Passing #141 | #152 |
| --- | ---: | ---: |
| Exact original revenue cells | 36 | 36 |
| Exact annual intervals | 36 | 36 |
| Exact issuer fiscal-year links | 21 | 24 |
| Credited disclosure groups | 59 | 62 |
| Supported numeric answers | 6 | 11 |
| Grounded abstentions | 2 | 2 |
| Evidence gaps | 32 | 27 |
| Incorrect fiscal-year links | 0 | 0 |
| Incorrect or unsupported numeric answers | 0 | 0 |
| Unsupported abstentions | 0 | 0 |
| Reopened citations | 596/596 | 870/870 |

The scorer confirmed each baseline cell, interval, issuer link, disclosure
group, numeric answer, and grounded abstention was preserved. The five new
supported amounts were Becton Dickinson FY2024 ($20,178,000,000), CAVA FY2024
($963,713,000), Deckers FY2023 ($3,627,286,000) and FY2024 ($4,287,763,000),
and Wingstop FY2024 ($625,807,000).

An independent check reopened CAVA's original Table 23 revenue cell
at `8:905230`. Its period is January 1 through December 29, 2024 and its
USD-thousands caption and Inline XBRL unit support $963,713,000. The original
Note 7 passage at `8:1308571` releases a deferred-tax-asset valuation
allowance. That scope supports the applicability decision that cleared the
withholding. Both Jacobs comparison passages also reopened independently
and supported the three candidate issuer assignments on the original Table
40 dates. The cases with remaining disclosure gaps retained their evidence.
[Original evidence and focused checks](ORIGINAL_EVIDENCE.md)

## Observed lookup cost

| Measure | Passing #141 | #152 |
| --- | ---: | ---: |
| Lookup total | 374.14 s | 481.17 s |
| Median | 4.23 s | 6.50 s |
| Inclusive p95 | 25.22 s | 37.90 s |
| First lookup per filing, total | 288.54 s | 342.46 s |
| Later lookups, total | 85.60 s | 138.71 s |
| Server startup | 5.16 s | 6.45 s |
| Model calls | 210 | 256 |
| Reused replies | 306 | 314 |
| Targeted discovery reuse | 12 | 16 |

| Model stage | Wall time, #141 / #152 | Live calls | Reused replies | Truncated calls | Other failures |
| --- | ---: | ---: | ---: | ---: | ---: |
| Statement selection | 54.80 / 67.00 s | 54 / 54 | 122 / 122 | 0 / 0 | 0 / 0 |
| Annual interval and naming | 158.30 / 164.41 s | 68 / 69 | 158 / 160 | 6 / 6 | 0 / 0 |
| Monetary verification | 33.83 / 41.78 s | 13 / 16 | 26 / 32 | 0 / 0 | 0 / 0 |
| Disclosure discovery | 0 / 0 s | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Disclosure review | 112.19 / 192.35 s | 75 / 117 | 0 / 0 | 0 / 0 | 0 / 0 |

Targeted discovery took 0.27 s and 0.39 s respectively. Total elapsed
disclosure review, including local verification outside model calls, was
112.36 s and 192.57 s. Jacobs and HEICO added six lookups to disclosure
review. The arms ran in separate sessions, and the start of the candidate
session overlapped local verification commands. Timings describe the
observed sessions and exclude server startup from lookup totals. The
comparison in the capture retains stage costs and reuse for every case.

## PowerShell capture and socket-blocked replay

Use Python 3.12.14 and zlib 1.3.2 from the repository root. The capture pins
the lookup revision, local model, and runtime in the approved brief. The
original inputs and independent review remain in [custody.zip](../custody.zip).
The passing [#141 capture](../interval-and-name-repair/captures.zip) supplies
the retained baseline records and timings.

```powershell
$python = '.venv/Scripts/python.exe'
$live = Join-Path build ('issue152-live-' + [guid]::NewGuid())
& $python scripts/compare_post_134_revenue_evidence.py $live --remaining-evidence
if ($LASTEXITCODE -ne 0) { throw 'Issue #152 annual revenue capture failed.' }
```

The [#152 capture](captures.zip) has SHA-256
`f5cf78b9ff51b05d88c248ed2817ab4fd8217da5ee64518134377bfba4d39ca1`.
It retains all requests, replies and reuse records, per-request and per-case
timings, 40 complete candidate records, the frozen score, and the comparison.
All 40 records, the frozen score, and the comparison reproduced byte for
byte from this archive with sockets blocked.

```powershell
$python = '.venv/Scripts/python.exe'
$evidence = 'artifacts/phase06/annual-lookup-evaluation/remaining-evidence'
$retained = Join-Path build ('issue152-retained-' + [guid]::NewGuid())
$replay = Join-Path build ('issue152-replay-' + [guid]::NewGuid())
Expand-Archive -LiteralPath "$evidence/captures.zip" -DestinationPath $retained
& $python scripts/compare_post_134_revenue_evidence.py $replay --remaining-evidence --replay $retained
if ($LASTEXITCODE -ne 0) { throw 'Issue #152 annual revenue replay failed.' }
```
