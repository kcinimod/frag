# AbbVie and CDW issuer naming review (#143)

All six lookups retained their original reported consolidated revenue cells and
annual intervals. Each stopped at issuer naming before monetary or applicable-note
review. The preserved filings establish the following dated observations.

| Filing | Requested year | Original interval | Printed amount | Physical cell | Original value locator |
| --- | ---: | --- | ---: | --- | --- |
| AbbVie | 2022 | 2022-01-01 through 2022-12-31 | 58,054 | Table 94, row 3, cell 11 | 8:1522530 |
| AbbVie | 2023 | 2023-01-01 through 2023-12-31 | 54,318 | Table 94, row 3, cell 7 | 8:1521657 |
| AbbVie | 2024 | 2024-01-01 through 2024-12-31 | 56,334 | Table 94, row 3, cell 3 | 8:1520785 |
| CDW | 2022 | 2022-01-01 through 2022-12-31 | 23,748.7 | Table 31, row 4, cell 11 | 8:1010904 |
| CDW | 2023 | 2023-01-01 through 2023-12-31 | 21,376.0 | Table 31, row 4, cell 7 | 8:1009999 |
| CDW | 2024 | 2024-01-01 through 2024-12-31 | 20,998.7 | Table 31, row 4, cell 3 | 8:1009094 |

AbbVie's annual header at `8:1519310` governs the three Table 94 year
cells. The cover at `8:474226` dates the FY2024 request's interval, and
the management discussion at `8:884169` refers to the prior 10-K by
its December 31, 2023 close. The discussion also uses ordinary calendar
years to compare items. Each interval still needs an explicit issuer
assignment or applicable naming convention. [Preserved issuer filing](https://www.sec.gov/Archives/edgar/data/1551152/000155115225000020/abbv-20241231.htm)

CDW's annual header at `8:1007447` governs the three Table 31 date
cells. The cover at `8:242923` dates the current filing, and the
consolidated financial statements policy at `8:1266376` gives a
recurring December 31 close. The accounting standards passage at
`8:1340029` describes adoption in the 2024 annual reporting period.
Each interval still needs an issuer assignment connecting the fiscal-year
label to that observation or a policy defining the naming convention.
[Preserved issuer filing](https://www.sec.gov/Archives/edgar/data/1402057/000140205725000018/cdw-20241231.htm)

The six original cases replayed against the [#141 repeat captures](../interval-and-name-repair/captures.zip).
Those captures retain the exact requests, replies, and complete case records
including the annual headers, Inline XBRL locators, and reopened citations.
The source bytes and hashes are in [custody.zip](../custody.zip).
The retained CDW replies include an invalid naming reference. Independent
review of the policy and the synthetic controls verify the evidence gap
even when the model boundary supplies well-formed nominations.

The synthetic CDW control explicitly assigns FY2024 to December 31, 2024.
The lookup reopens that passage and reaches monetary review. An additional
conflicting assignment and an assignment to December 30 both leave the
lookup before monetary or applicable-note review. Run the original and
synthetic controls from the repository root with sockets blocked. The
[synthetic control records](synthetic-controls.json.gz) retain their
requests, replies, and reopened citations.

```powershell
.venv/Scripts/python.exe -c "import sys; sys.path.insert(0, 'artifacts/phase06'); from revenue_extraction_fresh_replay import block_sockets; import pytest; sys.addaudithook(block_sockets); raise SystemExit(pytest.main(['-q', '-p', 'no:cacheprovider', 'tests/test_issuer_naming_review.py']))"
```

All 11 focused checks passed. The six original case records matched #141
exactly. The other checks reopen the passages in both filings and verify
the three labeling controls.

## Handoff to #146

Both statements show the three annual intervals above. All six issuer
names remain unresolved. The FY2021 absence review needs a complete,
unambiguous inventory of named annual periods and any required verified
companion observations before it can return a grounded abstention.
