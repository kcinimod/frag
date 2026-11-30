# American Eagle Outfitters reported consolidated revenue

Issue #81 verified the three annual observations in the opened 10-K through
standalone rules. The original from the #77 runner archive has accession
`0000950170-25-042746` and SHA-256
`6bce6ab062d0f9613b48199beecb3059a4c8998ffce281998fabb71588afbdb5`.
The regression tests use the separately archived independent review to check
reported amounts, dates, and original cell positions.

| Fiscal year | Reporting period | Weeks | Reported USD | Amount cell | Month/day and year cells |
| --- | --- | ---: | ---: | --- | --- |
| FY2022 | 2022-01-30 to 2023-01-28 | 52 | 4,989,833,000 | Row 8, cell 12 | Row 6, cell 9 and row 7, cell 9 |
| FY2023 | 2023-01-29 to 2024-02-03 | 53 | 5,261,770,000 | Row 8, cell 8 | Row 6, cell 6 and row 7, cell 6 |
| FY2024 | 2024-02-04 to 2025-02-01 | 52 | 5,328,652,000 | Row 8, cell 4 | Row 6, cell 3 and row 7, cell 3 |

All cells are in table 34 of the Consolidated Statements of Operations. The
heading starts at HTML line 4813, character 3. The row label is at row 8,
cell 1, and the unit header at row 7, cell 1 declares thousands. The cover
fiscal year focus is FY2024 at line 11, character 545. The original revenue
cells, both header cells per year, the USD measure, and the inline reporting
interval reopen in the revenue citation. The FY2022, FY2023, and FY2024
inline contexts begin at HTML line 11, characters 5495, 56846, and 37400,
respectively.

| Note 2 disclosure reopened for each lookup | HTML line | Characters, end exclusive |
| --- | ---: | --- |
| Fiscal year rule and the three historical periods | 7101 | 3352–4590 |
| Consolidation and intercompany eliminations | 7101 | 753–3130 |
| U.S. GAAP and accounting estimates | 7101 | 4814–5967 |
| USD reporting currency and foreign currency translation | 7105 | 8406–10438 |
| Co-branded and private label credit card revenue | 7139 | 3164–4475 |
| Customer loyalty points and deferred revenue | 7139 | 4731–7649 |
| Sales return reserve | 7139 | 8350–9665 |
| ASC 606, retail and online recognition, shipping, taxes, royalties, loyalty, and service revenue | 7262 | 4316–7031 |

The three lookups have no remaining evidence gaps. Growth comparison
compatibility for this filing remains open. FY2021 returns a grounded
abstention that reopens the fiscal focus, statement heading, revenue label,
and all six split date cells. Synthetic controls withhold revenue when
headers are missing, shifted, or conflicting, when the inline scale
disagrees with the statement, or when calendar or accounting evidence is
missing, conflicts, or fails to apply to the year.

Run these commands from the repository root in Windows PowerShell. The
focused tests block sockets and replay each serialized answer and its
original evidence through the existing filing interfaces.

```powershell
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_american_eagle_revenue.py tests/test_opened_absent_periods.py
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_buckle_revenue.py tests/test_fiscal_calendar_revenue.py tests/test_standalone_revenue_growth.py tests/test_revenue_selection.py
.venv/Scripts/python.exe -m mypy
```

The [#77 freeze, run, and score](FRESH_VERIFICATION_HOLDOUT.md) remain the
historical baseline.
