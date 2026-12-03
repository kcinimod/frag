# Original-cell monetary caption ownership

The offline checker reopens monetary captions in the preserved HTML. An
external caption can follow the consolidated statement heading across a
matching issuer name or reporting-period text. An intervening section or
table breaks that association. The checker also reads declarations in the
table caption and in header cells that govern the requested value. It
withholds evidence when applicable declarations conflict.

Qwen3 4B's original table and row nominations were held fixed. For Merck and
Colgate-Palmolive, the replay supplied the saved caption ID as a source
locator after the #98 checker reported a monetary caption gap. Python
established the caption's scope and checked the physical cell, fiscal
interval, currency, scale, and signed Inline XBRL amount. Each provisional
observation includes the caption and statement-heading locators.
[Issue #99](https://github.com/kcinimod/frag/issues/99)

| Filing | Governing caption | Exact annual observations |
| --- | --- | ---: |
| American Eagle Outfitters | (In thousands, except per share amounts) | 3/3 |
| Buckle | (Amounts in Thousands Except Per Share Amounts) | 3/3 |
| Broadcom | (In millions, except per share data) | 3/3 |
| Meta | (In millions, except per share amounts) | 3/3 |
| Booking Holdings | (In millions, except share and per share data) | 3/3 |
| Merck | ($ in millions except per share amounts) | 3/3 |
| Colgate-Palmolive | (Dollars in Millions Except Per Share Amounts) | 3/3 |

The trial matched all 21 reviewed observations on amount, fiscal interval,
Inline XBRL ID, and physical value cell. The two known wrong `C4` proposals
in the synthetic notes and segment cases reached the Python gate and
returned caption-scope gaps despite matching the value's currency and
scale. The shares-only and conflicting-scale controls also emitted no
observation. The focused tests cover conflicting declarations, an invalid
locator, and an in-table caption scoped to a different value column.
[Trial results](statement-caption-scope/caption-trial.json) ·
[Saved Qwen3 4B requests and replies](qwen-caption-checker/qwen3-4b/run.json.gz)

Both frozen #95 model traces replayed with the same requests and results.
The candidate preserved every #98 case outcome across both Qwen
quantizations and the reviewed-row run, including Booking Holdings'
operating cash flow, the synthetic row controls, and Meta FY2021.
[Q4 results](statement-caption-scope/q4.json) ·
[Q8 results](statement-caption-scope/q8.json) ·
[Reviewed rows](statement-caption-scope/reviewed-rows.json)

The 15-filing reviewed-row transfer check rose from 18/45 to 24/45 exact
observations. It preserved all 18 prior matches and recovered six across
Merck and Colgate-Palmolive. The transfer report records 12 fiscal-period
stops separately. CSX and Yum stop at additional period labels. Church &
Dwight and Urban Outfitters stop at the fiscal-year focus check.
[Transfer results](statement-caption-scope/transfer.json) ·
[Pinned #98 transfer report](original-cell-transfer/candidate.json)

## Offline replay

Run from the repository root in PowerShell with the locked Python
environment. The replay blocks socket operations, checks frozen inputs,
and validates the saved row-search requests.

```powershell
$out = Join-Path build ('statement-caption-scope-' + [guid]::NewGuid())
$retained = 'artifacts/phase06/statement-caption-scope'
.venv/Scripts/python.exe artifacts/phase06/statement_caption_replay.py $out
if ($LASTEXITCODE -ne 0) { throw 'Statement caption replay failed' }
foreach ($name in @('caption-trial', 'q4', 'q8', 'reviewed-rows', 'transfer')) {
    if ((Get-FileHash "$out/$name.json").Hash -ne (Get-FileHash "$retained/$name.json").Hash) {
        throw "$name report differs"
    }
}
```

## Validation

- `.venv/Scripts/mypy.exe --cache-dir build/issue99-mypy` passed all 73
  configured source files.
- `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_original_cell_periods.py`
  passed 55 tests.
- `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --basetemp (Join-Path build ('issue99-suite-' + [guid]::NewGuid()))`
  passed 563 tests with four skipped.
