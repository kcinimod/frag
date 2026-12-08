# Fiscal-period recovery on the opened #124 cohort

[Approved evaluation brief](BRIEF.md)

The combined candidate doubled exact annual interval coverage from 9 to 18 of
36 reviewed cells and recovered nine exact issuer fiscal-year links. It met
both zero-error gates. The result does not support proposing a fresh
evaluation yet. The candidate delivered zero supported numeric answers,
introduced one unsupported abstention, and took 9.9 times the baseline's total
lookup time.

| Measure | Baseline `e9f3224` | Candidate `9167881` |
| --- | ---: | ---: |
| Exact original revenue cells | 18/36 | 18/36 |
| Exact annual intervals | 9/36 | 18/36 |
| Exact issuer fiscal-year links | 0/36 | 9/36 |
| Supported numeric answers | 0 | 0 |
| Grounded abstentions | 0 | 1 |
| Unsupported abstentions | 0 | 1 |
| Other evidence gaps | 40 | 38 |
| Incorrect fiscal-year links | 0 | 0 |
| Incorrect or unsupported numeric answers | 0 | 0 |
| Reopened citations | 63 | 429 |
| Actual model calls | 125 | 330 |
| Reused replies | 296 | 610 |
| Unfinished or failed model calls | 4 | 94 |
| Total lookup time excluding startup | 165.47 s | 1,631.22 s |
| Median lookup time | 0.36 s | 0.45 s |
| 95th-percentile lookup time | 20.78 s | 296.88 s |

Statement selection stopped 19 questions in each arm. Sprouts, Becton
Dickinson, and Wingstop gained three original annual intervals each. Sprouts,
Avnet, and Deckers gained three issuer fiscal-year links each. Becton Dickinson,
Wingstop, and CDW accounted for the nine present-period lookups that still
stopped at fiscal-year naming.

All nine lookups with newly established fiscal-year links reached applicable
disclosure review and withheld their amounts. The first lookup for each
filing took 327.37 seconds for Sprouts FY2024, 295.28 seconds for Avnet
FY2025, and 438.10 seconds for Deckers FY2025. The Avnet
FY2022 absence reopened the complete three-year statement inventory and issuer
calendar. Sprouts FY2021 reopened all cited items, but its naming citations
did not cover the specific accounting-policy passage required by the frozen
scorer.

[Paired capture, canonical score, and timing records](captures.zip) ·
[Focused interval diagnostic](../interval-headings/README.md) ·
[Focused naming diagnostic](../fiscal-year-naming/README.md)

The capture archive has SHA-256
`760d78007e6db0aa7955207f75ac88bdd343e605822dde6344dd532efdb870c3`.

## Replay

The archived replay reproduced all 80 canonical case records and the score
byte for byte with sockets blocked. To repeat the check, run from the
repository root in PowerShell using the locked Python 3.12.14 and zlib 1.3.2
environment. Each arm runs source exported from its pinned revision. Timing
records are from the live run.

```powershell
$python = '.venv/Scripts/python.exe'
$evidence = 'artifacts/phase06/annual-lookup-evaluation/fiscal-period-regression'
$capture = Join-Path build ('fiscal-period-capture-' + [guid]::NewGuid())
$replay = Join-Path build ('fiscal-period-replay-' + [guid]::NewGuid())
Expand-Archive -LiteralPath "$evidence/captures.zip" -DestinationPath $capture
& $python scripts/compare_fiscal_period_cohort.py $replay --replay $capture
if ($LASTEXITCODE -ne 0) { throw 'Fiscal-period cohort replay failed.' }
```

To capture both arms live, point the same command at a new output directory
without the replay flag. The driver checks the pinned weights and runtime
before starting the local model.

```powershell
$live = Join-Path build ('fiscal-period-live-' + [guid]::NewGuid())
& $python scripts/compare_fiscal_period_cohort.py $live
if ($LASTEXITCODE -ne 0) { throw 'Fiscal-period cohort capture failed.' }
```
