# Refined disclosure review with model-selected context

The full-cohort run cleared **3 of 19 original blockers in the frozen
scorer**. All three were Avnet. The independent review confirmed the
consolidated sales amounts and the dismissal of the segment-monitoring
passage. It also found an applicable revenue-basis disclosure omitted
from all three answers. **Zero newly released answers passed the full
disclosure audit.** The other 16 cases remained blocked in the lookup.

The [follow-up batch refinement](../batch-refinement/README.md) tested the
upstream review instructions and checked whether the prompts fit the
existing context and batch boundaries.

| Frozen scorer outcome | #168 | Refined graph |
| --- | ---: | ---: |
| Supported numeric answers | 17 | 20 |
| Grounded abstentions | 4 | 4 |
| Evidence gaps | 19 | 16 |
| Incorrect or unsupported numeric answers | 0 | 0 |
| Unsupported abstentions | 0 | 0 |
| Emitted citations reopened | 1,675 of 1,675 | 1,674 of 1,674 |

The refined graph preserved each of the original 17 verified numeric
answers and four grounded abstentions. It made 60 live graph calls, reused
661 legacy replies and reused zero graph replies. It reviewed 32
nominations, opened context 30 times across 15 cases, and reopened all
66 returned original locators. Thirteen reviews returned supported or
inapplicable, and 19 remained unresolved. Lookup median was 0.50 s and inclusive
p95 was 11.14 s. Total lookup time was 121.26 s and startup was 6.22 s.
These timings describe a selective-reuse run. The historical comparison
measures a changed graph model and decision instruction together.
[Approved brief](BRIEF.md)

## Independent review of the three releases

| Avnet period | Consolidated sales (USD) | Original statement locator | Geographic total difference |
| --- | ---: | --- | ---: |
| FY2023 | 26,536,881,000 | `44:15537` | USD 19,000 |
| FY2024 | 23,757,129,000 | `44:14540` | USD 29,000 |
| FY2025 | 22,200,754,000 | `44:13541` | USD 46,000 |

The three statement cells agreed with their original period, consolidated
scope, USD currency, and thousands scale. The independently reopened
geographic components summed to their published totals in millions.
Each statement amount fell within the corresponding geographic total's
published rounding interval.

For each observation, the reviewer opened the Farnell paragraph at
`71:6331` and dismissed the monitoring nomination at `71:9306`.
The original segment heading at `71:2414` and the monitoring passage
confirm that the CODM uses these metrics for internal segment management.

The same filing's accounting policy at `52:2018` explains that taxes
collected for remittance are excluded from revenue and that tariff
consideration is included in sales. The unchanged legacy review marked
that passage inapplicable, so it was absent from all three answers.
The audit treats this as an omitted basis disclosure. The filing does
not quantify a separate tariff effect for each comparative year.
[Original locators and independent evidence checks](evidence-review.json)

## Remaining lookup gaps

All 16 stopped at applicable notes or answer verification. The following
summarizes the recorded blockers. The retained case reasons include
model assessments that themselves require review.

| Issuer and fiscal years | Recorded blocker |
| --- | --- |
| AbbVie 2022–2024 | The reviewer continued to treat acquisition-specific ImmunoGen revenue as a conflict with consolidated revenue. |
| Align Technology 2022–2024 | Allowance and acquisition-valuation nominations stayed unresolved, and deferred-tax passages remained flagged as conflicts. |
| BD 2025 | The disclosed breakdown failed the existing consolidation reconciliation. No bounded narrative review ran. |
| CDW 2022–2024 | Other scope and applicability checks stayed open. The FY2024 reviewer dismissed the future-obligations table but left principal-versus-agent and other nominations unresolved. |
| Jacobs 2023–2025 | The lookup retained uncovered or conflicting discontinued-operations nominations. No bounded narrative review ran. |
| Xylem 2022–2024 | The service-revenue definition, incomplete coverage and other qualification nominations blocked release. Two cases exhausted a review call budget. |

[Per-case stopping points and retained reasons](remaining-gaps.json)

## Replay

The [capture](graph-capture.zip) contains all 40 case ledgers, the frozen
score, the comparison, and the runtime and timing records. Archive SHA-256
`9c75901fba53ab3425fa5535c15b5576910630fa8d13e4b1e85e4935f31d63aa`.

Run from the repository root in PowerShell with the locked
`disclosure-review` Python environment installed. Replay regenerates
all 40 case records, the score, and the comparison byte for byte with
sockets blocked.

```powershell
$env:PYTHONPATH = 'src'
$record = 'artifacts/phase06/annual-lookup-evaluation/stronger-disclosure-review/graph-transfer'
$retained = Join-Path build ('issue169-graph-retained-' + [guid]::NewGuid())
$replay = Join-Path build ('issue169-graph-replay-' + [guid]::NewGuid())
Expand-Archive -LiteralPath "$record/graph-capture.zip" -DestinationPath $retained
& .venv/Scripts/python.exe -B scripts/compare_refined_disclosure_graph.py $replay --revision 5ba5c19 --replay $retained
if ($LASTEXITCODE -ne 0) { throw 'Refined disclosure graph replay failed.' }
```
