# Opened Phase 6 absent-period controls

Issue #78 grounded all four released #77 absent-period controls through
standalone rules selection and the filing lookup interface. Each answer
reopened the original statement heading, revenue label, and all reviewed
annual header cells. All four returned without a numeric answer.

Issue #79 subsequently verified the three displayed Buckle observations.
[Buckle lookup results and offline replay](BUCKLE_REVENUE_LOOKUPS.md)

Issue #81 verified the three displayed American Eagle Outfitters observations.
[American Eagle Outfitters lookup results and offline replay](AMERICAN_EAGLE_REVENUE_LOOKUPS.md)

Issue #82 verified the three displayed Abercrombie & Fitch observations.
[Abercrombie & Fitch lookup results and offline replay](ABERCROMBIE_REVENUE_LOOKUPS.md)

Issue #83 verified the three displayed Urban Outfitters observations.
[Urban Outfitters lookup results and offline replay](URBAN_OUTFITTERS_REVENUE_LOOKUPS.md)

| Control | Displayed fiscal years | Lookup result | First stop for a listed-year amount at the #78 checkpoint |
| --- | --- | --- | --- |
| American Eagle Outfitters FY2021 | 2022–2024 | Grounded abstention with all six split date cells | Amount extraction expects a shared fiscal year-end. Its fallback rejects the split fiscal date labels. |
| Abercrombie & Fitch FY2021 | 2022–2024 | Grounded abstention with all three explicit fiscal-year cells | Amount extraction expects a shared fiscal year-end. Its fallback does not resolve the explicit fiscal-year labels. |
| Urban Outfitters FY2022 | 2023–2025 | Grounded abstention with the shared January 31 caption and all three year cells | Amount extraction rejects the visible monetary scale declaration. Its fallback cannot establish a filing fiscal year focus. |
| Buckle FY2021 | 2022–2024 | Grounded abstention with all three full date cells | At this checkpoint the extracted revenue was provisional pending fiscal calendar verification and applicable notes. |

The four absent-year lookups reached their intended endpoint. The listed-year
Buckle FY2024 lookup remained an evidence gap. Synthetic variants with a
missing or duplicate fiscal-year header, an unlabeled column populated below
the revenue row, or an inline period shorter than a fiscal year also remained
evidence gaps. The regressions check the original hashes against the freeze,
compare the reopened cells with the independent review, and block sockets.
For American Eagle and Buckle, the citations also reopen the filing's fiscal
year focus so the reader can relate fiscal year labels to the displayed dates.

Run from the repository root in Windows PowerShell using the project virtual
environment. The focused command passed 60 tests, including the existing
standalone lookup and growth regressions.

```powershell
.venv/Scripts/python.exe -m pytest -q tests/test_opened_absent_periods.py tests/test_standalone_revenue_growth.py tests/test_revenue_selection.py
```

The [#77 holdout result](FRESH_VERIFICATION_HOLDOUT.md) remains the historical
baseline. It grounds zero of four controls in each evaluated path.
