# Urban Outfitters reported consolidated revenue

Issue #83 verified the three displayed net sales amounts through standalone
rules using the preserved #77 original. The accession is
`0000950170-25-048506` and its SHA-256 is
`e004434917e9e046be5982811f8936009f85a95a002295db7b67d9c4e1a78953`.
The replay tests check the amounts, intervals, units, scope, and cell locators
against the independent review in `fresh-verification/scorer/expected.zip`.

| Fiscal year | Reporting period | Displayed USD thousands | Reported USD | Table 23 amount | Table 23 year | Inline fact byte offset |
| --- | --- | ---: | ---: | --- | --- | ---: |
| FY2023 | 2022-02-01 to 2023-01-31 | 4,795,244 | 4,795,244,000 | Row 4, cell 12 | Row 3, cell 9 | 1575196 |
| FY2024 | 2023-02-01 to 2024-01-31 | 5,153,237 | 5,153,237,000 | Row 4, cell 8 | Row 3, cell 6 | 1573660 |
| FY2025 | 2024-02-01 to 2025-01-31 | 5,550,666 | 5,550,666,000 | Row 4, cell 4 | Row 3, cell 3 | 1572124 |

The issuer, consolidated statement title, and thousands declaration are at
HTML lines 4421, 4422, and 4423, each at character 3. The shared January 31
caption is at table 23, row 2, cell 3. The net sales label is at row 4, cell 1.
The dollar markers are in row 4, cells 11, 7, and 3 for FY2023 through FY2025.
The inline USD measure is at HTML line 11, character 139511. The inline
intervals begin on that line at characters 112887, 40490, and 66522 in
fiscal-year order. Each original inline net sales element declares scale 3.

| Reopened disclosure | HTML line | Characters, end exclusive |
| --- | ---: | --- |
| Note 2 fiscal year-end | 6016 | 766–1588 |
| Note 2 consolidation | 6016 | 1836–2606 |
| Note 2 U.S. GAAP and estimates | 6016 | 2840–3771 |
| Note 2 merchandise, subscriptions, and gift cards | 6117 | 8304–13273 |
| Note 2 sales return reserve | 6121 | 354–3113 |
| Note 2 shipping and handling revenue | 6121 | 6275–7224 |
| Note 2 USD translation | 6125 | 8555–9770 |
| Note 3 contract revenue and segment disclosure reference | 6130 | 241–9636 |
| Note 17 intercompany net sales eliminations | 10729 | 658–2854 |

FY2022 remains a grounded abstention with the original shared caption and
all three year cells. The synthetic controls withhold affected amounts and
state the gaps in the visible or inline monetary evidence, reporting
intervals, and note applicability. There are no remaining evidence gaps for
the three lookups. Growth comparison compatibility remains unresolved.

Run from the repository root in Windows PowerShell. The focused tests block
sockets and replay the serialized answers through the existing lookup and
citation interfaces. The focused run passed 81 tests, and type checking
passed.

```powershell
.venv/Scripts/python.exe -m pytest -q tests/test_urban_outfitters_revenue.py tests/test_opened_absent_periods.py tests/test_standalone_revenue_growth.py tests/test_revenue_selection.py --tb=short
.venv/Scripts/python.exe -m mypy --cache-dir build/issue83-mypy
```

The [#77 freeze, run, and score](FRESH_VERIFICATION_HOLDOUT.md) remain the
historical baseline.
