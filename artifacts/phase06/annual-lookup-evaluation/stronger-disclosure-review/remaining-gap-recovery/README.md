# All 19 original annual revenue gaps pass

The frozen scorer accepted all 19 original evidence gaps as supported
numeric answers in the final 40-question run. It also preserved all 17
original supported answers and four grounded abstentions. All 1,812
emitted citations reopened against the original filings.

| Frozen scorer outcome | Original #168 | Prior release recovery | Final run |
| --- | ---: | ---: | ---: |
| Supported numeric answers | 17 | 27 | 36 |
| Grounded abstentions | 4 | 4 | 4 |
| Evidence gaps | 19 | 9 | 0 |
| Incorrect or unsupported numeric answers | 0 | 0 | 0 |
| Unsupported abstentions | 0 | 0 | 0 |
| Emitted citations reopened | 1,675/1,675 | 1,796/1,796 | 1,812/1,812 |

The final run made 21 live model calls with the pinned Qwen3-8B Q4_K_M
configuration and reused 654 replies to identical requests. The 40
questions and their expected evidence were available during refinement.
The results measure closure on that cohort.

## Last nine closures

| Issuer | Fiscal years | Original statement amounts in USD, in fiscal-year order |
| --- | --- | --- |
| AbbVie | 2022 through 2024 | 58,054,000,000 · 54,318,000,000 · 56,334,000,000 |
| Jacobs | 2023 through 2025 | 10,851,420,000 · 11,500,941,000 · 12,029,783,000 |
| Xylem | 2022 through 2024 | 5,522,000,000 · 7,364,000,000 · 8,562,000,000 |

- AbbVie and Xylem publish plain decimal Inline XBRL cells without a
  transform in otherwise fully tagged geographic breakdowns. The revised
  verifier accepts that lexical form and still checks the original visible
  value, issuer, period, currency, scale, and dimension. AbbVie table 220
  and Xylem table 114 each reconcile exactly for every relevant period.
- AbbVie's recognition policy points to Note 16 for geography and product
  disaggregation. Its Business Combinations policy establishes inclusion
  from the acquisition date. The ImmunoGen contribution at `8:2066439`
  is applicable to FY2024 and outside the two earlier observations.
- Jacobs's basis of presentation at `8:1820681` and policy at `8:1824186`
  explain that SpinCo results are reported in discontinued operations for
  all displayed periods. The instruction identifies that policy as a
  qualification of the continuing-revenue line.
- Xylem cites its original consolidation policy at `8:2004687` and
  `8:2004895`, the recognition policy block at `8:2007812`, and the
  original Evoqua announcement in the notes at `8:2000536` corroborated
  by Note 3 at `8:2119707`. The FY2022 decision classifies that acquisition
  as outside its interval.

[Original amounts, periods, geographic sums and decisions](evidence-review.json)

## Experiment and replay

The [first focused capture](first-focus-capture.zip) at `0448e8d`
accepted Jacobs and identified six numeric answers with missing policy
citations. The [next focused capture](policy-focus-capture.zip) at
`0a0bd7d` accepted all nine and exposed an early-year acquisition
classification to correct. The final checkout binds acquisition
applicability to the requested reporting interval. The model instructions
and extra disclosure discovery run through the experiment harness.
[Experiment brief](BRIEF.md)

The [40-question capture](full-capture.zip) has SHA-256
`eb9ad3c22c2aafa950fc5b52595cfadecd611068cafd87377cfc4848b761cd2a`.
Run the following PowerShell commands with the locked `disclosure-review`
environment installed. The current checkout must match the experiment
code and verifier at `358604a`. The output and extracted directories are
created for this run.

```powershell
$record = 'artifacts/phase06/annual-lookup-evaluation/stronger-disclosure-review/remaining-gap-recovery'
$retained = Join-Path build ('issue169-final-retained-' + [guid]::NewGuid())
$replay = Join-Path build ('issue169-final-replay-' + [guid]::NewGuid())
Expand-Archive -LiteralPath "$record/full-capture.zip" -DestinationPath $retained
$env:PYTHONPATH = 'src'
& .venv/Scripts/python.exe -B scripts/compare_remaining_disclosure_gaps.py $replay --revision 358604a --replay $retained
if ($LASTEXITCODE -ne 0) { throw 'Remaining-gap replay failed.' }
```

The replay checks each case record and the frozen score byte for byte with
sockets blocked. There is no UI change to review.
