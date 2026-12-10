# AbbVie and CDW annual revenue evidence (#154)

The focused review uses the eight original AbbVie and CDW questions and the
Avnet and Sprouts absence controls from the passing [#152 capture](../remaining-evidence/).
The [#143 review](../abbvie-cdw-naming-review/) supplied the original naming
locators. The [#146 recheck](../named-inventory-recheck/) supplied the
named-inventory controls. Original filing bytes and hashes are in
[custody.zip](../custody.zip). The #152 archive retains each question's
complete original case record, including model requests, replies, and
reopened citation excerpts.

| Lookup | Original annual interval | Statement cell and printed amount | Year header | Value locator | First stopping point |
| --- | --- | --- | --- | --- | --- |
| AbbVie FY2022 | 2022-01-01 to 2022-12-31 | Table 94 row 3 cell 11, 58,054 | `8:1520059` | `8:1522530` | Issuer naming |
| AbbVie FY2023 | 2023-01-01 to 2023-12-31 | Table 94 row 3 cell 7, 54,318 | `8:1519816` | `8:1521657` | Issuer naming |
| AbbVie FY2024 | 2024-01-01 to 2024-12-31 | Table 94 row 3 cell 3, 56,334 | `8:1519573` | `8:1520785` | Issuer naming |
| AbbVie FY2021 | All three periods shown above | Table 94 heading `8:1518507`, annual caption `8:1519310` | All three above | All three above | Named statement period inventory |
| CDW FY2022 | 2022-01-01 to 2022-12-31 | Table 31 row 4 cell 11, 23,748.7 | `8:1008350` | `8:1010904` | Issuer naming |
| CDW FY2023 | 2023-01-01 to 2023-12-31 | Table 31 row 4 cell 7, 21,376.0 | `8:1008041` | `8:1009999` | Issuer naming |
| CDW FY2024 | 2024-01-01 to 2024-12-31 | Table 31 row 4 cell 3, 20,998.7 | `8:1007732` | `8:1009094` | Issuer naming |
| CDW FY2021 | All three periods shown above | Table 31 heading `8:1006366`, annual caption `8:1007447` | All three above | All three above | Named statement period inventory |

AbbVie's cover at `8:474226` dates the current report. Its management
discussion at `8:884169` dates the preceding Form 10-K and uses calendar
years for comparisons. The annual caption and tagged duration establish
each consolidated interval. An issuer assignment or applicable naming
convention is still needed to establish a fiscal-year name for each
interval.

CDW's cover at `8:242923` dates the current report. Its accounting policy at
`8:1266376` establishes a recurring December 31 close and the adoption
passage at `8:1340029` describes the annual reporting period for a segment
disclosure change. Each interval still needs an issuer assignment or
applicable fiscal-year naming convention. Replay retains the invalid model
nomination for CDW. The source review and synthetic controls isolate the
naming requirement from that invalid nomination.

Both FY2021 questions request a single annual amount. Each lookup retains
three dated observations and needs an issuer assignment for every displayed
interval before it can establish a grounded absence. Neither question
requires a verified companion observation. Naming and inventory gaps stop
these eight requests before monetary or applicable-note review. Avnet
FY2022 and Sprouts FY2021 retain their grounded abstentions and original
statement inventory citations.

Run the focused filing-scoped lookup and labeled synthetic controls with
sockets blocked from the repository root.

```powershell
.venv/Scripts/python.exe -B -c "import sys; sys.path.insert(0, 'artifacts/phase06'); from revenue_extraction_fresh_replay import block_sockets; import pytest; sys.addaudithook(block_sockets); raise SystemExit(pytest.main(['-q', '-p', 'no:cacheprovider', 'tests/test_issuer_naming_review.py', 'tests/test_annual_absence_followup.py']))"
```

All 28 checks passed, including exact replay of the eight original #152 cases
and the two grounded abstentions. The synthetic naming controls exercise direct assignment, conflicting names,
and a wrong interval. The inventory controls exercise complete, incomplete,
and conflicting names. Their recorded requests, replies, and case outputs
remain in the linked #143 and #146 records.
