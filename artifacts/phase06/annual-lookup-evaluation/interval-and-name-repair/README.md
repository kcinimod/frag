# Annual interval and fiscal-year naming repair (#141)

The focused regression exercises the normal annual revenue lookup with
the six Becton Dickinson and Jacobs questions and their retained
[#134](../combined-gap-recovery/README.md) and
[#140](../post-134-evidence-recovery/README.md) records. This check uses
retained and authored replies at the local model boundary.

| Check | Observed result |
| --- | --- |
| Becton Dickinson FY2023–FY2025 | All three original revenue cells and issuer names reopen. Each citation includes the shared September 30 heading and its own Table 39 year cell. Each interval begins October 1 of the prior year. |
| Becton Dickinson heading and tagged start controls | The lookup retains the dated cell and reports an interval gap for missing headings, a neighboring year cell, a conflicting close, and a conflicting tagged start. |
| Becton Dickinson review boundary | The three cases reach applicable-note review on the same original revenue cells as #134. The focused controls withhold the amounts pending disclosure verification. |
| Jacobs FY2023–FY2025 | All three dated cells reopen with the issuer's Friday-closest-to-September-30 policy. The original SpinCo divestiture passage leaves the fiscal-year names unresolved. Each request stops before monetary and applicable-note review. |
| Jacobs naming controls | A direct name and an ordered name-to-date assignment establish the expected intervals. Conflicting names leave a specific evidence gap and stop before monetary review. These controls use labeled synthetic derivatives. |

Run the focused checks from the repository root in PowerShell.

```powershell
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_model_periods.py -k 'becton_dickinson_lookup or jacobs_lookup or cava_lookup_keeps'
.venv/Scripts/python.exe -m mypy --cache-dir build/issue141-mypy
```

The focused check passed all 18 cases, including the two CAVA supported
answers affected in the initial live run. Type checking passed for 86
source files.

## Initial live comparison

The initial run restored all three Becton Dickinson intervals and names.
Each Becton Dickinson case reached applicable-note review and gained
four credited disclosure groups. All three Jacobs cases retained the
correct dated cells and stopped at issuer naming. Jacobs FY2025 made no
monetary or applicable-note requests.

The run missed the preservation gates. CAVA FY2022 lost its name in all
three CAVA records and stopped before monetary review for the FY2022
question. The FY2023 answer used the correct observation and amount.
It lost the independently reviewed naming citation and the scorer marked
it unsupported. The follow-up revision verifies both coordinated
name-to-date pairs under the shared annual-period phrase.

| Measure | #134 | #140 | #141 initial |
| --- | ---: | ---: | ---: |
| Exact original cells | 36/36 | 36/36 | 36/36 |
| Exact annual intervals | 24/36 | 33/36 | 36/36 |
| Exact issuer fiscal-year links | 18/36 | 18/36 | 20/36 |
| Credited disclosure groups | 29/120 | 47/120 | 55/120 |
| Supported numeric answers | 1 | 6 | 4 |
| Grounded abstentions | 2 | 2 | 2 |
| Incorrect fiscal-year links | 0 | 3 | 0 |
| Incorrect or unsupported numeric answers | 0 | 0 | 1 |
| Unsupported abstentions | 0 | 0 | 0 |
| Reopened citations | 532/532 | 427/427 | 570/570 |
| Lookup total | 442.79 s | 456.09 s | 378.55 s |
| First lookup per filing, total | 360.00 s | 379.76 s | 295.73 s |
| Later lookups, total | 82.78 s | 76.33 s | 82.82 s |
| Median lookup | 4.14 s | 4.09 s | 4.00 s |
| Inclusive p95 lookup | 33.34 s | 35.68 s | 25.63 s |

The arms ran in separate sessions. Lookup timing excludes server startup.
The comparison JSON in the [initial capture](initial-captures.zip)
contains per-case changes and stopping points, stage wall time, model
calls, reply reuse, truncations, and failures. The original source bytes
and independent review remain in [custody.zip](../custody.zip).

The initial capture SHA-256 is
`ff639a110917fc441a68685e70d612af94dd9e732931777b45c7de61fb936c31`.
All 40 initial candidate records, the frozen score, and the comparison
replayed byte for byte with sockets blocked.

## PowerShell capture and replay

Use Python 3.12.14 and zlib 1.3.2 from the repository root.

```powershell
$python = '.venv/Scripts/python.exe'
$live = Join-Path build ('issue141-live-' + [guid]::NewGuid())
$revision = '89cbc1cc08f383bef24bfc304619865174325c87'
& $python scripts/compare_post_134_revenue_evidence.py $live --repair-revision $revision
if ($LASTEXITCODE -ne 0) { throw 'Issue #141 annual revenue capture failed.' }
```

```powershell
$python = '.venv/Scripts/python.exe'
$evidence = 'artifacts/phase06/annual-lookup-evaluation/interval-and-name-repair'
$retained = Join-Path build ('issue141-retained-' + [guid]::NewGuid())
$replay = Join-Path build ('issue141-replay-' + [guid]::NewGuid())
$revision = '89cbc1cc08f383bef24bfc304619865174325c87'
Expand-Archive -LiteralPath "$evidence/initial-captures.zip" -DestinationPath $retained
& $python scripts/compare_post_134_revenue_evidence.py $replay --replay $retained --repair-revision $revision
if ($LASTEXITCODE -ne 0) { throw 'Issue #141 annual revenue replay failed.' }
```
