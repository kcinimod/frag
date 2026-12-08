# Revised claim protocol regression check

The revised candidate doubled exact original revenue-cell coverage from 9 to 18 of 36. It established zero exact fiscal-year links and returned no numeric answers. It missed the original adoption gates on this recheck of the opened cohort.

The [brief](BRIEF.md) describes the comparison. The revised candidate at `e9f3224` ran all 40 questions across the same 12 original filings. The [original evaluation](../README.md) supplies the held-out baseline, previous candidate, frozen scoring rules and source archives.

| Measure | Frozen baseline | Previous candidate | Revised candidate |
| --- | ---: | ---: | ---: |
| Exact original cells | 12 | 9 | 18 |
| Exact fiscal-year links | 12 | 0 | 0 |
| Grounded abstentions | 1 | 0 | 0 |
| Supported numeric answers | 0 | 0 | 0 |
| Incorrect fiscal-year links | 0 | 0 | 0 |
| Incorrect or unsupported numeric answers | 0 | 0 | 0 |
| Reopened citations | 1 | 33 | 63 |
| Local model calls | 90 | 85 | 125 |
| Lookup time, excluding startup | 60.9 s | 96.5 s | 148.9 s |

The revised candidate added all nine cells for Avnet, Becton Dickinson, and Deckers relative to the previous candidate. Statement-selection stops fell from 29 to 19. The remaining 21 lookups stopped at extraction. Sprouts obtained fiscal-year naming claims, but the interval claims omitted the shared annual header. Becton Dickinson reached period interpretation, where the cited headers did not align with the value columns. No lookup reached applicable-note review.

## Retained evidence and offline replay

The [candidate capture](candidate-captures.zip) contains 40 case records with exact requests, replies, and timings. The [score](score.json.gz), [timings](timings.json), and [replay receipt](replay-receipt.json) record the result. The offline check reproduced all 40 revised case records and the score byte for byte. It uses the frozen baseline capture with the revised candidate records and runs with Python sockets blocked.

Run from the repository root in PowerShell using the locked Python 3.12.14 and zlib 1.3.2 environment.

```powershell
$python = '.venv/Scripts/python.exe'
$evidence = 'artifacts/phase06/annual-lookup-evaluation'
$result = "$evidence/claims-regression"
$revision = 'e9f32241031657edf2da849a1d9deb7032b92b09'
$freeze = '5a62023f7f2dc1ed0848df231f3cd11a37b64763'
$work = Join-Path build ('annual-claim-replay-' + [guid]::NewGuid())
$custody = Join-Path $work 'custody'
$original = Join-Path $work 'original'
$saved = Join-Path $work 'saved'
$snapshot = Join-Path $work 'snapshot'
$replay = Join-Path $work 'replay'
Expand-Archive -LiteralPath "$evidence/custody.zip" -DestinationPath $custody
Expand-Archive -LiteralPath "$evidence/captures.zip" -DestinationPath $original
Expand-Archive -LiteralPath "$result/candidate-captures.zip" -DestinationPath $saved
git archive --format=zip --output "$work/snapshot.zip" $revision
if ($LASTEXITCODE -ne 0) { throw 'Could not export the candidate revision.' }
Expand-Archive -LiteralPath "$work/snapshot.zip" -DestinationPath $snapshot
New-Item -ItemType Directory -Path "$replay/candidate" -Force | Out-Null
Copy-Item -LiteralPath "$original/baseline" -Destination $replay -Recurse
$previousPath = $env:PYTHONPATH
$previousNoUserSite = $env:PYTHONNOUSERSITE
try {
    $snapshotPath = (Resolve-Path $snapshot).Path
    $env:PYTHONPATH = "$snapshotPath/src;$snapshotPath/artifacts/phase06;$snapshotPath/scripts"
    $env:PYTHONNOUSERSITE = '1'
    & $python artifacts/phase06/annual_lookup_measurement.py candidate "$custody/runner/inputs.zip" "$replay/candidate" --worker --replay "$saved/candidate"
    if ($LASTEXITCODE -ne 0) { throw 'Candidate replay failed.' }
} finally {
    $env:PYTHONPATH = $previousPath
    $env:PYTHONNOUSERSITE = $previousNoUserSite
}
& $python artifacts/phase06/score_annual_lookup_measurement.py $custody $replay "$work/score.json.gz" --freeze-revision $freeze
if ($LASTEXITCODE -ne 0) { throw 'Scoring the replay failed.' }
if ((Get-FileHash "$work/score.json.gz").Hash -ne (Get-FileHash "$result/score.json.gz").Hash) {
    throw 'Scored replay differs.'
}
```

The original live capture used [run.py](run.py). Copy it into a new directory directly under `build` and run it with the locked Python environment to repeat the live regression check with the pinned local model and runtime.
