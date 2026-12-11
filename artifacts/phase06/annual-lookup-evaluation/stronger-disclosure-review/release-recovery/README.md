# Release recovery results

The focused check passed all five affected cases. The full 40-question
run then passed the frozen release gate with **27 supported numeric
answers and four grounded abstentions**. Ten of the original 19 gaps
now have supported answers. Nine remain.

| Frozen scorer outcome | Original #168 | Refined batches | Heading and retry |
| --- | ---: | ---: | ---: |
| Supported numeric answers | 17 | 22 | 27 |
| Grounded abstentions | 4 | 4 | 4 |
| Evidence gaps | 19 | 11 | 9 |
| Incorrect or unsupported numeric answers | 0 | 3 | 0 |
| Unsupported abstentions | 0 | 0 | 0 |
| Emitted citations reopened | 1,675 of 1,675 | 1,789 of 1,789 | 1,796 of 1,796 |

The final run preserved all 22 previously supported answers and all four
grounded abstentions. The five improvements comprise three original gap
closures and the two Wingstop regressions restored. The other 35 cases
kept their scored outcomes.

## Original evidence review

| Recovered cases | Result |
| --- | --- |
| Align Technology FY2022–FY2024 | The original Revenue Recognition heading at `8:1359841` now accompanies both required recognition paragraphs, `8:1363805` and `8:1366730`. All three independent statement cells and required original note spans match. |
| Wingstop FY2022 and FY2024 | Each initial batch returned candidate `3` twice. One retry returned it once and the normal verifier released the answer. Both original statement amounts, periods, and required notes match. |

The first heading implementation also attached the heading to a
future-obligations paragraph and changed that paragraph's applicability
decision. The final version limits heading enrichment to original
candidate groups with recognition wording and a marked heading inside
the same numbered note. The future-obligations paragraph is absent from
all three final Align answers. The earlier-year Align answers still
include an auxiliary note about Cubicure, which Align acquired in 2024.
Their original statement cells and required scope and recognition notes
independently support the reported amounts.

The seven earlier closures retained the filings' audited basis citations.
[Independent evidence review](evidence-review.json)

## Nine original gaps remain

| Cases | Recorded stopping point |
| --- | --- |
| AbbVie FY2022–FY2024 | Revenue components still need a reconciliation to consolidated revenue. |
| Jacobs FY2023–FY2025 | The reported scope is still held on the review of the discontinued-operations disclosure. |
| Xylem FY2022–FY2024 | Revenue components still need a reconciliation to consolidated revenue. |

[Per-case reasons](remaining-gaps.json)

## Capture and offline replay

The final full run made eight live model calls, including the two
retries, and reused 655 request-matched replies. It finished the
lookups in 51.25 seconds, with a median of 0.68 seconds and inclusive
p95 of 4.03 seconds. These timings describe a selective-replay run.

- [Final five-case capture](scoped-focus-capture.zip), SHA-256
  `48773dfc1817e45c8c23899fd38e51528d3d1d6bc0a023a669b97aa6a6a35918`.
- [Final 40-question capture](scoped-full-capture.zip), SHA-256
  `ec538722111fb1eaf32a6239b23f8de62dcc6f67cc7eb8d3a116de8b5be6812a`.
- [Initial five-case capture](focus-capture.zip) and
  [initial 40-question capture](full-capture.zip). Both replay with
  the original runner at `ab40e0b`. The scoped run above supplies the
  final result. [Experiment brief](BRIEF.md)

Run from the repository root in PowerShell with the locked
`disclosure-review` environment installed.

```powershell
$env:PYTHONPATH = 'src'
$record = 'artifacts/phase06/annual-lookup-evaluation/stronger-disclosure-review/release-recovery'
foreach ($scope in @('focus','full')) {
    $retained = Join-Path build ('issue169-recovery-retained-' + [guid]::NewGuid())
    $replay = Join-Path build ('issue169-recovery-replay-' + [guid]::NewGuid())
    Expand-Archive -LiteralPath "$record/scoped-$scope-capture.zip" -DestinationPath $retained
    $focusArgs = @()
    if ($scope -eq 'focus') { $focusArgs = @('--focus') }
    & .venv/Scripts/python.exe -B scripts/compare_disclosure_recovery.py $replay --revision 4c0b787 --replay $retained @focusArgs
    if ($LASTEXITCODE -ne 0) { throw "Release recovery replay failed for $scope." }
}
```

The five-case and 40-question replays reproduce their case records and
scores byte for byte with sockets blocked.
