# Original-cell monetary captions

The offline checker reads Booking Holdings' statement declaration,
“(In millions, except share and per share data),” as the monetary scale for
consolidated revenue. It retains the original caption locator and checks
the scale, currency, and signed amount against the Inline XBRL fact in
each physical value cell. An external caption must follow the statement
heading without an intervening section. Conflicting currency or scale
declarations yield an evidence gap.
[Issue #98](https://github.com/kcinimod/frag/issues/98)

| Fiscal year | Displayed amount | Normalized USD | Inline XBRL fact ID |
| --- | ---: | ---: | --- |
| FY2022 | 17,090 | 17,090,000,000 | `f-207` |
| FY2023 | 21,365 | 21,365,000,000 | `f-206` |
| FY2024 | 23,739 | 23,739,000,000 | `f-205` |

Both saved Qwen runs and the independently reviewed rows match the
amount, fiscal interval, Inline XBRL fact ID, and physical cell for all
10 requested observations and all 15 annual revenue observations. All
four fields were reached for every scored observation. The three
Booking Holdings amounts were the only unreached fields among these
observations at the #97 checkpoint.
[Fiscal-period checkpoint](ORIGINAL_CELL_FISCAL_PERIODS.md)

The Qwen runs retained all 10 correct primary tables and first rows.
Booking Holdings' operating cash flow and every other #97 case result
matched the retained candidate reports. Meta FY2021 and the two
synthetic row controls still emitted no evidence, so their amount,
interval, tag, and cell fields remained unreached. These are provisional
extractions on opened filings.

[Q4_K_M field results](monetary-captions/q4.json) ·
[Q8_0 field results](monetary-captions/q8.json) ·
[Reviewed-row field results](monetary-captions/reviewed-rows.json)

## Validation

- `.venv/Scripts/mypy.exe --cache-dir build/issue98-mypy` passed for all
  73 configured source files.
- `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_original_cell_periods.py`
  passed all 39 focused tests.
- `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --basetemp (Join-Path build ('issue98-suite-' + [guid]::NewGuid()))`
  passed 547 tests with four skipped.

## Offline replay

Run from the repository root in PowerShell with the locked Python
environment. The replays block sockets and check the saved prompts.
The #95 baseline commands reproduced both original traces and the
reviewed-row report byte for byte.
[Baseline commands](../../README.md#phase-6-original-cell-extraction-replay)

```powershell
$out = Join-Path build ('monetary-captions-' + [guid]::NewGuid())
$script = 'artifacts/phase06/question_driven_search.py'
$traces = 'artifacts/phase06/extractor-experiments'
$cases = Join-Path $traces 'question-search-extraction-cases.json'
$retained = 'artifacts/phase06/monetary-captions'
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
