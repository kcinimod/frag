# Held-out 8B verifier measurement

[Accepted freeze](freeze.json) · [Custody receipt](custody-receipt.json) · [Approved brief](BRIEF.md)

## Decision

The candidate failed the evidence gate. Both arms returned an evidence gap
for all 40 questions. The candidate added zero supported numeric answers and
left all four absence controls ungrounded. Every emitted citation reopened.
The reviewer received 20 live requests in the baseline and zero in the
candidate. The candidate stopped at upstream statement nomination on all 40
cases. This run therefore measures a failure to reach the 8B verifier in the
frozen end-to-end configuration.

| Evidence or runtime measure | Baseline 4B | Candidate 8B |
| --- | ---: | ---: |
| Supported numeric answers / 36 present periods | 0 | 0 |
| Grounded abstentions / 4 absence controls | 0 | 0 |
| Evidence gaps / 40 questions | 40 | 40 |
| Incorrect or unsupported numeric releases | 0 | 0 |
| Unsupported absence claims | 0 | 0 |
| Exact original cells / 36 present periods | 8 | 0 |
| Exact fiscal-year links / 36 present periods | 2 | 0 |
| Cited required disclosure group-years / 115 | 2 | 0 |
| Emitted citations reopened | 111 / 111 | 0 / 0 |
| Live model requests | 99 | 83 |
| Live upstream / verifier requests | 79 / 20 | 83 / 0 |
| Valid same-filing upstream reuses | 74 | 0 |
| Timed-out attempts | 42 | 83 |
| Invalid reply envelopes / invalid batches / retries | 0 / 0 / 0 | 0 / 0 / 0 |
| Startup seconds, CPU + GPU | 4.83 + 4.70 | 8.84 + 11.92 |
| Case p50 / inclusive p95 seconds | 90.42 / 288.66 | 180.50 / 360.28 |
| Total lookup wall seconds | 5,533.21 | 7,492.41 |

The baseline recorded 34 statement-stage timeouts and eight period-stage
timeouts. Its 40 cases stopped at unsupported statement scope (31),
extraction gaps (7), or disclosure verification gaps (2). The candidate's
83 timeouts all came from statement nomination. The server log shows later
task cancellations while earlier CPU tasks were still evaluating, and some
of those earlier tasks finished internally after the caller had timed out.
Among 83 upstream requests matched by case, stage, and payload fields apart
from the serve alias, the corresponding baseline records comprised 15 live
completions, 34 valid reuses, and 34 timeouts.

There were zero case-level answer gains or regressions because every case
remained an evidence gap. The eight lost cell matches include two lost
fiscal-year links and two lost applicable-disclosure group-years. Independent
review reopened the originals for all eight coverage regressions and all
four failed controls. [Original evidence audit](ORIGINAL_REVIEW.md)

The frozen scorer recorded no loss of supported baseline releases, no
incorrect or unsupported candidate release, and zero unreopened citations.
The gate requires a supported numeric gain and all four absence controls
grounded. Those two requirements failed. [Per-case score](score.json)

## Retained evidence

Both offline replays ran with sockets blocked and reproduced the 80 live
case records and paired score byte for byte. The paired score SHA-256 is
`fc0fbdfb4e0a532280c269e6e7ef1c2cc9b7caffb75ac975d09f34b8d16d40ef`.
The local capture archive includes raw requests and replies, per-case timing,
both startup command lines and server logs, stdout, and the reopened original
spans. [Capture hashes and location](capture-receipt.json) · [Timing and request ledger digest summary](summary.json)

## Reproduce the capture

Run the following commands from the repository root in Windows PowerShell. Set
`$runtimeRoot` to the checkout containing `.frag-model/challengers` and the
pinned llama.cpp build. Set `$custody` to the local directory containing the
sealed runner and scorer archives and the private receipt. The runner receives
only a copy of its archive. Wait for the baseline to exit before starting the
candidate. The scorer runs separately after both captures exit. Use a fresh
path for `$measurement`.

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
from original filings. For replay from the retained ZIP, extract it into a
fresh measurement directory and point `$runner` at the sealed runner archive.

```powershell
$replay = Join-Path $measurement replay
foreach ($arm in @('baseline', 'candidate')) {
    $output = Join-Path $replay $arm
    & $python -B $driver $arm $runner $output --freeze-revision $freeze --replay "$measurement/$arm"
    if ($LASTEXITCODE -ne 0) { throw "$arm offline replay failed." }
}
& $python -B $scorer $custody "$custody/receipt.json" "$replay/baseline" "$replay/candidate" "$replay/score.json" --freeze-revision $freeze
if ($LASTEXITCODE -ne 0) { throw 'Offline replay scoring failed.' }
& $python -B artifacts/phase06/8b-verifier-holdout/summarize_measurement.py $runner $measurement "$measurement/summary-verified.json"
if ($LASTEXITCODE -ne 0) { throw 'Capture and replay verification failed.' }
```
