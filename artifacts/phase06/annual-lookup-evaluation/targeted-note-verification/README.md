# Targeted applicable-note verification (#130)

[Approved brief](BRIEF.md)

The comparison used the nine Sprouts, Avnet, and Deckers lookups newly
reachable in #128 and Avnet FY2022 as a grounded-abstention control. The
reviewer received the original statement references, shortlisted policy
passages, and original table context. The lookup reused discovery for later
questions on the same filing and reviewed each observation independently.
Replaying the original upstream requests and replies held selection, period
evidence, issuer fiscal-year names, and monetary evidence fixed.

The independent coverage score counts a passage only when the shortlist
includes the complete reviewed heading and evidence spans from the frozen
#124 review. The answer score also requires the final supported claims to cite
those passages, alongside the original value and period evidence. The scorer
receives the review separately from the lookup. [Historical comparison](../fiscal-period-regression/README.md)

## Final comparison

| Measure on the nine target lookups | #128 wider scan | Targeted |
| --- | ---: | ---: |
| Independently reviewed disclosure group-years in discovery | 22/28 | 28/28 |
| Exact fiscal-year links | 9/9 | 9/9 |
| Supported numeric answers | 0 | 1 |
| Incorrect fiscal-year links | 0 | 0 |
| Incorrect or unsupported numeric answers | 0 | 0 |
| Discovery model-call wall time | 748.74 s | 0 s |
| Review model-call wall time | 655.66 s | 62.44 s |
| Discovery live calls / reused replies / truncated calls | 128 / 256 / 76 | 0 / 0 / 0 |
| Review live calls / reused replies / truncated calls | 54 / 0 / 14 | 42 / 0 / 0 |
| All live model calls / reused replies | 237 / 369 | 97 / 113 |
| Full lookup p95 | 393.81 s | 42.14 s |

Targeted disclosure stages took 62.65 s total, including 0.11 s for discovery
and 62.54 s for review. The #128 timing records contain elapsed time by model
call. Its 1,404.40 s in disclosure calls alone provides a lower bound on its
disclosure elapsed time. On the same call-time basis, the targeted route
took 62.44 s, about 96% less. The nine-case full lookup p95 fell 89%.

| Filing | Cold lookup, wider scan → targeted | Later lookups, wider scan → targeted |
| --- | ---: | ---: |
| Sprouts FY2024 | 327.37 s → 23.48 s | FY2023 66.24 s → 3.48 s, FY2022 65.98 s → 3.63 s |
| Avnet FY2025 | 295.28 s → 24.23 s | FY2024 61.26 s → 3.60 s, FY2023 59.57 s → 3.61 s |
| Deckers FY2025 | 438.10 s → 54.08 s | FY2024 89.68 s → 14.50 s, FY2023 95.57 s → 14.82 s |

Each filing reused its discovery on both later lookups. All eight remaining
target cases retained specific evidence gaps. The separate Avnet FY2022
control remained a grounded abstention and reopened all four citations.
Missing, conflicting, out-of-period, wrong-scope, and truncated evidence
controls withheld amounts at the normal lookup boundary. The result qualifies
the route for the combined opened-cohort check under #129.

The candidate reviews prose from numbered statement references and sends
table cells through the original annual reconciliation checks. Broadening
its use requires checking qualifications found only in a linked table and
acquisition or reclassification language embedded within a policy paragraph.

## Reopened Sprouts FY2024 evidence

The frozen scorer credited **$7,719,290,000** of consolidated revenue for
FY2024. The original statement reports `7,719,290` in thousands of dollars for
the year ended December 29, 2024. All 17 answer citations reopened against
the same original filing hash.

| Evidence | Original HTML locator |
| --- | --- |
| Consolidated statement value | Table 31, line 8, character 793412 |
| Basis of presentation and consolidation | Line 8, characters 999884 and 1000279 |
| Revenue recognition heading and policy | Line 8, characters 1052089 and 1052276 |
| ASC 606 disaggregation lead-in and annual total | Line 8, characters 1540093 and 1552189 |
| Corroborating accounting-policy fiscal calendar | Line 8, character 1009320 |

The accounting-policy calendar corroborates the assigned interval and sits
alongside the original naming citation from #128. The date, fiscal-year name,
currency, scale, and normalized amount match the fixed observation. The
full reopened passages are in `final/SFM-2024.json.gz` within the capture.

## Variants

- The first variant used the existing review format with a smaller source set.
  Sprouts FY2024 reached review and withheld its amount. The driver stopped
  after capturing this case because it read the plain timing record as gzip.
- The second variant attached the validated table total and annual header to
  the review candidate. It located all 28 required disclosure group-years
  against 22 in the wider scan, but no lookup qualified. Its p95 was 44.04 s.
- The third variant grouped policies, qualifications, and reconciliations
  into separate requests. It preserved both zero-error gates and reached a
  p95 of 41.16 s. The model still assessed some recognition policies against
  the statement amount.
- The fourth variant used a policy-specific applicability prompt with issuer,
  period, and scope. The frozen scorer rejected the resulting Sprouts FY2024
  numeric answer because its citations omitted the reviewed accounting-policy
  fiscal calendar. Its p95 was 43.72 s.
- The final variant reopened that original calendar as corroboration for the
  established observation. It also reviewed the original prose behind
  numbered statement references and checked components within the cited
  reconciliation.

## Replay

Use the repository's locked Python 3.12.14 and zlib 1.3.2 environment from
PowerShell. The driver verifies the frozen input hashes and reproduces all ten
canonical lookup records and the canonical score with Python sockets blocked.
The [capture](captures.zip) also contains live timings and exploratory
variants. Its SHA-256 is
`8c1274c758d0cd90c7dd2eeeb856fd9c4eb87cb3b4e2f010bfd27f5377e4e204`.
The capture records the deterministic planner's request alias so replay
reproduces its metadata under another local default configuration. All live
filing interpretation used the pinned #128 model.

```powershell
$python = '.venv/Scripts/python.exe'
$evidence = 'artifacts/phase06/annual-lookup-evaluation/targeted-note-verification'
$retained = Join-Path build ('targeted-notes-retained-' + [guid]::NewGuid())
$replayed = Join-Path build ('targeted-notes-replay-' + [guid]::NewGuid())
Expand-Archive -LiteralPath "$evidence/captures.zip" -DestinationPath $retained
& $python scripts/compare_targeted_notes.py $replayed --replay (Join-Path $retained final)
if ($LASTEXITCODE -ne 0) { throw 'Targeted-note replay failed.' }
```

To measure the nine lookups and absence control against the pinned local
runtime, omit the replay argument and use a new output directory.

```powershell
$live = Join-Path build ('targeted-notes-live-' + [guid]::NewGuid())
& $python scripts/compare_targeted_notes.py $live
if ($LASTEXITCODE -ne 0) { throw 'Targeted-note capture failed.' }
```
