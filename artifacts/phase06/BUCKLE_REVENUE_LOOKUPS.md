# Buckle reported consolidated revenue

Issue #79 verified all three displayed annual net sales observations through
standalone rules selection on the opened Buckle 10-K. The preserved original
is accession `0000885245-25-000052`, SHA-256
`d7821d197801d0f5693583f4e828d206981fdd2132cfd9ca99f3da714294d0a0`.
The runner archive supplies the original. The independent #77 review
supplies expected values and positions for assertions.

| Fiscal year | Reporting period | Weeks | Reported USD | Original amount cell | Inline context |
| --- | --- | ---: | ---: | --- | --- |
| FY2022 | 2022-01-30 to 2023-01-28 | 52 | 1,345,187,000 | Table 14, row 6, cell 11 | `c-7` |
| FY2023 | 2023-01-29 to 2024-02-03 | 53 | 1,261,102,000 | Table 14, row 6, cell 7 | `c-6` |
| FY2024 | 2024-02-04 to 2025-02-01 | 52 | 1,217,689,000 | Table 14, row 6, cell 3 | `c-1` |

The Consolidated Statements of Income report the row in thousands.
The annual date cells are in table 14, row 4, cells 6, 4, and 2 for
FY2022, FY2023, and FY2024 respectively. The filing fiscal year focus is
FY2024 at line 8, character 177. Note A defines the fiscal label as the
calendar year in which the period begins and the year-end as the Saturday
nearest January 31. The displayed ends, inline starts and ends, and
disclosed week counts agree.

| Disclosure reopened for each lookup | HTML line 8 characters, end exclusive |
| --- | --- |
| Note A fiscal calendar and three dated periods | 669492–670440 |
| Note A consolidation and intercompany eliminations | 673799–674326 |
| Note A U.S. GAAP accounting basis | 697497–698308 |
| Note A store, online, and layaway recognition, shipping fees, gift card redemption and breakage, and sales tax exclusion | 674526–676609 |
| Note A estimated merchandise returns | 676665–677735 |
| Note A rewards redemptions and accruals | 677807–679397 |
| Note M revenue channels and fiscal-year coverage for net sales | 942974–945330 |

There are no remaining evidence gaps for the three original lookups. FY2021
returns a grounded abstention that reopens the statement heading, net sales
row label, fiscal focus, and all three annual headers. The synthetic controls
withhold the affected amount when the calendar is missing, the week count
conflicts, the rewards policy lacks the netting basis, or the revenues note
is missing, conflicts with Note A, or omits the requested year. Comparison
compatibility remains open for Buckle.

Run from the repository root in Windows PowerShell. The tests block sockets,
rebuild standalone evidence from the original, and replay the serialized
lookup records through the existing filing interface.

```powershell
.venv/Scripts/python.exe -m pytest -q tests/test_buckle_revenue.py tests/test_opened_absent_periods.py
.venv/Scripts/python.exe -m pytest -q tests/test_fiscal_calendar_revenue.py tests/test_standalone_revenue_growth.py tests/test_revenue_selection.py
.venv/Scripts/python.exe -m mypy
.venv/Scripts/python.exe -m pytest -q
```

The published [#77 freeze, run, and score](FRESH_VERIFICATION_HOLDOUT.md)
remain the historical baseline.
