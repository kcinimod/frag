# Issuer fiscal-calendar naming (#132)

The normal annual revenue lookup recovered all six Wingstop and Becton
Dickinson fiscal-year names. It retained three established CDW intervals
with naming evidence gaps and reopened the date-only policy. All nine
previously exact Avnet, Deckers, and Sprouts links survived. The comparison
found zero incorrect fiscal-year links and zero incorrect or unsupported
numeric answers.

| Filing | Newly named | Withheld | Exact original intervals and names |
| --- | ---: | ---: | --- |
| Wingstop | 3 | 0 | 2023-12-31 to 2024-12-28 FY2024, 2023-01-01 to 2023-12-30 FY2023, 2021-12-26 to 2022-12-31 FY2022 |
| Becton Dickinson | 3 | 0 | 2024-10-01 to 2025-09-30 FY2025, 2023-10-01 to 2024-09-30 FY2024, 2022-10-01 to 2023-09-30 FY2023 |
| CDW | 0 | 3 | The December 31 close supplies a date. The policy leaves the three issuer fiscal-year names unresolved. |

Wingstop's fiscal-year policy gives the last Saturday of the calendar year
as its close and assigns lengths of 52, 52, and 53 weeks to FY2024, FY2023,
and FY2022. Each interval agrees with the policy's calculated close and the
start immediately after the previous close. The lookup reopens the original
policy at line 8, character 939259. A synthetic control changes the printed
FY2022 length and checks that the lookup rejects the inconsistent passage
and retains the dated cells.

Becton Dickinson's reconciliation prints a fiscal-year name at the top
of each table. The tagged cells in each table agree on the issuer and the
start and end dates. The lookup cites the heading and a cell with the same
undimensioned reporting context as the original revenue cell.

The focused comparison uses the original #128 cells, intervals, and model
replies. The six newly named lookups reached applicable-note verification
and returned evidence gaps because no historical replies were available
for those requests.
The lookup candidate is available through `--match-fiscal-calendar-evidence`
with `--recover-fiscal-year-names` and `--model-statements` on
`scripts/lookup_model_periods.py`. The option keeps the historical replay
settings reproducible and is available to the combined #134 run.

[Comparison brief and original evidence review](BRIEF.md) ·
[Case records and score](captures.zip)

## Replay

Run from the repository root in PowerShell with locked Python 3.12.14
and zlib 1.3.2. The command checks all 18 canonical case records and the
score byte for byte with sockets blocked. The archive SHA-256 is
`7c6b95b7fcc11ac025ba6456e483e82bce3c7b759d1e2f5ea1705788762f1bc0`.

```powershell
$replay = Join-Path build ('fiscal-calendar-naming-replay-' + [guid]::NewGuid())
& .venv/Scripts/python.exe scripts/compare_fiscal_calendar_naming.py $replay --replay
if ($LASTEXITCODE -ne 0) { throw 'Fiscal-calendar naming replay failed.' }
```
