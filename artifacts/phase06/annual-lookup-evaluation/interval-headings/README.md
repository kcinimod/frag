# Annual interval heading evidence (#126)

The pinned local model linked all nine reviewed annual observations through
the candidate lookup once the response schema required original source IDs.
The lookup reopened each observation's original revenue cell, annual heading,
and date or year cell.

| Filing and lookup | `e9f3224` intervals | First live intervals | Source-ID live intervals |
| --- | ---: | ---: | ---: |
| Sprouts FY2024 | 0/3 | 0/3 | 3/3 |
| Wingstop FY2024 | 0/3 | 0/3 | 3/3 |
| Becton Dickinson FY2025 | 0/3 | 0/3 | 3/3 |

The fiscal-year flow reused the pinned naming replies. Both live runs had
zero exact or incorrect fiscal-year links and zero incorrect or unsupported
numeric answers. All three lookups withheld the numeric answer. Becton
Dickinson reached monetary-caption review on the retry. The model cited the
million-dollar scale, and fiscal-year naming remained unresolved. Each score includes
the reviewed dates, accepted source locations, and remaining evidence gaps.
[First live score](first-live/score.json) · [Source-ID live score](live/score.json) · [Authored control](authored/score.json)

The first live run returned reconstructed date text in every claim's citation
field. The validator rejected those strings because they did not identify
original sources. The retry enumerated the supplied IDs in the response schema
and asked the model to copy them in order. Both runs used the approved brief's
fixed inputs. [Comparison brief](BRIEF.md)

The tests exercise neighboring columns, a displayed date that disagrees with
Inline XBRL, a missing governing heading, an unrelated caption substituted for
the shared heading, an unqualified weekly caption, and reversed citations.
Each rejected claim preserves the dated cell and gives a specific gap.
An Avnet regression control keeps all three original chains when the new
request makes no nomination and the retained chains pass validation.

## Replay

Run from the repository root in PowerShell with locked Python 3.12.14 and
zlib 1.3.2. The replay blocks sockets and compares the three retained cases
and the score byte for byte.

```powershell
$python = '.venv/Scripts/python.exe'
$artifact = 'artifacts/phase06/annual-lookup-evaluation/interval-headings'
$replay = Join-Path build ('interval-heading-replay-' + [guid]::NewGuid())
& $python scripts/compare_interval_headings.py $replay --replay "$artifact/live"
$replay = Join-Path build ('interval-heading-authored-replay-' + [guid]::NewGuid())
& $python scripts/compare_interval_headings.py $replay --replay "$artifact/authored"
& $python -m pytest -q tests/test_model_periods.py -k annual_header_chain
```

Replay the first live run using its matching revision.

```powershell
$work = Join-Path build ('interval-heading-first-replay-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $work | Out-Null
git archive --format=zip --output "$work/snapshot.zip" 8544bc1 src scripts artifacts/phase06
if ($LASTEXITCODE -ne 0) { throw 'Could not export the first live candidate.' }
Expand-Archive -LiteralPath "$work/snapshot.zip" -DestinationPath "$work/snapshot"
$snapshot = (Resolve-Path "$work/snapshot").Path
$previousPath = $env:PYTHONPATH
$previousNoUserSite = $env:PYTHONNOUSERSITE
try {
    $env:PYTHONPATH = "$snapshot/src"
    $env:PYTHONNOUSERSITE = '1'
    & $python "$snapshot/scripts/compare_interval_headings.py" "$work/replay" --replay "$artifact/first-live"
    if ($LASTEXITCODE -ne 0) { throw 'First live replay failed.' }
} finally {
    $env:PYTHONPATH = $previousPath
    $env:PYTHONNOUSERSITE = $previousNoUserSite
}
```
