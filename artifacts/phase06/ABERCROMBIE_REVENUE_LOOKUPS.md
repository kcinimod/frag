# Abercrombie & Fitch reported consolidated revenue

Issue #82 verified the three annual net sales observations through the
standalone rules. The preserved #77 original has accession
`0001018840-25-000013` and SHA-256
`ea713b274b5faa0044061d90e4e11a3074255577de5b1b111822509f6dba17cc`.
The offline tests compare the amounts, dates, units, and original cell
positions against the separately archived independent review.

| Fiscal year | Reporting period | Weeks | Reported USD | Net sales cell | Fiscal label cell | Inline context |
| --- | --- | ---: | ---: | --- | --- | --- |
| FY2022 | 2022-01-30 to 2023-01-28 | 52 | 3,697,751,000 | Row 3, cell 14 | Row 2, cell 9 | `c-5` |
| FY2023 | 2023-01-29 to 2024-02-03 | 53 | 4,280,677,000 | Row 3, cell 10 | Row 2, cell 7 | `c-4` |
| FY2024 | 2024-02-04 to 2025-02-01 | 52 | 4,948,587,000 | Row 3, cell 6 | Row 2, cell 5 | `c-1` |

All statement cells are in table 88. The original HTML places the statement
issuer at line 8, character 977944, the combined operations and comprehensive
income heading at character 978122, and the thousands declaration at character
978342. The net sales row label is at row 3, cell 1. The cover FY2024 focus is
at line 8, character 278. The USD measure is at character 4614. The inline
contexts for FY2022, FY2023, and FY2024 start at characters 6227, 5964, and
5265, respectively. Each lookup citation reopens the corresponding fiscal
label, amount, and inline interval.

| Reopened disclosure | HTML line | Characters, end exclusive |
| --- | ---: | --- |
| Note 2 fiscal year rule and visible calendar table | 8 | 1325655–1332178 |
| Note 2 principles of consolidation | 8 | 1323864–1325498 |
| Note 2 U.S. GAAP and estimates | 8 | 1332178–1333475 |
| Note 2 USD reporting currency and translation | 8 | 1419985–1421132 |
| Note 2 net sales recognition, returns, discounts, gift cards, loyalty, royalties, and tax exclusions | 8 | 1443287–1449243 |
| Note 3 net sales disaggregation and gift card and loyalty contract liabilities | 8 | 1519875–1537166 |
| Note 17 segment attribution and net sales basis | 8 | 2136203–2140670 |

The three lookups have complete verification evidence. Growth comparison
compatibility remains unresolved. FY2021 returns a grounded abstention with
all three explicit statement labels. Synthetic variants exercise missing or
duplicate labels, conflicting or shortened inline periods, and missing,
conflicting, or inapplicable calendar and policy evidence. They withhold
affected amounts and report the specific evidence gap.

Run from the repository root in Windows PowerShell. These tests block sockets
and replay the serialized results through the existing lookup and citation
interfaces.

```powershell
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_abercrombie_revenue.py tests/test_opened_absent_periods.py
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_american_eagle_revenue.py tests/test_buckle_revenue.py tests/test_standalone_revenue_growth.py tests/test_revenue_selection.py
.venv/Scripts/python.exe -m mypy
```

The [#77 freeze, run, and score](FRESH_VERIFICATION_HOLDOUT.md) remain the
historical baseline.
