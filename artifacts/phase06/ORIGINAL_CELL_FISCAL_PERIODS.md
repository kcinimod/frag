# Original-cell fiscal periods

The offline prototype resolves split dates, full dates, and fiscal-year
labels against the original annual statement columns. It checks each
physical value cell's same-issuer Inline XBRL duration and uses the filing's
fiscal year focus to reconcile calendar-year rollovers. The result includes
locators for the operative headers, filing fiscal year focus, tag, and
value. [Issue #97](https://github.com/kcinimod/frag/issues/97)

## Results on the opened cohort

| Measure | #95 baseline | Q4_K_M | Q8_0 | Reviewed rows |
| --- | ---: | ---: | ---: | ---: |
| Exact previously blocked requested observations | 0/5 | 5/5 | 5/5 | 5/5 |
| Exact annual revenue observations for AEO, BKE, and AVGO | 0/9 | 9/9 | 9/9 | 9/9 |
| Exact requested observations across the cohort | 4/10 | 9/10 | 9/10 | 9/10 |
| Exact annual revenue observations across the cohort | 3/15 | 12/15 | 12/15 | 12/15 |

Both replay arms opened the correct primary table and selected the reviewed
first row for all ten questions. Both retained the two synthetic row-control
outcomes and the Meta FY2021 evidence gap. All four previously exact
requested observations stayed exact. The two non-revenue recoveries were
Buckle operating income (FY2024, USD 241,364,000) and Broadcom capital
expenditures (FY2024, USD −548,000,000). Broadcom's expenditure tag uses
plain decimal text without a format attribute.

For the ten requested observations, each candidate arm matched 9 amounts,
10 fiscal intervals, 10 Inline XBRL fact IDs, and 10 physical cells. Across
all 15 annual revenue observations, each arm matched 12 amounts and all 15
intervals, IDs, and cells. Booking Holdings' three revenue observations
still stop at the monetary caption. Their displayed amounts are available,
and their normalized amounts remain unreached. The field results report
amount agreement only when both the displayed and normalized amounts can
be compared. These are provisional extractions from opened filings.

[Q4_K_M field results](fiscal-periods/q4.json) ·
[Q8_0 field results](fiscal-periods/q8.json) ·
[Reviewed-row field results](fiscal-periods/reviewed-rows.json)

## Offline replay

Run from the repository root in PowerShell with the project's locked Python
environment. The replay blocks sockets and checks the saved model prompts
before reusing the replies. The original #95 commands still reproduce the
two baseline traces and reviewed-row report byte for byte.
[Baseline commands](../../README.md#phase-6-original-cell-extraction-replay)

```powershell
$out = Join-Path build ('fiscal-periods-' + [guid]::NewGuid())
$script = 'artifacts/phase06/question_driven_search.py'
$traces = 'artifacts/phase06/extractor-experiments'
$cases = Join-Path $traces 'question-search-extraction-cases.json'
$retained = 'artifacts/phase06/fiscal-periods'
$arms = @(@{ Name = 'q4'; Quantization = 'q4-k-m' }, @{ Name = 'q8'; Quantization = 'q8-0' })
foreach ($arm in $arms) {
    $name = $arm.Name
    $trace = Join-Path $traces "question-extraction-$name.json.gz"
    .venv/Scripts/python.exe $script $arm.Quantization (Join-Path $out $name) --cases $cases --expanded-inventory --replay $trace --rescore
    if ($LASTEXITCODE -ne 0) { throw "$name candidate replay failed" }
    if ((Get-FileHash "$out/$name/field-results.json").Hash -ne (Get-FileHash "$retained/$name.json").Hash) {
        throw "$name per-field report differs"
    }
}
.venv/Scripts/python.exe $script q4-k-m (Join-Path $out 'reviewed-rows') --cases $cases --reference-rows --rescore
if ($LASTEXITCODE -ne 0) { throw 'Reviewed-row candidate replay failed' }
if ((Get-FileHash "$out/reviewed-rows/reference-rows.json").Hash -ne (Get-FileHash "$retained/reviewed-rows.json").Hash) {
    throw 'Reviewed-row per-field report differs'
}
```
