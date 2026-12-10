# HEICO reported revenue disclosure scope (#160)

All three original lookups now return supported numerical answers. Each keeps
the original Table 26 net sales cell, the named October 31 interval, the USD
unit and scale of thousands, and the original recognition evidence. The first
stopping point for each lookup in [#152](../remaining-evidence/) was
applicable disclosure verification. The local lookup replay used the same
model requests and recorded replies and resolved the scope from original
filing evidence.

| Lookup | Original interval | Table 26 value locator | Supported reported net sales | Reopened citations |
| --- | --- | --- | ---: | ---: |
| FY2023 | 2022-11-01 to 2023-10-31 | `8:847068` | USD 2,968,105,000 | 83 of 83 |
| FY2024 | 2023-11-01 to 2024-10-31 | `8:846503` | USD 3,857,669,000 | 81 of 81 |
| FY2025 | 2024-11-01 to 2025-10-31 | `8:845939` | USD 4,485,044,000 | 81 of 81 |

The original accounting-policy heading at `8:1255141` and consolidation
paragraph at `8:1257484` establish the consolidated reporting entity.
The revenue recognition policy at `8:1308528` establishes transfer of control.
The rebate passage at `8:1297754` says rebates and credits reduce recognized
net sales. The variable-consideration passage at `8:1316295` describes how the
transaction price incorporates expected consideration and limits it when
recognized revenue might significantly reverse. These policies qualify all
three reported amounts.

The acquisition note establishes the Wencor effective date of August 4,
2023 at `8:1335278` and the Exxelia effective date of January 5, 2023 at
`8:1367951`. The original amounts of USD 185.7 million for Wencor at
`8:1363211` and USD 179.0 million for Exxelia at `8:1395013` are expressly
included in FY2023 consolidated net sales. The specific contributions apply
to FY2023 only. The effective-date evidence also establishes the acquisition
basis when interpreting the later consolidated amounts. The USD 3,476.3
million Wencor pro forma presentation at `8:1365828` assumes an earlier
acquisition and supplies a hypothetical FY2023 comparison.

Table 83 identifies a complete geographic breakdown at `8:2352989` and
reports the amounts in USD thousands. The original components share the
annual statement interval and reconcile on one geographic axis.

| Lookup | United States | Other countries | Consolidated total |
| --- | --- | --- | --- |
| FY2023 | 1,963,451 at `8:2357597` | 1,004,654 at `8:2359497` | 2,968,105 at `8:2361498` |
| FY2024 | 2,420,892 at `8:2357030` | 1,436,777 at `8:2358930` | 3,857,669 at `8:2360874` |
| FY2025 | 2,776,103 at `8:2356463` | 1,708,941 at `8:2358363` | 4,485,044 at `8:2360251` |

The frozen scorer credits consolidation scope, recognition, and acquisition
evidence for each year. The [focused records](cases.json.gz) retain original
requests, retained model replies, the per-year lookup and scope decisions,
and independent scores. Original filing bytes and scoring reference custody
remain in [custody.zip](../custody.zip). These are individual focused replays
with an empty disclosure discovery cache at the start of each lookup.

The labeled synthetic control adds an included acquisition contribution and
a competing claim about reported net sales in the same paragraph. The
lookup reopens it and withholds the numeric answer at disclosure
verification. Two additional control passages describe a competing consolidated total
without repeating the revenue label. Each is withheld, for both the
included contribution and the hypothetical presentation. The synthetic
case records retain the authored model
boundary reply and the reopened citation.

## Offline verification

Run from the repository root in PowerShell with the locked environment.

```powershell
.venv/Scripts/python.exe -B -c "import sys; sys.path.insert(0, 'artifacts/phase06'); from revenue_extraction_fresh_replay import block_sockets; import pytest; sys.addaudithook(block_sockets); raise SystemExit(pytest.main(['-q', '-p', 'no:cacheprovider', 'tests/test_heico_reported_revenue.py', 'tests/test_heico_monetary_review.py']))"
```
