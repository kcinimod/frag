# Align and Xylem issuer naming review (#144)

All six annual revenue lookups reopened the original consolidated revenue cell and
its annual interval. Each stopped at issuer fiscal-year naming before monetary or
applicable-note review. The original statement headers and the selected Inline
XBRL contexts identify the following dated observations.

| Filing | Requested year | Original interval | Printed amount | Physical value cell | Original value locator | Period header locators |
| --- | ---: | --- | ---: | --- | --- | --- |
| Align | 2022 | 2022-01-01 through 2022-12-31 | 3,734,635 | Table 27, row 4, cell 12 | `8:1001769` | `8:997868`, `8:999122` |
| Align | 2023 | 2023-01-01 through 2023-12-31 | 3,862,260 | Table 27, row 4, cell 8 | `8:1000864` | `8:997868`, `8:998766` |
| Align | 2024 | 2024-01-01 through 2024-12-31 | 3,999,012 | Table 27, row 4, cell 4 | `8:999959` | `8:997868`, `8:998410` |
| Xylem | 2022 | 2022-01-01 through 2022-12-31 | 5,522 | Table 37, row 5, cell 8 | `8:1677846` | `8:1670326`, `8:1671018` |
| Xylem | 2023 | 2023-01-01 through 2023-12-31 | 7,364 | Table 37, row 5, cell 5 | `8:1677202` | `8:1670326`, `8:1670780` |
| Xylem | 2024 | 2024-01-01 through 2024-12-31 | 8,562 | Table 37, row 5, cell 2 | `8:1676445` | `8:1670326`, `8:1670542` |

## Align

The cover at `8:141875` gives the December 31, 2024 close. The management
discussion at `8:616936` names a comparison of fiscal 2024 with fiscal 2023
and points to Results of Operations at `8:653530`. In that section, a dated
segment-revenue introduction at `8:659790` precedes Table 12. Its consolidated
total row at `8:688974` contains two comparison groups, 2024 with 2023 and
2023 with 2022. Their totals of 3,999.0, 3,862.3 and 3,734.6 in millions agree
with Table 27's printed thousands at Table 12's precision. The consolidated
revenue comparison at `8:705900` describes the rounded increase in 2024
versus 2023. The lease note at `8:1671533` repeats the first two rounded totals
and also contains deferred revenue balances with different dates.

These passages corroborate the comparative amounts and annual closes. The
named comparison points to an entire section and leaves the exact interval-to-name
assignments to be inferred from separately dated data. The 2022 comparative year
appears in a reference to the previous 10-K and among the date columns. Each
period still needs an explicit original assignment or naming convention
applicable to the consolidated column. The passage at `8:381141` gives the
June close of America’s ToothFairy’s FY2024, which applies to the supported
organization. [Preserved original filing](https://www.sec.gov/Archives/edgar/data/1097149/000109714925000012/algn-20241231.htm)

## Xylem

The cover at `8:336149` gives a December 31, 2024 close. The selected
consolidated statement prints December 31 and three date years. The backlog
discussion at `8:928259` and guarantee disclosure at `8:3546741` supply dated
balances. The acquisition passage at `8:2172806` supplies 2023 and 2022 dates
for a hypothetical combined entity. The original restructuring disclosure at
`8:3724523` uses a fiscal 2025 name in a forecast. None of these passages assigns
FY2022, FY2023, or FY2024 to its exact consolidated revenue interval. All three
still require an issuer assignment or naming convention. [Preserved original filing](https://www.sec.gov/Archives/edgar/data/1524472/000152447225000013/xyl-20241231.htm)

## Offline review

The six [#141 case records](../interval-and-name-repair/captures.zip) supply
the exact model requests and replies and reopen all 18 emitted dated-cell
citations. [Custody](../custody.zip) retains the original SEC filing bytes and
hashes. The retained model nominates Align’s dated segment introduction and
Xylem’s dated backlog discussion as naming evidence. Both nominations are
rejected. The [synthetic positive control](synthetic-assignment.json.gz) keeps
the same revenue cell and introduces an explicit FY2024 assignment. Its retained
case reopens the synthetic citation and reaches monetary review. The control
stops there because it supplies no monetary claims.

Run from the ticket or integration worktree under the project’s `build` directory.

```powershell
$env:PYTHONPATH = (Resolve-Path src).Path
../../.venv/Scripts/python.exe -c "import sys; sys.path.insert(0, 'artifacts/phase06'); from revenue_extraction_fresh_replay import block_sockets; import pytest; sys.addaudithook(block_sockets); raise SystemExit(pytest.main(['-q', '-p', 'no:cacheprovider', 'tests/test_align_xylem_naming.py']))"
```

Expect nine passing checks. The six original outcomes match their full #141
records, and the positive control matches its retained case, including the
monetary-review request and the reopened naming citation.
