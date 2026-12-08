# Annual revenue lookup measurement

The model-led candidate missed the adoption thresholds for [issue #124](https://github.com/kcinimod/frag/issues/124). It linked nine exact original cells, established zero exact fiscal-year links, and lost the baseline's grounded absence for CDW FY2021. Both arms withheld a numeric answer on all 40 questions.

## Paired results

The [freeze](freeze.json) pins the #119 baseline at `029bbff` and the candidate at `7a12152`. Both ran complete lookups from the same original Form 10-K bytes and questions. The [custody receipt](receipt.json) records 12 issuer families, 36 present-period questions, four absence controls, and 120 independently reviewed applicable-disclosure group-years. The paired [score](score.json.gz) identifies each changed case.

| Check | Baseline | Candidate |
| --- | ---: | ---: |
| Exact original cells, of 36 | 12 | 9 |
| Exact fiscal-year links, of 36 | 12 | 0 |
| Incorrect fiscal-year links | 0 | 0 |
| Supported numeric answers | 0 | 0 |
| Incorrect or unsupported numeric answers | 0 | 0 |
| Grounded abstentions, of four absence controls | 1 | 0 |
| Other evidence gaps | 39 | 40 |
| Reopened citations | 1 | 33 |
| Local model requests | 90 | 85 |
| Reused replies within the same filing | 212 | 210 |
| Model requests that did not finish | 0 | 1 |
| Total lookup time, excluding startup | 60.87 s | 96.53 s |
| Lookup p50 / p95 | 0.27 / 5.69 s | 0.32 / 7.79 s |
| Local server startup | 5.96 s | 3.42 s |

The candidate added the six exact original cells for Sprouts Farmers Market and Wingstop and lost nine for Becton Dickinson, Xylem, and Align Technology. It retained CDW's three original cells as dated evidence. The model failed to establish an acceptable statement in 29 candidate cases and stopped at period interpretation in the remaining 11. The candidate made zero monetary-caption or applicable-note calls in the normal cohort run.

The [migration audit](INVENTORY_AUDIT.md) records the implemented evidence paths. Development controls with retained or authored replies exercise external statement headings, explicit fiscal naming conventions, absence with reopened original headers, and a statement cross-reference whose unresolved disclosure prevents verification. The historical [#123 replay](../model-notes/README.md) also remains a development check. The paired score uses the issuer-disjoint cases.

The candidate met the two zero-error thresholds. The losses in original cells, fiscal-year links and grounded absence, along with zero gains in supported answers or grounded abstentions, fail the approved coverage gates. The candidate remains an evaluation path.

## Reproduce on Windows

The [custody archive](custody.zip) contains the sealed runner and scorer archives. The [capture archive](captures.zip) contains the requests, replies, failures, lookup ledgers, and per-question timings for both arms. The [replay receipt](replay-receipt.json) records 81 byte-identical files produced with Python sockets blocked, including the paired score. The replay uses the locked Python 3.12.14 and zlib 1.3.2 environment and requires only the preserved archives.

Run from the repository root in PowerShell.

```powershell
$python = '.venv/Scripts/python.exe'
$freeze = '5a62023f7f2dc1ed0848df231f3cd11a37b64763'
$evidence = 'artifacts/phase06/annual-lookup-evaluation'
$work = Join-Path build ('annual-lookup-replay-' + [guid]::NewGuid())
$custody = Join-Path $work 'custody'
$saved = Join-Path $work 'captures'
$offline = Join-Path $work 'offline'
Expand-Archive -LiteralPath "$evidence/custody.zip" -DestinationPath $custody
Expand-Archive -LiteralPath "$evidence/captures.zip" -DestinationPath $saved
$runner = Join-Path $custody 'runner/inputs.zip'
foreach ($arm in @('baseline', 'candidate')) {
    & $python artifacts/phase06/annual_lookup_measurement.py $arm $runner (Join-Path $offline $arm) --replay (Join-Path $saved $arm) --freeze-revision $freeze
    if ($LASTEXITCODE -ne 0) { throw "$arm replay failed." }
}
& $python artifacts/phase06/score_annual_lookup_measurement.py $custody $offline (Join-Path $offline 'score.json.gz') --freeze-revision $freeze
if ($LASTEXITCODE -ne 0) { throw 'Paired scoring failed.' }
if ((Get-FileHash "$offline/score.json.gz").Hash -ne (Get-FileHash "$saved/score.json.gz").Hash) {
    throw 'Scored replay differs.'
}
```

For a fresh capture of the two frozen arms, use the same `$python`, `$freeze`, `$work`, `$custody` and `$runner` variables. The capture verifies the Qwen3-4B-Instruct-2507 Q4_K_M weights and llama.cpp runtime against the retained settings. It runs one model server at a time on loopback.

```powershell
$live = Join-Path $work 'live'
foreach ($arm in @('baseline', 'candidate')) {
    & $python artifacts/phase06/annual_lookup_measurement.py $arm $runner (Join-Path $live $arm) --freeze-revision $freeze
    if ($LASTEXITCODE -ne 0) { throw "$arm capture failed." }
}
& $python artifacts/phase06/score_annual_lookup_measurement.py $custody $live (Join-Path $live 'score.json.gz') --timings (Join-Path $live 'timings.json') --freeze-revision $freeze
if ($LASTEXITCODE -ne 0) { throw 'Paired scoring failed.' }
```
