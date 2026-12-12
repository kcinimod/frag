# Paired scorer qualification for #180

The paired scorer reopened evidence with sockets blocked using the independently reviewed #124 archive and the opened #168 and #169 captures. It reproduced 17 supported baseline answers and 36 supported candidate answers, four grounded absence controls in each arm, and all 3,487 emitted citations. Both arms linked all 36 exact cells and fiscal years. The candidate covered 120 required disclosure group-years, 24 more than the baseline. The deterministic result had SHA-256 `0024ae05b7bb64b9e6cce084f0fcd28b4b2da7b23f31716b312b8b9353b9601a`. The 19 numeric gains were on the opened development cohort.

Nine labeled synthetic decision controls cover a supported numeric gain, an abstention-only gain, a lost baseline answer, a lost baseline abstention, incorrect and unsupported numeric releases, an unsupported abstention, a failed absence control, and a citation that fails to reopen.

An additional archive control substitutes a different absence case and recomputes the archive digest. The scorer rejects it before reading lookup records. The lookup boundary test replays the opened AbbVie FY2024 filing lookup in a subprocess with sockets blocked. The worker receives only the verified runner archive and the recorded model requests and replies, and reproduces the captured record.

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
if ((Get-FileHash -LiteralPath $score).Hash -ne '0024AE05B7BB64B9E6CCE084F0FCD28B4B2DA7B23F31716B312B8B9353B9601A') { throw 'Paired score differs.' }
$testTemp = Join-Path $work pytest
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --basetemp $testTemp tests/test_annual_verifier_decision.py tests/test_annual_verifier_lookup.py
if ($LASTEXITCODE -ne 0) { throw 'Paired decision controls failed.' }
```

The result is an evidence decision. The held-out experiment also requires independent review of changed outcomes and a decision against the approved latency policy.
