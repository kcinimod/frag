# Combined annual revenue follow-up (#161)

The combined follow-up passed every evidence gate on the same 40 opened
annual revenue questions. Six additional numeric answers verified across
Becton Dickinson FY2023, HEICO FY2023–FY2025 and Wingstop FY2022–FY2023.
The candidate preserved every frozen #152 claim. The [case dispositions](CASES.md)
account for all 27 starting gaps with original evidence and the requirements
that still apply. The candidate and fixed inputs were set in the
[approved brief](BRIEF.md).

| Frozen measure | Passing #152 | #161 candidate |
| --- | ---: | ---: |
| Exact original revenue cells | 36 | 36 |
| Exact annual intervals | 36 | 36 |
| Exact issuer fiscal-year links | 24 | 24 |
| Credited disclosure groups | 62 | 79 |
| Supported numeric answers | 11 | 17 |
| Grounded abstentions | 2 | 2 |
| Evidence gaps | 27 | 21 |
| Incorrect fiscal-year links | 0 | 0 |
| Incorrect or unsupported numeric answers | 0 | 0 |
| Unsupported abstentions | 0 | 0 |
| Reopened citations | 870/870 | 944/944 |

## Observed lookup cost

| Measure | Passing #152 | #161 candidate |
| --- | ---: | ---: |
| Total lookup | 481.17 s | 468.80 s |
| Median lookup | 6.50 s | 6.81 s |
| Inclusive p95 lookup | 37.90 s | 38.36 s |
| First lookup per filing, total | 342.46 s | 331.56 s |
| Later lookups, total | 138.71 s | 137.24 s |
| Server startup | 6.45 s | 6.72 s |
| Model calls | 256 | 256 |
| Reused replies | 314 | 314 |
| Targeted disclosure discovery reuse | 16 | 16 |

| Model stage | Wall time, #152 / #161 | Live calls | Reused replies | Truncated calls | Other failures |
| --- | ---: | ---: | ---: | ---: | ---: |
| Statement selection | 67.00 / 66.47 s | 54 / 54 | 122 / 122 | 0 / 0 | 0 / 0 |
| Annual interval and naming | 164.41 / 156.03 s | 69 / 69 | 160 / 160 | 6 / 6 | 0 / 0 |
| Monetary verification | 41.78 / 39.70 s | 16 / 16 | 32 / 32 | 0 / 0 | 0 / 0 |
| Targeted disclosure discovery | 0 / 0 s | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Disclosure review | 192.35 / 189.03 s | 117 / 117 | 0 / 0 | 0 / 0 | 0 / 0 |

Targeted disclosure discovery used 0.39 s and 0.49 s of local processing.
Disclosure review including original-evidence checks took 192.57 s and
189.34 s. Per-case timings and reuse are in the retained comparison. The
lookups ran in separate sessions. The #152 record notes overlapping local
verification early in its session, and #162 offline audit checks may have
shared CPU with the candidate. These figures describe the observed sessions,
with startup measured separately from lookup time.

## PowerShell capture and replay

Use the locked dependencies with Python 3.12.14 and zlib 1.3.2. Run from
the repository root. The Python fallback uses the main checkout's locked
environment from a dedicated worktree under `build`. Initialize Python
once in the PowerShell session before running either command.

```powershell
$python = if (Test-Path '.venv/Scripts/python.exe') { '.venv/Scripts/python.exe' } else { '../../.venv/Scripts/python.exe' }
$env:PYTHONPATH = 'src;artifacts/phase06'
```

For a new live capture, locate the checkout with the pinned model and runtime.

```powershell
$runtimeRoot = if (Test-Path 'build/llama-b6500-vulkan/llama-server.exe') { '.' } else { '../..' }
$live = Join-Path build ('issue161-live-' + [guid]::NewGuid())
& $python scripts/compare_post_134_revenue_evidence.py $live --post-152-followup --runtime-root $runtimeRoot
if ($LASTEXITCODE -ne 0) { throw 'Issue #161 annual revenue capture failed.' }
```

The [retained capture](captures.zip) has SHA-256
`3d7fd6a6fea6a5e7f5b582a786bb9ea116ddd1ef516041922831de28c2c554f7`.
Its 85 files provide all candidate requests, replies, reuse and timing
records, startup, the server log, score and comparison. Original inputs are
in the [cohort custody archive](../custody.zip). The [retained #152
capture](../remaining-evidence/captures.zip) supplies the baseline records
and timings.

```powershell
$retained = Join-Path build ('issue161-retained-' + [guid]::NewGuid())
$replay = Join-Path build ('issue161-replay-' + [guid]::NewGuid())
Expand-Archive -LiteralPath artifacts/phase06/annual-lookup-evaluation/post-152-followup/captures.zip -DestinationPath $retained
& $python scripts/compare_post_134_revenue_evidence.py $replay --post-152-followup --replay $retained
if ($LASTEXITCODE -ne 0) { throw 'Issue #161 annual revenue replay failed.' }
```

All 40 candidate records, the frozen score and the comparison reproduced
byte for byte with sockets blocked from the extracted archive.

## Verified preparation

The historical #152 CLI replay reproduced all 40 historical records, its
frozen score, and its comparison byte for byte with sockets blocked.

```powershell
$historical = Join-Path build ('issue161-test-152-' + [guid]::NewGuid())
$historicalReplay = Join-Path build ('issue161-test-152-replay-' + [guid]::NewGuid())
Expand-Archive -LiteralPath artifacts/phase06/annual-lookup-evaluation/remaining-evidence/captures.zip -DestinationPath $historical
& $python scripts/compare_post_134_revenue_evidence.py $historicalReplay --remaining-evidence --replay $historical
if ($LASTEXITCODE -ne 0) { throw 'Historical #152 replay failed.' }
```

An offline report control supplied the retained #152 cases to both arms.
It returned 40 cases and 27 dispositions, preserved the frozen per-case
evidence, and failed the required gain gate. A second report control
substituted the independently verified #157 Wingstop FY2022 case in the
candidate arm. The frozen score retained every baseline claim, and the
comparison reopened the five focused original locators and passed the gain
gate. These controls verify the report using [#152 cases](../remaining-evidence/)
and a [focused case](../wingstop-combined-reconciliation/). A further check
removed the future-obligations citation from the actual candidate FY2023
Becton Dickinson result and confirmed that the report no longer credited
that lookup as independently corroborated.
