# Wingstop annual revenue reconciliation (#148)

All three focused annual lookups returned supported numeric answers from
the original consolidated statement. The #141 lookup first withheld each
answer at the revenue breakdown requirement. The focused follow-up cleared
that requirement on the same original cells and intervals. The independent
scorer credited the scope, recognition and disaggregation groups and
reopened all 75 emitted citations.

| Fiscal year | Original reporting interval | Royalty revenue, franchise fees and other | Advertising fees | Company-owned restaurant sales | Consolidated total |
| --- | --- | ---: | ---: | ---: | ---: |
| 2022 | 2021-12-26 through 2022-12-31 | 158,614 | 119,011 | 79,896 | 357,521 |
| 2023 | 2023-01-01 through 2023-12-30 | 207,077 | 157,138 | 95,840 | 460,055 |
| 2024 | 2023-12-31 through 2024-12-28 | 288,354 | 217,630 | 119,823 | 625,807 |

Amounts are in USD thousands. Table 55's original statement caption at
`8:709594` supplies the scale. The rows 6–8 disclose the three components
in the same column as each row 9 total. The Inline XBRL facts use the
`srt:ProductOrServiceAxis` with a separate member per component and a
shared issuer, period, currency and multiplier within each column.
The selected original dates and three fiscal-year names match #141.

| Fiscal year | Table 55 date header | Table 55 component cells | Table 55 total cell | Table 121 partial note amounts |
| --- | --- | --- | --- | --- |
| 2022 | `8:711691` | `8:715459`, `8:717345`, `8:719264` | `8:721284` | `8:1376796`, `8:1378734`, `8:1380628` |
| 2023 | `8:711365` | `8:714684`, `8:716777`, `8:718697` | `8:720658` | `8:1375933`, `8:1378165`, `8:1380061` |
| 2024 | `8:711039` | `8:713910`, `8:716209`, `8:718129` | `8:720033` | `8:1375070`, `8:1377596`, `8:1379494` |

Table 121 is introduced at `8:1372146` as a disaggregation of revenue from
customer contracts. It shows royalties, advertising fees and franchise
fees. It corroborates the Table 55 advertising fees row through the
identical visible label and exact amount under the same issuer, interval,
currency, scale and axis. Table 55 uses `us-gaap:AdvertisingMember` and
Table 121 uses `wing:AdvertisingFeesMember`. Table 121's role is partial
corroboration of the statement breakdown. Only the three Table 55 amounts
enter the reconciliation.

The FY2024 positive replay uses all retained #141 replies. The FY2022 and
FY2023 replays include authored follow-up replies that credit Table 121 as
partial disaggregation. The remaining replies match #141. No live model
calls were made for this review. [Original inputs and independent review](../custody.zip)

The three synthetic controls change the selected FY2024 statement's last
component to a non-revenue tag, an adjacent period context, or an amount
$1,000 below the original. Each lookup still cites the valid partial note
and withholds the amount at reconciliation. A fourth control leaves the
filing intact and supplies a reply without a supported partial note. The
complete statement by itself leaves an applicable-note gap.

The [retained case records](cases.json.gz) contain all seven results,
original or synthetic source hashes, model requests and replies, and
reopened citation excerpts. The replay regenerates the labeled synthetic
documents from the original custody input and checks the complete cases.

## Offline verification

Run from an issue or integration worktree under the repository's `build`
directory, using the virtual environment in the original checkout.

```powershell
$env:PYTHONPATH = (Resolve-Path src).Path
../../.venv/Scripts/python.exe -B -c "import sys; sys.path.insert(0, 'artifacts/phase06'); from revenue_extraction_fresh_replay import block_sockets; import pytest; sys.addaudithook(block_sockets); raise SystemExit(pytest.main(['-q','-p','no:cacheprovider','tests/test_wingstop_revenue_reconciliation.py']))"
```

The seven checks pass with sockets blocked. The three original cases return
the values above with Table 55 reconciliation citations and separate Table
121 partial evidence. The four controls return evidence gaps.
