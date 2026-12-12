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

## Evidence gap diagnosis

Both arms used the same Qwen3-4B CPU server command apart from the model
alias. All 83 candidate upstream requests matched baseline payloads by case
and stage after excluding the alias. The candidate reached no 8B disclosure
requests. The 90-second limit was the client's wait per model request,
inherited from #57 (`74bad45`) and carried into the freeze. Lookup latency
was report-only. [Client timeout](../revenue_selection_model.py)

Prompt lengths varied, with logged examples of 728, 1,423, 2,046, and
3,096 input tokens. The 2,046-token prompt took 69.4 seconds to evaluate in
the baseline, followed by 9.3 seconds of generation. Candidate evaluations
of that prompt took 176–204 seconds before generation. The candidate log
records 82 cancellations before the canceled task began while a different
task occupied the only slot. Some tasks later started or finished after
their caller had timed out. This explains how timeouts propagated to later
requests. The capture did not establish the cause of the lower CPU
throughput. [Retained server logs](capture-receipt.json)

The baseline's 31 statement-scope stops included 28 cases with a timeout.
The other three were Vestis FY2023–FY2025. The 4B model nominated the correct
revenue row at table 13, row 4, and its review returned `supported`. The
Python heading check rejected the original title, `Consolidated and Combined
Statements of Income (Loss)`. The heading predicate accepted the plain
`Consolidated Statements of Income` control and rejected both the `and
combined` and `(Loss)` variants separately.
[Statement validation](../../../src/frag/annual_statement_claims.py)

The seven baseline period gaps were Interface's four questions and
Forestar's three. Interface's claims omitted the governing annual-duration
heading. Forestar's fiscal-year claims cited invalid references. The two
Northwest Pipe disclosure gaps retained exact fiscal-year links and cited
recognition policy. Consolidation and revenue disaggregation coverage
remained incomplete. [Original evidence audit](ORIGINAL_REVIEW.md)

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
path for `$measurement`. The freeze uses Python 3.12.14 and zlib 1.3.2.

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

Run from the integration checkout in PowerShell with the locked environment
installed. Set `$custody` and `$capture` to the local evidence locations. The
runner checks each deterministic case against its live bytes. The separate
scorer reopens the original evidence.

```powershell
$record = 'artifacts/phase06/8b-verifier-holdout'
$receipt = Get-Content -Raw -LiteralPath "$record/capture-receipt.json" | ConvertFrom-Json
$freeze = $receipt.freeze_revision
$custody = '../issue-180/build/holdout-custody/sealed'
$capture = '../issue-181/build/measurement/retained-capture.zip'
$measurement = Join-Path build ('issue181-replay-' + [guid]::NewGuid())
if ((Get-FileHash -LiteralPath $capture).Hash -ne $receipt.capture_sha256) { throw 'Capture archive digest differs.' }
Expand-Archive -LiteralPath $capture -DestinationPath $measurement
$inputDirectory = Join-Path $measurement input
New-Item -ItemType Directory -Path $inputDirectory -ErrorAction Stop | Out-Null
$runner = Join-Path $inputDirectory inputs.zip
Copy-Item -LiteralPath "$custody/runner/inputs.zip" -Destination $runner -ErrorAction Stop
$python = '.venv/Scripts/python.exe'
$driver = 'scripts/run_annual_verifier_holdout.py'
$scorer = 'artifacts/phase06/score_annual_verifier_holdout.py'
$replay = Join-Path $measurement replay
foreach ($arm in @('baseline', 'candidate')) {
    $output = Join-Path $replay $arm
    & $python -B $driver $arm $runner $output --freeze-revision $freeze --replay "$measurement/$arm"
    if ($LASTEXITCODE -ne 0) { throw "$arm offline replay failed." }
}
& $python -B $scorer $custody "$custody/receipt.json" "$replay/baseline" "$replay/candidate" "$replay/score.json" --freeze-revision $freeze
if ($LASTEXITCODE -ne 0) { throw 'Offline replay scoring failed.' }
$summary = Join-Path $measurement 'summary-verified.json'
& $python -B "$record/summarize_measurement.py" $runner $measurement $summary
if ($LASTEXITCODE -ne 0) { throw 'Capture and replay verification failed.' }
if ((Get-FileHash -LiteralPath "$replay/score.json").Hash -ne $receipt.score_sha256) { throw 'Replayed score digest differs.' }
if ((Get-FileHash -LiteralPath $summary).Hash -ne $receipt.summary_sha256) { throw 'Measurement summary digest differs.' }
```
