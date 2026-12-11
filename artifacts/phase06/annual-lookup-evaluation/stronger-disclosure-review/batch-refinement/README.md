# Refined disclosure-batch instructions

The final instructions matched **28 of 28 reviewed decisions**, up from
**26 of 28** with the original instructions on the same Qwen3-8B model.
Every batch returned exactly one claim per candidate. The controlled
comparison used the same eight opened batches, original excerpts,
request serialization, reply schema, and generation settings.

Context capacity was ample. The longest prompt in the prior graph
capture used 1,843 tokens and all 60 calls finished normally. The
largest prompt in these batch trials used 1,850 tokens, leaving room
for the 1,300-token reply budget in the 8,192-token context. The
experiment kept the existing request boundaries and specialized the
instructions by review task.

| Instruction | Purpose |
| --- | --- |
| [Revenue qualification](grounded-reasons/narrative.txt) | Check what enters reported revenue and recognize the scope of included acquisitions. Distinguish posting to revenue from effects in earnings, assets, liabilities, or separate expenses. Require a factual reason. |
| [Consolidation and recognition](grounded-reasons/policy.txt) | Return one decision per candidate. Preserve the distinction between timing for different obligations and future amounts outside the observation. |
| [Rounded breakdown](grounded-reasons/rounding.txt) | Identify the year, reporting basis, and complete non-overlapping partition. Leave arithmetic and rounding intervals to Python. |

The runner appends the narrative and policy instructions to their existing
review prompts. The rounded-breakdown instruction replaces its original
prompt.

## What changed in the replies

- CDW's unbilled-receivable passage moved to supported because it describes
  recognition before billing. The two credit-loss allowance decisions stayed
  inapplicable. The final reason on the timing passage still uses loose
  wording and should not be treated as a precise accounting explanation.
- Xylem's sales-hedge passage moved to supported because it expressly
  classifies sales hedge adjustments into revenue. Separate impairment
  and held-for-sale losses stayed inapplicable.
- The final Avnet batch kept the tax and tariff passage supported. The
  original-instruction arm on Qwen3-8B also selected supported, while the
  earlier graph run reused a legacy reply that had dismissed that passage.
- The final BD reply described the complete FY2025 continuing-operations
  geography partition. At original Table 53, the displayed regions sum
  to USD 21,839 million. Its displayed total and the original consolidated
  income statement both show USD 21,840 million. The component and total
  rounding intervals overlap.

I checked the 50 excerpts used by the 28 labeled decisions directly
against the preserved originals. The counts measure status agreement and
reply coverage. They do not certify every explanation or a full lookup
outcome. The scope of this result is the eight opened batches.

The [full 40-question follow-up](../full-batch-transfer/README.md) verified
seven of the original 19 closures and recorded the remaining release failures.

| Trial | Original instructions | Refined instructions |
| --- | ---: | ---: |
| First supplement | 26 / 28 | 26 / 28 |
| Explicit revenue basis | 26 / 28 | 23 / 28 |
| Explicit revenue line | 26 / 28 | 26 / 28 |
| Instructions by topic | 26 / 28 | 28 / 28 |
| Instructions by topic with a grounded reason | 26 / 28 | 28 / 28 |

[Trial log](BRIEF.md) · [Captures and scores](batch-captures.zip)

Archive SHA-256 `3073384a4a710f45ff913c4d83e55dc644a0429ad0ddbae34a7b51ed8eab66c4`.
The archive contains all 80 model replies, exact inputs, preflight token
counts, timings, and scored decisions.

## Offline replay

Run from the repository root in PowerShell with the locked
`disclosure-review` environment installed.

```powershell
$env:PYTHONPATH = 'src'
$record = 'artifacts/phase06/annual-lookup-evaluation/stronger-disclosure-review/batch-refinement'
$retained = Join-Path build ('issue169-batch-replay-' + [guid]::NewGuid())
Expand-Archive -LiteralPath "$record/batch-captures.zip" -DestinationPath $retained
$manifest = Get-Content -Raw -LiteralPath "$retained/manifest.json" | ConvertFrom-Json
foreach ($trial in $manifest.PSObject.Properties) {
    $capture = Join-Path $retained $trial.Name
    $instructions = Join-Path $record $trial.Value.instruction_folder
    $score = Join-Path $capture 'replayed-score.json'
    & .venv/Scripts/python.exe -B scripts/refine_disclosure_batches.py score $instructions $capture $score
    if ($LASTEXITCODE -ne 0) { throw "Replay failed for $($trial.Name)." }
    if ((Get-FileHash -LiteralPath $score).Hash -ne (Get-FileHash -LiteralPath "$capture/score.json").Hash) {
        throw "Score differs for $($trial.Name)."
    }
}
```
