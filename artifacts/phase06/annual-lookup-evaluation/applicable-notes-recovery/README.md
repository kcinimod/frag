# Applicable notes and answer verification (#136)

[Approved comparison brief](BRIEF.md)

The comparison uses the normal annual lookup with the accepted #134
statement, reporting intervals, issuer fiscal-year links, and monetary
evidence fixed. The runner checks upstream requests and replies against
the [#134 capture](../combined-gap-recovery/README.md). The separate scorer
uses the frozen #124 reference passages and reopens every emitted citation
against the original filing.

## Results

All six comparison gates passed. The 17 targets retained their original
revenue cells and fiscal-year links, with 56 of 58 required disclosure groups
credited, up from 26. Five targets qualified for a numeric answer and the
Sprouts FY2024 control stayed supported. The scorer reopened all 498
citations across the 18 lookups and found zero incorrect or unsupported
answers.

| Issuer and target years | Credited groups, #134 → #136 | Supported answers and remaining gaps |
| --- | ---: | --- |
| Avnet FY2023–FY2025 | 6 → 9 of 9 | All three cite the original gross-versus-net policy with its governing recognition paragraph. The review still needs a breakdown reconciled to consolidated revenue. |
| Becton Dickinson FY2023–FY2025 | 0 → 12 of 12 | All three cite consolidation, recognition, gross-versus-net accounting and disaggregation. The review still flags the discontinued-operations expense as conflicting. FY2023 also has an unresolved recognition decision on a deductions passage. |
| CAVA FY2022–FY2024 | 6 → 12 of 12 | The in-restaurant and digital policy and the separate CPG policy are credited for all three years. FY2022 returned $564,119,000 and FY2023 returned $728,700,000. A deferred-tax passage still has an unresolved decision for FY2024. |
| Deckers FY2023–FY2025 | 10 → 10 of 10 | FY2025 returned $4,985,612,000. The qualification decisions below still withhold FY2023 and FY2024. |
| Sprouts FY2022–FY2023 | 4 → 6 of 6 | Both disaggregation columns passed. FY2022 returned $6,404,223,000 and FY2023 returned $6,837,384,000. |
| Wingstop FY2022–FY2024 | 0 → 7 of 9 | The review credited the FY2024 disaggregation passage. It classified the FY2022 and FY2023 tables of royalty revenue, advertising fees and franchise fees as incomplete breakdowns. Those three original annual columns still lack a reconciliation to consolidated revenue. |

The final comparison reused filing-level discovery 12 times. Across the
18 cases, discovery took 0.33 s and applicability review took 135.51 s,
including 135.29 s across 75 local model calls. The retained #134 review
took 109.58 s across 66 calls. Neither run truncated a disclosure reply.
Observed median and inclusive p95 lookup wall times were 5.53 s and 16.37 s
in the focused run, versus 8.56 s and 43.35 s for those cases in #134. The
focused run replays upstream replies and overlapped repository tests, which
limits direct lookup latency comparisons. The first candidate credited 55
groups. A narrower review for breakdowns exposed omitted and duplicate
decisions on the supported control. The final variant restored the prior
qualification instructions and constrained the number of breakdown decisions
to the number of candidates.

[Source hashes, records, model replies, timings, and score](captures.zip)

Capture SHA-256:
`85630693a5e02f28b9f469fda2c7efdb89a89da779080f784fa2e860510fa74a`.

## Deckers verification stops in #134

All three facts were provisional with `applicable_notes` as their sole
unresolved requirement, despite credit for every required disclosure group.
The review treated the different points at which control transfers across
sales channels as an unresolved recognition conflict. It also asked for
Note 2 when reviewing its standalone heading, even though the statement
reference was reviewed with the original note body in separate candidates.

| Fiscal year | Additional #134 blockers recorded by applicability review |
| --- | --- |
| FY2023 | Segment recast, goodwill impairment, hedge gains reclassified to net sales, and deferred revenue and loyalty balances from a later period |
| FY2024 | Segment recast, goodwill impairment, hedge gains reclassified to net sales, and deferred revenue and loyalty balances |
| FY2025 | Variable lease payments and deferred revenue for loyalty programs |

The candidate reviews the recognition rule with its channel-specific terms
and treats a note heading as context for a claim. The lookup keeps the
reconciliation requirement even when it can cite a breakdown of some
components from the requested year. To pass the arithmetic check, the
components must carry checked revenue tags for distinct members of one
Inline XBRL axis. The lookup excludes subtotals and unrelated numeric rows.

| Fiscal year | Final verification condition in #136 |
| --- | --- |
| FY2023 | An unresolved qualification decision on the segment recast at line 8, character 1420616. The passage describes changes in segment presentation and the review still needs to establish how those changes apply to the annual consolidated observation. |
| FY2024 | An unresolved stock-split decision at line 8, character 1421462 and a conflicting doubtful-accounts decision at line 8, character 1453364. The ledger records the model's decisions even though those passages describe share counts and receivables. |
| FY2025 | All checks passed. The ledger retained the original Sanuk held-for-sale disclosure and the annual revenue disaggregation. |

## Capture and replay

Run from the repository root in Windows PowerShell with the locked Python
3.12.14 and zlib 1.3.2 environment. The live command verifies the pinned
original inputs, model weights, and runtime before starting the local server.

```powershell
$python = '.venv/Scripts/python.exe'
$live = Join-Path build ('applicable-notes-live-' + [guid]::NewGuid())
& $python scripts/compare_applicable_notes.py $live
if ($LASTEXITCODE -ne 0) { throw 'Applicable-note capture failed.' }
```

The replay command blocks sockets. It verifies the unchanged original inputs,
compares all 18 canonical case records byte for byte, and regenerates the
score using the retained live timing records.

```powershell
$python = '.venv/Scripts/python.exe'
$evidence = 'artifacts/phase06/annual-lookup-evaluation/applicable-notes-recovery'
$retained = Join-Path build ('applicable-notes-retained-' + [guid]::NewGuid())
$replay = Join-Path build ('applicable-notes-replay-' + [guid]::NewGuid())
Expand-Archive -LiteralPath "$evidence/captures.zip" -DestinationPath $retained
& $python scripts/compare_applicable_notes.py $replay --replay $retained
if ($LASTEXITCODE -ne 0) { throw 'Applicable-note replay failed.' }
```

The synthetic controls use the same lookup path. They cover missing,
conflicting, out-of-period, and wrong-scope disclosures and check that
rejected cases preserve the revenue cell, partial note citations, and the
unmet verification requirement. The wrong-period and wrong-scope controls
both report missing annual consolidated breakdown evidence. A separate
control supplies a matching total beside incomplete components and a store
count that would close the difference if treated as revenue.

```powershell
& $python -m pytest -p no:cacheprovider -q tests/test_model_periods.py -k 'cites_original_disclosures or targeted'
if ($LASTEXITCODE -ne 0) { throw 'Applicable-note regression checks failed.' }
```
