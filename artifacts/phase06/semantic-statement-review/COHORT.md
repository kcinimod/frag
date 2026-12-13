# Semantic statement review cohort

Use the [comparison brief](COMPARISON_BRIEF.md) for the question set, pinned runtime and independent scoring protocol. The 40-question comparison reuses the retained Intel 4B and RTX 8B no-deadline correctness run as its baseline.

## Offline baseline qualification

Run these commands in Windows PowerShell from the comparison checkout. The paths below use the existing FRAG worktrees and locked Python environment. Set the paths to the corresponding local locations when running from a different checkout. The baseline directory includes its original `score.json`. The scorer opens the sealed independent references, and only the runner archive is passed to the lookup worker.

```powershell
$python = '../issues-180-181-integration/.venv/Scripts/python.exe'
$revision = '358604ab63e42f6d7bcf3b486c9d0a626b7b2721'
$baseline = '../intel-4b-residency-probe/filings-8fc5c1db'
$custody = '../issue-180/build/holdout-custody/sealed'
$measurement = Join-Path build ('baseline-qualification-' + [guid]::NewGuid())
$env:PYTHONPATH = 'src'
& $python -B scripts/run_semantic_statement_comparison.py $revision "$custody/runner/inputs.zip" "$measurement/replay" --replay $baseline
if ($LASTEXITCODE -ne 0) { throw 'Historical capture replay failed.' }
$scorer = 'scripts/score_semantic_statement_comparison.py'
& $python -B $scorer $custody $baseline $baseline $revision "$measurement/baseline-score"
if ($LASTEXITCODE -ne 0) { throw 'Historical capture scoring failed.' }
& $python -B $scorer $custody $baseline "$measurement/replay" $revision "$measurement/replay-score"
if ($LASTEXITCODE -ne 0) { throw 'Historical replay scoring failed.' }
foreach ($file in @('score.json', 'comparison.json')) {
    $left = (Get-FileHash -LiteralPath "$measurement/baseline-score/$file").Hash
    $right = (Get-FileHash -LiteralPath "$measurement/replay-score/$file").Hash
    if ($left -ne $right) { throw "Score replay differs for $file." }
    Write-Output "$file $left"
}
```

The runner blocks sockets and checks all 40 historical case records byte for byte. The scorer independently counts 21 exact original value cells, three exact issuer fiscal-year links, and 186 reopened citations. The two score files and two comparison files agree byte for byte. The comparison identifies this procedure as `historical_baseline_self_check` and leaves candidate acceptance unset.

## Regression verification

Run the Python checks from the integration checkout in Windows PowerShell.

```powershell
$python = '../issues-180-181-integration/.venv/Scripts/python.exe'
$env:PYTHONPATH = 'src'
$testTemp = Join-Path build ('suite-final-' + [guid]::NewGuid())
& $python -B -m mypy
& $python -B -m pytest -q -p no:cacheprovider --basetemp $testTemp
```

At the corrected revision, typechecking passed for 111 source files. The full suite finished with 996 passed, six skipped, and eight failures. The same eight tests also failed in the unchanged `a786826` worktree. They cover older disclosure replay fixtures and a parametrized Phase 6 end-to-end replay fixture.

Both original #181 arms also replayed from the retained archive at their pinned revisions. All 80 case records matched byte for byte with sockets blocked. [Historical replay commands](../8b-verifier-holdout/MEASUREMENT.md#replay-with-sockets-blocked)

| Baseline qualification file | SHA-256 |
| --- | --- |
| Opened `score.json` | `a95d20a84c599e75801fc86fd129681dcd5b1b94eda50fb3f2281ff96d76e4bc` |
| `comparison.json` | `66cfcb4b39da38d78aa71a44d79695fbc87efd3dc0da749c9b914c6af81755b6` |

The statement citation audit also drew on the five accepted #183 controls. The 45 cited heading, row-label, and amount spans reopened to the checked text. An out-of-range earnings locator in each control recorded a source error.

## Candidate capture and replay

Set `$revision` to the reviewed candidate commit from #183 and `$runtimeRoot` to the original FRAG checkout containing both local model files and the pinned Vulkan runtime. Use the same locations for `$python`, `$baseline` and `$custody` as above. Run the capture with the agreed brief, then keep the generated capture directory. It contains the source pin, server commands and logs, per-case requests and replies, and timing files.

```powershell
$measurement = Join-Path build ('semantic-review-' + [guid]::NewGuid())
$candidate = Join-Path $measurement candidate
$runner = Join-Path $custody 'runner/inputs.zip'
$driver = 'scripts/run_semantic_statement_comparison.py'
$scorer = 'scripts/score_semantic_statement_comparison.py'
$env:PYTHONPATH = 'src'
& $python -B $driver $revision $runner $candidate --runtime-root $runtimeRoot
if ($LASTEXITCODE -ne 0) { throw 'Candidate capture failed.' }
```

For the approved repeat, set `$firstCapture` to the first candidate's complete
40-case capture and `$revision` to the corrected source revision. Use a new
output directory and add `--reuse-live` to the live command.

```powershell
& $python -B $driver $revision $runner $candidate --runtime-root $runtimeRoot --reuse-live $firstCapture
if ($LASTEXITCODE -ne 0) { throw 'Candidate repeat capture failed.' }
```

The repeat preserves the first candidate's aliases and within-filing cache
rules. Its `run.json` identifies the first capture and its
`transport-provenance.jsonl` records which transport requests used a retained
reply and which went to the local model. Within-filing cache hits remain in
the frozen per-case records. Replay the resulting mixed capture with the usual
`--replay` command.

For the approved IDT follow-up, set `$verifiedMixedCapture` to the completed,
socket-verified second capture and pin `$revision` to the reviewed correction
revision. Select a new output directory and explicitly enable recorded outcomes.
This mode preserves matching local-model replies that reached their token limit
or failed claim validation. A transport error, invalid server envelope, or changed
request requires a live call.

```powershell
& $python -B $driver $revision $runner $candidate --runtime-root $runtimeRoot --reuse-live $verifiedMixedCapture --reuse-recorded-outcomes
if ($LASTEXITCODE -ne 0) { throw 'Targeted follow-up capture failed.' }
```

After the usual socket-blocked replay, audit the journal against the verified
second capture. The audit reads the follow-up's reuse policy from its receipt
and checks the saved requests, reply outcomes, and replay bytes.

```powershell
& $python -B scripts/semantic_statement_provenance.py $runner $verifiedMixedCapture $candidate --replay $replay
if ($LASTEXITCODE -ne 0) { throw 'Targeted follow-up transport audit failed.' }
```

After capture, run the scorer against both arms. Replay the candidate with sockets blocked, then score the replay using the same historical baseline. Setting `$candidate` to the retained capture directory allows these PowerShell commands to run separately from live capture.

```powershell
$replay = Join-Path $measurement replay
& $python -B $scorer $custody $baseline $candidate $revision "$measurement/live-score"
if ($LASTEXITCODE -ne 0) { throw 'Candidate scoring failed.' }
& $python -B $driver $revision $runner $replay --replay $candidate
if ($LASTEXITCODE -ne 0) { throw 'Candidate replay failed.' }
& $python -B $scorer $custody $baseline $replay $revision "$measurement/replay-score"
if ($LASTEXITCODE -ne 0) { throw 'Candidate replay scoring failed.' }
foreach ($file in @('score.json', 'comparison.json')) {
    $left = (Get-FileHash -LiteralPath "$measurement/live-score/$file").Hash
    $right = (Get-FileHash -LiteralPath "$measurement/replay-score/$file").Hash
    if ($left -ne $right) { throw "Score replay differs for $file." }
    Write-Output "$file $left"
}
```

Inspect `live-score/comparison.json` for completed cases, the first stopping point and its diagnostic per question, matching cells and fiscal-year links, disclosure coverage, citation reopening, supported answers, grounded abstentions, and evidence gaps. `cohort_acceptance` applies the #182 requirements. `historical_evidence_decision` records the original frozen scorer's decision, including its required supported answer gain and four grounded absence controls.

For the repeat, audit the first capture and the corrected capture against the same runner. This checks which replies came from the first capture and verifies that the corrected replay preserves the transport journal and all case bytes.

```powershell
& $python -B scripts/semantic_statement_provenance.py $runner $firstCapture $candidate --replay $replay
if ($LASTEXITCODE -ne 0) { throw 'Corrected capture provenance failed verification.' }
```
