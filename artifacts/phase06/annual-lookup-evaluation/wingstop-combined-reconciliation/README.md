# Wingstop reconciliation in the combined lookup (#157)

The normal filing-scoped lookup using the retained #152 requests and replies
now supports Wingstop FY2022 and FY2023. FY2024 replays to the identical case
record. All earlier citation excerpts remain available, and the independent
annual lookup scorer reopened all 75 citations across the three results.
[Retained #152 capture](../remaining-evidence/captures.zip) ·
[#148 focused evidence](../wingstop-revenue-reconciliation/README.md)

| Year | Reporting interval | Royalty revenue, franchise fees and other | Advertising fees | Company-owned restaurant sales | Verified total |
| --- | --- | ---: | ---: | ---: | ---: |
| FY2022 | 2021-12-26 through 2022-12-31 | 158,614 | 119,011 | 79,896 | 357,521 |
| FY2023 | 2023-01-01 through 2023-12-30 | 207,077 | 157,138 | 95,840 | 460,055 |
| FY2024 | 2023-12-31 through 2024-12-28 | 288,354 | 217,630 | 119,823 | 625,807 |

Table 55's original caption at `8:709594` presents the amounts in USD
thousands. Each total is the exact sum of the three displayed components in
its own column. The selected totals and components use Inline XBRL unit
`usd`, scale `3`, and decimals `-3`. Each component uses a distinct member
of `srt:ProductOrServiceAxis` with the same issuer and annual interval as the
consolidated total. Table 121's introduction at `8:1372146` identifies the
partial disaggregation. Its advertising fees label and tagged amount match
the same-period component in Table 55. The reconciled totals use only the
three Table 55 amounts.

| Year | Table 55 period header | Table 55 component locators | Table 55 total | Table 121 advertising fees |
| --- | --- | --- | --- | --- |
| FY2022 | `8:711691` | `8:715459`, `8:717345`, `8:719264` | `8:721284` | `8:1378734` |
| FY2023 | `8:711365` | `8:714684`, `8:716777`, `8:718697` | `8:720658` | `8:1378165` |
| FY2024 | `8:711039` | `8:713910`, `8:716209`, `8:718129` | `8:720033` | `8:1377596` |

The first #152 stopping point for FY2022 and FY2023 was applicable-note
verification. The combined replies at `notes-review-2022-4` and
`notes-review-2023-4` recognized the partial disclosures but marked them
inapplicable because they did not establish full totals. The #148 focused
replay used authored replies to credit the partial note for both years.
The lookup now independently establishes its relevance when the complete
original statement reconciles and the separate note corroborates an
exact tagged component in the selected period. A conflicting or unresolved
review still withholds the answer. The original review remains in the call
record.

Four labeled synthetic derivatives exercise a missing revenue tag, a
wrong-period component tag, a non-reconciling amount, and a partial note
whose component label does not match the original statement. Each stops
at the reconciliation requirement and still cites the applicable partial
note. A separate synthetic conflicting reply exercises withholding.

The [focused case records](cases.json.gz) retain original and synthetic
source hashes, requests and replies, baseline stopping points, candidate
decisions, independent case scores, and reopened citation excerpts. The
record SHA-256 is
`32bad0c5d151cee343f27630c3a12dd19243db78ac72af4f94976c6b1223239f`.
[Custody inputs](../custody.zip)

## Offline verification

Run from the checkout root in PowerShell with the locked project
dependencies installed. The executable fallback uses the main checkout's
environment when running in a dedicated worktree under `build`.

```powershell
$env:PYTHONPATH = 'src'
$python = if (Test-Path '.venv/Scripts/python.exe') { '.venv/Scripts/python.exe' } else { '../../.venv/Scripts/python.exe' }
& $python -B -c "import sys; sys.path.insert(0,'artifacts/phase06'); from revenue_extraction_fresh_replay import block_sockets; import pytest; sys.addaudithook(block_sockets); raise SystemExit(pytest.main(['-q','-p','no:cacheprovider','tests/test_wingstop_combined_reconciliation.py','tests/test_wingstop_revenue_reconciliation.py']))"
```

The combined replay checks each retained record with sockets blocked. All
three original cases answer with Table 55 and Table 121 citations.
