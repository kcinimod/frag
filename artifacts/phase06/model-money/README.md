# Model-led monetary captions

[Issue #122](https://github.com/kcinimod/frag/issues/122) adds monetary
caption interpretation to the annual revenue lookup candidate.

## Development check

Compare the rule-based monetary gate from issue #121 with the model-led
monetary gate on the same CrowdStrike and Dollar Tree 10-Ks, annual lookup
questions, and Qwen weights. Fix the original bytes, statement and fiscal
period replies, disclosure checks, planner, and citation reopening. Check
each reported year against the previously reviewed amount and original cell.
Record the governing monetary caption, currency evidence, structured
agreement, additional calls, and any lookup gaps. Use labeled offline
controls for unfamiliar wording, contradictory units and adjacent-table
ownership. This check informs whether the #122 slice is ready for integration
with the remaining candidate work. The held-out adoption evaluation belongs
to [issue #124](https://github.com/kcinimod/frag/issues/124).

## Results

The baseline and candidate matched all six annual cell links, currency and
scale mappings. The live Qwen3-4B-Instruct-2507 Q4_K_M statement and period
requests and replies were identical to those in the baseline. The candidate
added two monetary requests per filing. Both current-year lookups continued
to withhold a numeric answer pending applicable disclosure verification.

| Original 10-K | Current fiscal year | Original value cell | Original monetary caption | Normalized observation |
| --- | --- | --- | --- | ---: |
| CrowdStrike | FY2025 | Table 28, row 7, cell 2 | HTML line 8, character 1073880, before the table | USD 3,953,624,000 |
| Dollar Tree | FY2024 | Table 31, row 6, cell 3 | Table 31, row 3, cell 1 | USD 17,578,500,000 |

Both captions except per-share data. Each observation also cites the
dollar marker in its column and the Inline XBRL currency measure.
The verified Autodesk lookup control returns USD 6,131,000,000 with a
synthetic fiscal-year naming passage. Its labeled monetary variants
exercise unfamiliar wording both in and outside the table, including before
the statement title and in an explicitly associated span. The model sees
table footer declarations alongside headers. The controls withhold answers
for conflicting and unresolved captions, a preceding table's caption or
explicit description, a year used as a unit, a currency marker in another
column, invalid references and quotes, and conflicting Inline XBRL scale
or currency. These controls use authored replies.

The candidate considers captions in the selected table and preceding
inter-table text. External ownership and the interpretation of the quoted
text remain model judgments. Exact quoted text must resolve to an eligible
original reference. Repeated wording requires a specific reference ID.

## Offline replay

Run from the repository root in PowerShell. Both runs use the same
[original input archive](../model-periods/inputs.zip). The retained
[candidate run](live-run.json.gz) has SHA-256
`0be1105cd30ec53875ea46525587b255b3291ac4e9d2443a9a72e1c419b6c0fa`.
Replay blocks Python sockets, validates each model request and checks the
result byte for byte. The retained runtime uses Python 3.12.14 and zlib 1.3.2.

```powershell
$output = Join-Path build ('issue122-replay-' + [guid]::NewGuid())
.venv/Scripts/python.exe scripts/lookup_model_periods.py $output `
    --inputs artifacts/phase06/model-periods/inputs.zip `
    --inputs-sha256 97857029f28dfb02c95d55c1c5bbe09064575ed7e61f8e3043a2db326d99996d `
    --model-statements --model-money --replay artifacts/phase06/model-money/live-run.json.gz
```

The [baseline replay](../model-statements/README.md#reproduce-offline)
uses the rule-based monetary gate. Run the authored-reply controls with
`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_model_periods.py`.
