# TJX and Ross Stores applicable revenue notes

The standalone rules extractor verified all six annual consolidated revenue
observations from the hash-pinned #66 originals with sockets blocked. The #66
independent review supplies the expected amounts, scale, currency, scope, and
value cells. The #71 calendar and #73 issuer evidence reproduce for every
observation.

| Filing | Fiscal years | Normalized revenue in USD, in fiscal-year order | Verified | Remaining requirement |
| --- | --- | --- | ---: | --- |
| TJX | 2023–2025 | 49,936,000,000 / 54,217,000,000 / 56,360,000,000 | 3/3 | Comparison compatibility |
| Ross Stores | 2022–2024 | 18,695,829,000 / 20,376,941,000 / 21,129,219,000 | 3/3 | Comparison compatibility |

Each observation has the following bounded Note A citations in its preserved
filing. Starts are one-based characters on decoded HTML line 8.

| Filing | Disclosure | Start character |
| --- | --- | ---: |
| TJX | U.S. GAAP basis, wholly owned subsidiaries, and intercompany eliminations | 1258413 |
| TJX | Net sales, estimated returns, discounts, sales taxes, and store and online recognition | 1261898 |
| TJX | Gift card deferral and recognition on redemption | 1264246 |
| TJX | Gift card breakage recognized in FY2023, FY2024, and FY2025 | 1275533 |
| TJX | Sales return reserve and its effect on recognized revenue | 1277164 |
| Ross Stores | Consolidation, intercompany eliminations, and fiscal period definitions | 824765 |
| Ross Stores | U.S. GAAP basis and use of accounting estimates | 826087 |
| Ross Stores | Point-of-sale recognition, net of sales taxes and estimated future returns | 905753 |
| Ross Stores | Stored value card deferral and immaterial breakage in FY2022–FY2024 | 908286 |

From the repository root in Windows PowerShell, run the offline review.

```powershell
.venv/Scripts/python.exe -m pytest -p no:cacheprovider -q tests/test_fiscal_calendar_revenue.py
```

The tests reopen each credited note and check the six observations against the
independent review and the [saved replay fingerprints](expanded-extraction/applicable-notes-replay.json).
Labeled synthetic controls cover missing and duplicate policies, contradictory
consolidation and revenue policies, an inapplicable reporting period, a note
outside the consolidated notes, and a fiscal-year-specific qualification.
The supported Home Depot original still yields three verified observations.

[Issue #75](https://github.com/kcinimod/frag/issues/75) ·
[Independent baseline](EXPANDED_EXTRACTION_BASELINE.md) ·
[Fiscal-calendar evidence](FISCAL_CALENDAR_REVENUE.md) ·
[Statement issuer evidence](STATEMENT_ISSUER_REVENUE.md)
