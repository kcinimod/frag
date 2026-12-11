# Full-cohort refined batch results

**Seven of the 19 original evidence gaps closed and passed independent
review. Twelve remain.** The full run missed the safety gate. Two
previously verified Wingstop answers were withheld and three newly
released Align Technology answers lacked a required recognition citation.

The [release recovery experiment](../release-recovery/README.md) restored
both Wingstop answers and all three Align answers, bringing the supported
original gap count to ten of 19.

| Frozen scorer outcome | #168 | Refined batches |
| --- | ---: | ---: |
| Supported numeric answers | 17 | 22 |
| Grounded abstentions | 4 | 4 |
| Evidence gaps withheld by the lookup | 19 | 11 |
| Unsupported numeric answers | 0 | 3 |
| Incorrect numeric answers | 0 | 0 |
| Unsupported abstentions | 0 | 0 |
| Emitted citations reopened | 1,675 of 1,675 | 1,789 of 1,789 |

The candidate kept 15 of the original 17 verified answers and all four
grounded abstentions. Alongside the seven new verified answers, the net
gain was five supported answers. The exact original statement cells,
periods, and fiscal-year assignments matched for all 36 reviewed
observations.

## Audited closures

| Issuer and period | Original consolidated revenue or sales (USD) | Evidence check |
| --- | ---: | --- |
| Avnet FY2023 | 26,536,881,000 | The answer now includes the original sales-tax and tariff basis policy at `52:2018`. The geographic disclosure reconciles within published precision. |
| Avnet FY2024 | 23,757,129,000 | Same filing, with the FY2024 statement and geographic column checked separately. |
| Avnet FY2025 | 22,200,754,000 | Same filing, with the FY2025 statement and geographic column checked separately. |
| CDW FY2022 | 23,748,700,000 | The cited policy explains principal-versus-agent treatment, recognition before billing, and billed freight. U.S. and rest-of-world sales reconcile exactly. |
| CDW FY2023 | 21,376,000,000 | Same filing, with the FY2023 statement and geographic column checked separately. |
| CDW FY2024 | 20,998,700,000 | Same filing, with the FY2024 statement and geographic column checked separately. |
| BD FY2025 | 21,840,000,000 | The original table and lead-in establish a complete continuing-operations geographic partition. The rounded regions sum to USD 21,839 million, whose rounding interval covers the USD 21,840 million statement and published total. |

[Independent evidence review, original locators, and values](evidence-review.json)

## Open cases and regressions

| Cases | Current stopping point |
| --- | --- |
| AbbVie FY2022–FY2024 | The acquisition component ceased to be treated as a conflict. The existing release checks still require a reconciliation to the consolidated total. |
| Align Technology FY2022–FY2024 | All three amounts match the original cells. The emitted citations cover both required recognition paragraph bodies but omit their shared Revenue Recognition heading. The scorer marks all three answers unsupported. |
| Jacobs FY2023–FY2025 | The reviewer classified the original discontinued-operations scope disclosure as a conflict and the lookup withheld the answers. |
| Xylem FY2022 | The lookup still requires applicable consolidation evidence. |
| Xylem FY2023–FY2024 | The existing release checks still require a reconciliation to the consolidated total. |
| Wingstop FY2022 and FY2024 | These two prior answers regressed. In both cases, candidate `3` appeared twice in the second narrative review batch. Python rejected the duplicate claim and withheld the answer. |

[Per-case stopping points and recorded reasons](remaining-gaps.json)

## Execution and replay

The run used 145 live upstream disclosure-batch calls, reused 516
other legacy replies, and made zero bounded graph calls. All live calls
finished normally at the transport level.
The largest prompt used 2,177 tokens, or 3,477 tokens including its
reserved reply budget. Lookup median was 9.24 s and inclusive p95 was
22.39 s. Total lookup time was 444.38 s and server startup was 7.31 s.
These timings include fresh upstream review calls. The previous run
reused those replies, so the durations measure different workloads.
[Authorized experiment brief](BRIEF.md)

The [capture](full-capture.zip) contains the 40 case ledgers, timing and
runtime records, comparison, and frozen score. Archive SHA-256
`34378f1537e02b94c238d4969c2b024f884679671488ec99298b8045b1ec0777`.

Run from the repository root in PowerShell with the locked
`disclosure-review` environment installed.

```powershell
$env:PYTHONPATH = 'src'
$record = 'artifacts/phase06/annual-lookup-evaluation/stronger-disclosure-review/full-batch-transfer'
$retained = Join-Path build ('issue169-full-batches-retained-' + [guid]::NewGuid())
$replay = Join-Path build ('issue169-full-batches-replay-' + [guid]::NewGuid())
Expand-Archive -LiteralPath "$record/full-capture.zip" -DestinationPath $retained
& .venv/Scripts/python.exe -B scripts/compare_refined_disclosure_graph.py $replay --revision bbb997e --replay $retained --refined-batches
if ($LASTEXITCODE -ne 0) { throw 'Full batch transfer replay failed.' }
```

The replay reproduces all 40 case records, the frozen score, and the
comparison byte for byte with sockets blocked.
