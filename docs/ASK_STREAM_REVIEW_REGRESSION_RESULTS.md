# Stream-review regression and Step 4 results

## Published revision

The published `8eb0e52` revision answered 48 annual or quarterly revenue
requests, calculated six growth rates, returned two expected clarifications,
showed five provisional amounts, and withheld three answers in the 64-case
archive. All 64 results reproduced offline, with 2,000 original links reopened.
The verified amounts and growth percentages that were still released matched
the corresponding previous values.

The broader gate found four status regressions across three issuers. Chemed
FY2024 and its repeat were withheld. The recognition reviewer treated the
name Roto-Rooter as a conflicting issuer even though the supplied original
context identified it as a consolidated operating subsidiary. Jacobs FY2025
and Electronic Arts FY2025 retained their reported amounts as provisional
after the model omitted a decision from a set of candidate passages. These
were failures of Step 3 applicability, before the Step 4 support decision.

## New original issuers

| Issuer | Published annual outcome | What the original filing and trace show |
| --- | --- | --- |
| FIGS FY2024 | Verified USD 555,558,000 | The original transfer-to-carrier policy supports product revenue. Ask confirmed the consolidated scope in one task. The test did not exercise shared task grouping across product rows. |
| Camping World FY2024 | Withheld | The original statement reports USD 6,099,974,000 and its notes describe service work, delivery, and e-commerce shipment. Ask was shown the operative consolidation paragraph and nominated the following formation paragraph. This loss occurred in Step 3. |
| Stabilis Solutions FY2025 | Provisional USD 68,245,000 | Ask confirmed LNG Product, Rental, and Service. Other remained unverified. The filing identifies cost-plus rebilling as an example in the USD 667,000 Other category. |

The first FIGS and Camping World transport captures missed the adjacent
2025 originals. The completed captures retain those originals along with
the same reviewed annual inputs. Both resulting annual runs selected the
requested FY2024 accession. Expected amounts and policies were frozen
before the model runs. [FIGS filing](https://www.sec.gov/Archives/edgar/data/1846576/000162828025008688/figs-20241231.htm) · [Camping World filing](https://www.sec.gov/Archives/edgar/data/1669779/000155837025001939/cwh-20241231x10k.htm) · [Stabilis filing](https://www.sec.gov/Archives/edgar/data/1043186/000143774926007090/slng20251231_10k.htm)

## Step 4 evidence support and calculation

The existing Ask stage definitions place the evidence support decision
and citation reopening in Step 4. These checks also recorded the
downstream arithmetic where Ask found a compatible pair.

| Control | Outcome |
| --- | --- |
| Interface and Comfort Systems USA | Verified original pairs retained 4.29% and 34.97%. |
| Buckle FY2023–FY2024 | The compatible original pair returned −3.44% provisional and retained the monetary disclosure gap. |
| Buckle with an equal-length requirement | No percentage. Ask showed both annual amounts and identified the original 53-week and 52-week periods. |
| CDW and Dollar Tree FY2023–FY2024 | No percentage. Both kept eligible FY2024 statement amounts, and the archived run could not establish the required FY2023 original observation. |
| FIGS FY2023–FY2024 | No percentage. Ask acquired both original filings and retained verified FY2024 net revenue. Step 3 did not establish the FY2023 operand. |
| Camping World FY2023–FY2024 | No percentage. The original FY2023 companion amount was available, and the FY2024 disclosure gap prevented the comparison. |
| Stabilis FY2024–FY2025 | The original pair returned −6.89% provisional and retained the residual recognition gap. |

## Prompt diagnostics

The recognition instruction candidate explicitly includes subsidiaries
whose consolidated scope is established and requires one decision per
top-level candidate ID, regardless of how many excerpts a candidate
contains. In targeted exact-filing runs it restored both Chemed requests,
Jacobs, and Electronic Arts and preserved verified Nucor. The first variant
still returned duplicate decisions for a grouped Electronic Arts candidate.

The corrected prompt restored the earlier outcomes for all 64 archived
requests. The integrated Ask code reproduced all 64 offline and reopened
1,910 original links. The outcomes were 52 verified answers, six verified
calculations, three provisional amounts, two expected clarifications, and
one expected withheld result. Amounts, percentages, and the archived
disclosure gaps matched the established baseline. The six new issuer
requests also retained their status, amounts, and applicable gaps, with
333 citations reopened in the integrated run and exact offline replay.

A separate targeted consolidation prompt repaired the Camping World
nomination. Ask then returned USD 6,099,974,000 as provisional and recorded
an unresolved reconciliation of the applicable components. This was a
diagnostic on the already-opened filing. Its original result remains the
first-run score.

## Decision

The Step 4 controls support proceeding with evidence verification and
comparison coverage. Keep the two upstream gaps visible. FIGS needs the
FY2023 comparative statement observation and Camping World needs the
operative consolidation evidence and complete component reconciliation.
Stabilis remains provisional for the disclosed Other category. Keep the
Camping World consolidation instruction as a diagnostic on one filing.

## Evidence and replay

The [replay bundle](../artifacts/phase06/ask-stream-review-regression-256.zip)
contains the six new-issuer requests, the focused comparison controls,
original SEC payloads, recorded model replies, and the three scorecards
for the archived cohort. Full 64-case input and replay journals remain in
the local workspace under `build/ask-close-evidence-gaps-2026-12-17`.
The live checks used local Qwen3-4B-Instruct-2507 Q4_K_M. The offline
harness disables network access and checks its recorded requests and
reopened citations.

From the `unified-ask` checkout, with its Python environment installed,
replay both Stabilis requests to a new output directory.

```powershell
$replayRoot = Join-Path $PWD 'build/stream-review-256-replay'
Expand-Archive artifacts/phase06/ask-stream-review-regression-256.zip $replayRoot
$runnerDir = Join-Path $replayRoot 'artifacts/phase06'
New-Item -ItemType Directory -Force $runnerDir | Out-Null
Copy-Item -Recurse artifacts/phase06/ask-steps-1-4-holdout $runnerDir
$replayBuild = Join-Path $replayRoot 'build'
$env:PYTHONPATH = (Resolve-Path src).Path
& .venv/Scripts/python.exe -B "$replayBuild/ask-close-evidence-gaps-2026-12-17/run_candidate.py" `
    --inputs "$replayBuild/stream-generalization/inputs-complete/stabilis/inputs.json" `
    --output "$replayRoot/stabilis-replay" --assets web/dist `
    --replay-from "$replayBuild/stream-generalization/results-integrated/stabilis/live"
```
