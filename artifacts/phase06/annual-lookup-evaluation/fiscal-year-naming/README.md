# Original issuer fiscal-year naming (#127)

The focused comparison established **15 of 18 exact fiscal-year links**, up
from six. It found zero incorrect links and zero incorrect or unsupported
numeric answers. All six lookups withheld a numeric answer. The comparison
held the original cells and annual interval citations fixed. New live calls
were limited to naming evidence, with newly reachable monetary or disclosure
requests left unavailable when they had no matching retained reply.
[Approved brief](BRIEF.md) · [Score and reopened original passages](live/score.json)

| Filing | Exact links before | Exact links after | Accepted interval ends and issuer names |
| --- | ---: | ---: | --- |
| Avnet | 0/3 | 3/3 | 2025-06-28 FY2025, 2024-06-29 FY2024, 2023-07-01 FY2023 |
| Deckers | 0/3 | 3/3 | 2025-03-31 FY2025, 2024-03-31 FY2024, 2023-03-31 FY2023 |
| CDW | 0/3 | 0/3 | 2024-12-31, 2023-12-31, 2022-12-31 remain unnamed |
| Sprouts | 0/3 | 3/3 | 2024-12-29 FY2024, 2023-12-31 FY2023, 2023-01-01 FY2022 |
| CrowdStrike | 3/3 | 3/3 | 2025-01-31 FY2025, 2024-01-31 FY2024, 2023-01-31 FY2023 |
| Dollar Tree | 3/3 | 3/3 | 2025-02-01 FY2024, 2024-02-03 FY2023, 2023-01-28 FY2022 |

Avnet's accounting policy at line 48, character 3109 names fiscal 2025,
2024, and 2023 as 52-week years ending on the Saturday closest to June 30.
The candidate reopened that passage for all three cells. Each assigned name
had the stated week count, the computed closing date, and a tagged start one
day after the previous computed close. The ledger retains all three rejected
date-fragment nominations.

Deckers defines all three dates and issuer names in its introduction at line
8, character 205969 and in the accounting policy at line 8, character 1414829.
CDW's fiscal-year policy at line 8, character 1266376 gives a recurring
December 31 close. It supplies no separate fiscal-year names for the three
original intervals. The ledger retains the dated cells and rejected date
fragments. Sprouts cites line 8, character 470643, including the explicit
FY2022 link to January 1, 2023. CrowdStrike retains the discrepancy between
its original FY2025 naming evidence and the cover's 2024 tag.

Authored lookup controls verify that a missing name, a calendar policy with
an incompatible weekday, and a conflicting issuer name all withhold the
fiscal-year link while retaining the original dated revenue cell.

## Replay

Run from the repository root in PowerShell with the locked Python 3.12.14
and zlib 1.3.2. The comparison replays six retained cases and the score byte
for byte with sockets blocked. The live command checks the pinned model
weights and runtime before creating new captures.

```powershell
$python = '.venv/Scripts/python.exe'
$evidence = 'artifacts/phase06/annual-lookup-evaluation/fiscal-year-naming'
$replay = Join-Path build ('fiscal-year-naming-replay-' + [guid]::NewGuid())
& $python scripts/compare_fiscal_year_naming.py $replay --replay "$evidence/live"
& $python -m pytest -p no:cacheprovider -q tests/test_model_periods.py -k 'recovers_avnet or withholds_avnet or calendar_convention'
$capture = Join-Path build ('fiscal-year-naming-live-' + [guid]::NewGuid())
& $python scripts/compare_fiscal_year_naming.py $capture --live
```
