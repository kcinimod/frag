# Paired scorer qualification for #180

The paired scorer reopened evidence with sockets blocked using the independently reviewed #124 archive and the opened #168 and #169 captures. It reproduced 17 supported baseline answers and 36 supported candidate answers, four grounded absence controls in each arm, and all 3,487 emitted citations. The deterministic result had SHA-256 `320db9c373e2abe5e308ced576eb9b3a3683c36e53e5a43347eddb947016ce2b`. The 19 gains were on the opened development cohort.

Nine labeled synthetic decision controls cover a supported numeric gain, an abstention-only gain, a lost baseline answer, a lost baseline abstention, incorrect and unsupported numeric releases, an unsupported abstention, a failed absence control, and a citation that fails to reopen.

Run from the repository root in Windows PowerShell after `uv sync --locked --extra disclosure-review --offline`.

```powershell
$record = 'artifacts/phase06/annual-lookup-evaluation'
$work = Join-Path build ('issue180-paired-score-' + [guid]::NewGuid())
$custody = Join-Path $work custody
$baseline = Join-Path $work baseline
$candidate = Join-Path $work candidate
Expand-Archive -LiteralPath "$record/custody.zip" -DestinationPath $custody
Expand-Archive -LiteralPath "$record/bounded-disclosure-review/final-capture.zip" -DestinationPath $baseline
Expand-Archive -LiteralPath "$record/stronger-disclosure-review/remaining-gap-recovery/full-capture.zip" -DestinationPath $candidate
$score = Join-Path $work 'score.json'
.venv/Scripts/python.exe -B artifacts/phase06/score_annual_verifier_holdout.py $custody "$record/receipt.json" "$baseline/candidate" "$candidate/candidate" $score
if ($LASTEXITCODE -ne 0) { throw 'Paired scoring failed.' }
if ((Get-FileHash -LiteralPath $score).Hash -ne '320DB9C373E2ABE5E308CED576EB9B3A3683C36E53E5A43347EDDB947016CE2B') { throw 'Paired score differs.' }
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_annual_verifier_decision.py
if ($LASTEXITCODE -ne 0) { throw 'Paired decision controls failed.' }
```

The result is an evidence decision. The held-out experiment also requires independent review of changed outcomes and a decision against the approved latency policy.
