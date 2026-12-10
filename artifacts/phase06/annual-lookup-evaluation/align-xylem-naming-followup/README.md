# Align and Xylem issuer naming follow-up (#155)

The six filing-scoped lookups reproduce the retained #152 cases exactly.
Each reopens the original consolidated revenue cell and annual interval.
Each stops at issuer fiscal-year naming, recorded as `extraction_gap`.
Monetary and applicable-note review were not reached. Each interval still
requires an issuer assignment or an applicable naming convention. [#152
capture](../remaining-evidence/captures.zip) · [Original filing custody](../custody.zip)

| Lookup | Consolidated reporting interval | Printed amount | Physical cell | Value locator | Annual heading locators |
| --- | --- | ---: | --- | --- | --- |
| ALGN-2022 | 2022-01-01 to 2022-12-31 | 3,734,635 | Table 27, row 4, cell 12 | `8:1001769` | `8:997868`, `8:999122` |
| ALGN-2023 | 2023-01-01 to 2023-12-31 | 3,862,260 | Table 27, row 4, cell 8 | `8:1000864` | `8:997868`, `8:998766` |
| ALGN-2024 | 2024-01-01 to 2024-12-31 | 3,999,012 | Table 27, row 4, cell 4 | `8:999959` | `8:997868`, `8:998410` |
| XYL-2022 | 2022-01-01 to 2022-12-31 | 5,522 | Table 37, row 5, cell 8 | `8:1677846` | `8:1670326`, `8:1671018` |
| XYL-2023 | 2023-01-01 to 2023-12-31 | 7,364 | Table 37, row 5, cell 5 | `8:1677202` | `8:1670326`, `8:1670780` |
| XYL-2024 | 2024-01-01 to 2024-12-31 | 8,562 | Table 37, row 5, cell 2 | `8:1676445` | `8:1670326`, `8:1670542` |

## Original naming evidence

Align's MD&A at `8:616936` names a fiscal 2024 and fiscal 2023 management
comparison and directs the reader to Results of Operations. A separate
sentence directs the reader to a prior report for the comparison involving
2022. The dated segment-revenue introduction at `8:659790` and Table 12
total cells at `8:689574`, `8:690382`, and `8:693468` corroborate the
consolidated comparison at million-dollar presentation precision. Table 12
prints date years and its total cells carry no tagged link to a fiscal-year
name. The lease note at `8:1671533` connects recognized revenue to dated
contexts. The stock-award discussion at `8:1879828` refers to a trading
day. The cover at `8:141875` establishes a fiscal close. These sources
leave open which explicit issuer name governs each exact statement
interval. [Prior #144 review](../align-xylem-naming-review/README.md)

Xylem's cover at `8:336149` and Table 37 give the annual closing date.
The backlog at `8:928259` and guarantees at `8:3546741` are dated
balances. The acquisition passage at `8:2172806` presents hypothetical
combined results assuming a different acquisition date. The restructuring
passage at `8:3724523` describes fiscal 2025 in a forecast. The original
document fiscal-year focus tag for each issuer corroborates the current
annual context. The approved naming policy requires original assignment
evidence beyond the cover tag. [Prior #144 review](../align-xylem-naming-review/README.md)

## Synthetic controls and offline replay

The synthetic variants append one labeled review passage to the Xylem
source at a time, preserve the original statement coordinates and track the
parent filing hash. The model boundary supplies the nomination and a scripted
classification if requested. The issuer's explicit current-year assignment
reopens its naming citation and reaches monetary review, including when it
appears in the second sentence of a paragraph. The issuer's parenthetical
and ordered date lists also reach monetary review. The synthetic reply
supplies no monetary evidence, so the amount remains withheld. The
transaction date and the acquired company's direct and date-list
assignments leave the dated consolidated cell available and stop at issuer
naming. A preceding sentence that assigns the following dates to an
acquired company also blocks an unqualified date statement. An explicit
issuer assignment in the same paragraph reaches monetary review. The
acquired-company controls reproduce incorrect fiscal-year links before
the scope check covers the whole assignment.

All original requests, replies and offline case records remain in the
retained #152 archive. The eleven [synthetic control records](synthetic-controls.json.gz)
retain the scripted requests and replies, decisions, citations and outcomes.
No live inference was needed.

Run from the checkout with the locked dependencies available. This command
blocks sockets and checks the full six #152 case records, eleven synthetic
records and the prior #144 evidence review.

```powershell
$python = if (Test-Path .venv/Scripts/python.exe) { '.venv/Scripts/python.exe' } else { '../../.venv/Scripts/python.exe' }
$env:PYTHONPATH = 'src;artifacts/phase06'
& $python -B -c "import sys; from revenue_extraction_fresh_replay import block_sockets; import pytest; sys.addaudithook(block_sockets); raise SystemExit(pytest.main(['-q', '-p', 'no:cacheprovider', 'tests/test_align_xylem_naming.py', 'tests/test_align_xylem_naming_followup.py']))"
```

Expect 27 passing checks. There is no UI change to review.
