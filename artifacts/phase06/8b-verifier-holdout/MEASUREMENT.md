# Held-out 8B verifier measurement

[Accepted freeze](freeze.json) · [Custody receipt](custody-receipt.json) · [Approved brief](BRIEF.md)

## Reproduce the capture

Run the following commands from the repository root in Windows PowerShell. Set
`$runtimeRoot` to the checkout containing `.frag-model/challengers` and the
pinned llama.cpp build. Set `$custody` to the local directory containing the
sealed runner and scorer archives and the private receipt. The runner receives
only a copy of its archive. Wait for the baseline to exit before starting the
candidate. The scorer runs separately after both captures exit.

```powershell
uv sync --locked --extra disclosure-review --offline
if ($LASTEXITCODE -ne 0) { throw 'Locked environment setup failed.' }
$freeze = 'e9da31eca373f055f7ac323a2c67dab4b7decce0'
$runtimeRoot = '../..'
$custody = '../issue-180/build/holdout-custody/sealed'
$measurement = 'build/measurement'
$inputDirectory = Join-Path $measurement input
New-Item -ItemType Directory -Path $inputDirectory -ErrorAction Stop | Out-Null
$runner = Join-Path $inputDirectory inputs.zip
Copy-Item -LiteralPath "$custody/runner/inputs.zip" -Destination $runner -ErrorAction Stop
$runnerHash = 'd571a6ad67652f8e503231514614b02f0dd71908e86dab07647f1185bf6d7ab4'
if ((Get-FileHash -LiteralPath $runner -Algorithm SHA256).Hash -ne $runnerHash) {
    throw 'Runner archive SHA-256 differs from the freeze.'
}
$python = '.venv/Scripts/python.exe'
$driver = 'scripts/run_annual_verifier_holdout.py'
foreach ($arm in @('baseline', 'candidate')) {
    $output = Join-Path $measurement $arm
    & $python -B $driver $arm $runner $output --freeze-revision $freeze --runtime-root $runtimeRoot *> "$output.log"
    if ($LASTEXITCODE -ne 0) { throw "$arm capture failed. See $output.log." }
}
$scorer = 'artifacts/phase06/score_annual_verifier_holdout.py'
& $python -B $scorer $custody "$custody/receipt.json" "$measurement/baseline" "$measurement/candidate" "$measurement/score.json" --freeze-revision $freeze
if ($LASTEXITCODE -ne 0) { throw 'Live capture scoring failed.' }
```

## Replay with sockets blocked

Keep the live capture and scorer custody at the paths above. Replay reuses
the captured request and reply records. The runner checks every deterministic
case record against its live bytes, and the scorer reopens the same evidence
from original filings.

```powershell
$replay = Join-Path $measurement replay
foreach ($arm in @('baseline', 'candidate')) {
    $output = Join-Path $replay $arm
    & $python -B $driver $arm $runner $output --freeze-revision $freeze --replay "$measurement/$arm"
    if ($LASTEXITCODE -ne 0) { throw "$arm offline replay failed." }
}
& $python -B $scorer $custody "$custody/receipt.json" "$replay/baseline" "$replay/candidate" "$replay/score.json" --freeze-revision $freeze
if ($LASTEXITCODE -ne 0) { throw 'Offline replay scoring failed.' }
& $python -B artifacts/phase06/8b-verifier-holdout/summarize_measurement.py $runner $measurement "$measurement/summary.json"
if ($LASTEXITCODE -ne 0) { throw 'Capture and replay verification failed.' }
```
