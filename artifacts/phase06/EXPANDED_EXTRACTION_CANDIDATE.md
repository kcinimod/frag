# Expanded revenue extraction candidate

Issue #67 matches all **48 reviewed observations across 16 filings** on
the expanded development cohort. All 48 remain provisional. The sealed
#65 holdout is reserved for a separate evaluation.

The holdout candidate is `a7a301627ca1cd25649fa9ca60a44da69f176e48`.
The candidate audit records the Git revision and SHA-256 of each archived
production file. It also retains the original filing hashes, reviewed
cells, extracted periods and amounts, and verification requirements for
each observation.
[Candidate audit](expanded-extraction/candidate-audit.json.gz)

## Development results

| Batch | Reviewed rows | Exact observations | Complete issuers | Verified observations |
| --- | ---: | ---: | ---: | ---: |
| Pinned #66 baseline | 8/16 | 9/48 | 3/16 | 0/48 |
| Statement recognition and row selection | 15/16 | 9/48 | 3/16 | 0/48 |
| Fiscal mapping, amount columns, and remaining heading and unit forms | 16/16 | 48/48 | 16/16 | 0/48 |

The first batch recovered seven rows. Their existing period-mapping stops
remained, along with the Johnson & Johnson heading stop. The second batch
resolved those stops and matched the reviewed start, end, fiscal label,
value cell, raw amount, exact normalized amount, scale, currency, and scope
for every reviewed observation, including 36/36 on the new development
filings and 12/12 on the #61 regressions. Normalized dollar amounts are compared as
exact decimals so Starbucks values such as `37184400000.0` match
`37184400000`. The #66 audit still reproduces byte for byte.
[Batch 1 audit](expanded-extraction/selection-batch-audit.json.gz) ·
[Pinned baseline](EXPANDED_EXTRACTION_BASELINE.md)

| Issuer | Exact fiscal years in candidate | Remaining verification requirements for those observations |
| --- | --- | --- |
| Lowe's | 2022–2024 | Statement issuer, fiscal calendar, applicable notes, supplied company conflict |
| TJX | 2023–2025 | Statement issuer, fiscal calendar, applicable notes, supplied company conflict |
| Ross Stores | 2022–2024 | Statement issuer, fiscal calendar, applicable notes |
| Williams-Sonoma | 2022–2024 | Statement issuer, fiscal calendar, applicable notes |
| Starbucks | 2023–2025 | Statement issuer, fiscal calendar, applicable notes |
| Texas Instruments | 2022–2024 | Statement issuer, fiscal calendar, applicable notes, supplied company conflict |
| Qualcomm | 2023–2025 | Statement issuer, fiscal calendar, applicable notes |
| AMD | 2022–2024 | Statement issuer, fiscal calendar, applicable notes |
| Exxon Mobil | 2022–2024 | Statement issuer, fiscal calendar, applicable notes |
| Caterpillar | 2022–2024 | Statement issuer, fiscal calendar, applicable notes |
| Union Pacific | 2022–2024 | Statement issuer, fiscal calendar, applicable notes |
| Honeywell | 2022–2024 | Applicable notes |
| Dollar General | 2022–2024 | Statement issuer, fiscal calendar, applicable notes |
| Johnson & Johnson | 2022–2024 | Statement issuer, fiscal calendar, applicable notes |
| Best Buy | 2023–2025 | Statement issuer, fiscal calendar, applicable notes |
| Macy's | 2022–2024 | Statement issuer, fiscal calendar, applicable notes |

Qualcomm, AMD, and Honeywell already matched all nine of their observations
in the baseline. The other thirteen issuers account for the 39 additional
matches. The expanded layouts require the visible column and scale, fiscal
focus, SEC CIK, and inline annual context and amount to reconcile. An
unfamiliar total can qualify through tagged revenue and original
same-period component rows. The familiar label set stays fixed.

## Offline regressions

- Opened #54 and #59 matched 21/21 and 12/12 observations. Both #59
  absent-target controls returned no candidate and no observations.
  [Opened-cohort replay](expanded-extraction/candidate-opened-replay.json.gz)
- The earlier and opened filing workflows matched 60/60 complete saved
  responses and 274/274 original citation responses with sockets blocked.
  The matches include 24 lookups, 24 growth calculations, eight grounded
  unavailable outcomes, and four evidence-unavailable outcomes.
- Synthetic controls exercise competing statements and fiscal headers,
  conflicting date labels, week counts, scales and fiscal focus, a
  non-10-K cover, and missing currency evidence in one fiscal column.
  Three historical #70 replay records report a changed rules-only
  result. Their ordinary filing results and accepted or rejected locator
  retries still match the saved payloads.

## Reproduce on Windows

Run from the repository root with the project Python environment and the
opened #54 and #59 custody bundles available for the second command.

```powershell
$candidate = 'a7a301627ca1cd25649fa9ca60a44da69f176e48'
$run = Join-Path 'build' ('issue67-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $run -Force | Out-Null
.venv/Scripts/python.exe artifacts/phase06/audit_expanded_extraction.py "$run/candidate.json" --candidate $candidate
if ($LASTEXITCODE -ne 0) { throw 'Candidate audit failed.' }

$bundle = "$run/source.zip"
git archive --format=zip "--output=$bundle" $candidate src/frag
if ($LASTEXITCODE -ne 0) { throw 'Could not archive candidate production source.' }
$previousPythonPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = "$(Resolve-Path $bundle)/src"
    .venv/Scripts/python.exe artifacts/phase06/revenue_extraction_followups.py ../FRAG-SEC-Holdout-54 ../FRAG-SEC-Holdout-59 "$run/opened.json"
    if ($LASTEXITCODE -ne 0) { throw 'Opened extraction replay failed.' }
} finally {
    $env:PYTHONPATH = $previousPythonPath
}
Get-FileHash "$run/candidate.json", "$run/opened.json"
```

The expected uncompressed SHA-256 hashes are
`740b87b599c1735378888ec8c250cba62a667e46fd5ce1f9a58394354f255c8c`
for `candidate.json` and
`05f838d0507dcedefb781b2ac185d15cd0604bb5e1f01a98635ca6ed52bea272`
for `opened.json`.
