# Opened-cohort disclosure recovery

The applicability variant recovered six of the ten standalone annual revenue lookups from issue #115. Discovery alone recovered Hershey FY2024 with the acquisition check established in the #114 pilot. Four cases remained provisional. [Approved brief](BRIEF.md) · [Paired case score](score.json.gz)

| Lookup | Discovery only | Discovery and applicability | Reopened citations |
| --- | --- | --- | ---: |
| Gilead FY2022 | Provisional | USD 27,281,000,000 | 15 |
| Gilead FY2023 | Provisional | USD 27,116,000,000 | 15 |
| Gilead FY2024 | Provisional | USD 28,754,000,000 | 18 |
| Hershey FY2024 | USD 11,202,263,000 | USD 11,202,263,000 | 10 |
| Intuitive Surgical FY2022 | Provisional | Needs annual revenue hedge reclassification evidence | 0 |
| Intuitive Surgical FY2023 | Provisional | Needs annual revenue hedge reclassification evidence | 0 |
| Intuitive Surgical FY2024 | Provisional | Needs annual revenue hedge reclassification evidence | 0 |
| KLA FY2023 | Provisional | Needs acquisition terms connecting the transaction to consolidated reporting | 0 |
| KLA FY2024 | Provisional | USD 9,812,247,000 | 10 |
| KLA FY2025 | Provisional | USD 12,156,162,000 | 10 |

The Gilead variant reopened the grouped geographic columns, their original footnotes, and the annual product-sales hedge reclassifications. FY2024 also reopened the CymaBay asset-acquisition terms. The Hershey FY2024 answer cites the segment and geographic reconciliations and the Sour Strips closing and consolidation terms. For KLA, the variant binds annual reportable segment totals and the reported effect of hedge reclassifications to the consolidated revenue line. The original FY2023 acquisition passage establishes a closing and allocation of consideration. Its connection to consolidated reporting remains unresolved. Intuitive Surgical's forecast-revenue hedge policy opened, and the geographic and product breakdown tied to the statement. The policy alone could not establish annual hedge reclassifications into reported revenue. [Discovery ledger](discovery.json.gz) · [Applicability ledger](applicability.json.gz)

Both variants preserve all 24 exact annual mappings and Lam Research FY2022's grounded absence across the 40-question replay. The final variant preserves Hershey FY2022 and FY2023 and all 12 opened #100 answers with their original evidence. The paired runs emit zero incorrect or unsupported numeric answers. Withholding the KLA FY2025 annual hedge passage keeps its observation provisional. In Gilead FY2024, changing the visible fiscal year, the physical column alignment, the reported amount, the total's regional inline context, or the hedge's regional inline context independently leaves the fact provisional. The five synthetic Gilead controls reuse the original statement nomination and retain the exact edit and derivative hash. The corresponding Hershey controls still withhold the answer. [Control ledgers](controls.json.gz)

The results support a separate fresh issuer-disjoint evaluation before any adoption decision.

## Offline replay on Windows

Use Python 3.12.14 from the locked environment, the local [#109 custody archives](../whole-filing-cohort/README.md), and the historical Git revisions. Both workers block Python sockets. The lookup worker uses the original disclosures and frozen #110 requests and replies. The scoring worker reopens every credited citation against the original and checks each required disclosure against the independent review. Trial runs helped refine the scoring anchors for passages that spanned unrelated disclosures. The canonical paired runs use the same requested-year material anchors within the sealed spans. The command checks the four retained gzip records byte for byte.

```powershell
$out = Join-Path build ('disclosure-recovery-' + [guid]::NewGuid())
$record = 'artifacts/phase06/disclosure-recovery'
.venv/Scripts/python.exe scripts/replay_disclosure_recovery.py $out --compare $record
if ($LASTEXITCODE -ne 0) { throw 'Disclosure recovery replay failed' }
```
