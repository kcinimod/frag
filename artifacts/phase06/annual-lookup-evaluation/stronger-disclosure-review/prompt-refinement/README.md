# Fixed-context prompt refinement results

The [selected instruction](disclosure-reasons.txt) passed **all five
opened cases** on the pinned Qwen3-8B Q4_K_M model. The same model passed
one of the five in the [original #169 comparison](../README.md). The
final run used the original request serialization, evidence, scoring
rubric, model settings, and response schema. Only the system instruction
changed.

| Case | Decision | Grounding |
| --- | --- | --- |
| Avnet FY2025 | Inapplicable | The segment heading and CODM passage establish internal performance monitoring. |
| CDW FY2024 | Inapplicable | The lead-in and obligations table establish future recognition. |
| Align Technology FY2024 | Supported | The accounting-policy lead-in and nominated clause establish recognition upon shipment. |
| Xylem FY2023 | Unresolved | The revised definition leaves comparative treatment unspecified. |
| Xylem FY2024 | Unresolved | The estimates passage identifies no specific estimate for the observation. |

The selected instruction distinguishes affirmative evidence of a separate
purpose or period from an unstated link. It also asks for one cited
recognition trigger on applicable timing policies and a distinct reason
for each kind of missing evidence. Early variants got the statuses right
while adding a product detail absent from the chosen citations, or
abstaining for the wrong reason. Those replies lost full credit.
[Final evidence judgments](disclosure-reasons-judgments.json)

This development result applies to the five cases and fixed excerpts used
to tune the instruction.

The [trial log](BRIEF.md) records the variants. The
[capture archive](captures.zip) contains 21 runs, 105 replies, request and
timing records, command and model settings, and scored cases. Its manifest
identifies the prompt, evidence judgments, score, and serialization for
each run. The first 13 runs were exploratory because their wire schema
properties had a different order. The final eight use the original order.
Archive SHA-256
`9a332a2c7172e292ff5d22ea95f0fb3370a612b0502bdf2e36fdde2a8a0aa8a1`.

## Offline replay

Run from the repository root in Windows PowerShell with the locked
`disclosure-review` environment installed. The replay validates the
original excerpts, verifies each retained request, and reproduces the
scores byte for byte with sockets blocked.

```powershell
$env:PYTHONPATH = 'src'
$python = (Resolve-Path '.venv/Scripts/python.exe').Path
$record = 'artifacts/phase06/annual-lookup-evaluation/stronger-disclosure-review/prompt-refinement'
$retained = Join-Path build ('issue169-refinement-replay-' + [guid]::NewGuid())
Expand-Archive -LiteralPath "$record/captures.zip" -DestinationPath $retained
$manifest = Get-Content -Raw -LiteralPath "$retained/manifest.json" | ConvertFrom-Json
foreach ($trial in $manifest.PSObject.Properties) {
    $capture = Join-Path $retained $trial.Name
    $prompt = Join-Path $record $trial.Value.prompt
    $judgments = Join-Path $record $trial.Value.judgments
    $replay = Join-Path $capture 'replayed-score.json'
    & $python -B scripts/refine_disclosure_review.py score $prompt $capture $judgments $replay
    if ($LASTEXITCODE -ne 0) { throw "Replay failed for $($trial.Name)." }
    if ((Get-FileHash -LiteralPath $replay).Hash -ne (Get-FileHash -LiteralPath "$capture/score.json").Hash) {
        throw "Score differs for $($trial.Name)."
    }
}
Get-Content -Raw -LiteralPath "$retained/reasons/replayed-score.json" |
    ConvertFrom-Json | Select-Object passed,total
```

The final line reports `passed = 5` and `total = 5`.
