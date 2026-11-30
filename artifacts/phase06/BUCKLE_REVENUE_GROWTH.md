# Buckle reported consolidated net sales growth

Issue #84 uses the [original pinned by #79](BUCKLE_REVENUE_LOOKUPS.md),
Buckle's FY2024 Form 10-K, accession `0000885245-25-000052` and SHA-256
`d7821d197801d0f5693583f4e828d206981fdd2132cfd9ca99f3da714294d0a0`.
The offline tests read the original from the #77 runner archive and build
ordinary standalone evidence. The separate scorer archive supplies expected
observations for assertions.

| Prior → current | Verified prior USD | Verified current USD | Fiscal weeks | Absolute change USD | Reported growth | Decision |
| --- | ---: | ---: | --- | ---: | ---: | --- |
| FY2022 → FY2023 | 1,345,187,000 | 1,261,102,000 | 52 → 53 | −84,085,000 | −6.25% | Compatible as reported |
| FY2023 → FY2024 | 1,261,102,000 | 1,217,689,000 | 53 → 52 | −43,413,000 | −3.44% | Compatible as reported |

The Consolidated Statements of Income, table 14, row 6, cells 11, 7, and
3, report USD thousands on the same consolidated net sales basis. Their
inline contexts establish consecutive annual periods. Note A establishes
U.S. GAAP, consolidation with intercompany eliminations, net sales recognition,
estimated returns, rewards, and the fiscal calendar. Note M applies the
net sales disclosure to all three fiscal years.

| Original disclosure | HTML line 8 characters, end exclusive |
| --- | --- |
| Note A fiscal calendar and period lengths | 669492–670440 |
| Note M net sales and fiscal-year coverage | 942974–945330 |
| Item 7 results table with both reported declines | 347826–353866 |
| Item 7 FY2023 versus FY2022 cross-reference | 388303–389057 |
| Item 7 FY2024 versus FY2023 discussion | 381644–382986 |

Item 7's results table reports declines of 6.3% and 3.4% at one decimal
place. Its FY2023 versus FY2022 subsection refers to the prior 10-K for the
longer discussion. Its FY2024 versus FY2023 subsection explains that the
shorter fiscal year contributed to the decline in total net sales and presents
a separate comparable-store measure. The replay calculates growth from the
full reported annual amounts. Independent subtraction and division produce
−6.25080379% and −3.44246540% before rounding to two decimal places. The
subtraction step records the exact absolute change.

Both equal-length requests abstain with the two verified companion amounts,
the applicable Note A week counts, and the original inline interval endpoints.
Synthetic variants with a conflicting discussion date, conflicting amount,
or explicit comparison conflict withhold the affected growth while preserving
all three lookups. The unmodified FY2021 lookup remains a grounded absence.

Run from the repository root in Windows PowerShell. The regression commands
block sockets, reopen the citations from the local original, and replay
serialized records through the existing revenue interface.

```powershell
.venv/Scripts/python.exe -m pytest -q tests/test_buckle_revenue.py tests/test_opened_absent_periods.py tests/test_standalone_revenue_growth.py -p no:cacheprovider
.venv/Scripts/python.exe -m mypy
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider
```
