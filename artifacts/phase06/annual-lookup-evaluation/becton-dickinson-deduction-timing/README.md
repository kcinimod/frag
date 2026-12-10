# Becton Dickinson revenue deduction and obligation timing (#158)

The FY2023 annual lookup now verifies **$19,372,000,000** from the original
Table 39 consolidated revenue cell at `8:1158727` for October 1, 2022 through
September 30, 2023. The FY2024 lookup reproduces the supported
**$20,178,000,000** answer and its evidence. The focused replay rebuilds
disclosure discovery from the original filing. The independent scorer
credits all four disclosure groups for both years and reopens all 138
emitted citations.
[Original filing custody](../custody.zip) · [Retained #152 requests and replies](../remaining-evidence/captures.zip)

| Original locator | FY2023 decision |
| --- | --- |
| `8:1378387` and `8:1604126` | The original policy recognizes product revenue upon transfer of control, with customer acceptance for complex installations and recognition over time for certain service contracts. |
| `8:1607567` | Rebates, sales discounts, and returns reduce gross revenue in the same period as recognition. The standing policy qualifies the consolidated amount. |
| `8:1615791` | The approximately $2.8 billion schedule concerns pending installations and unsatisfied service obligations as of September 30, 2025. Expected future recognition has no effect on FY2023 reported revenue. |
| `8:1399177` | The isolated foreign-tax expense from the Embecta spin-off is recorded within discontinued operations, separately from revenue. |

The first stopping point in #152 was applicable-note verification. The
retained reply at `notes-review-2023-2` left the grouped deduction and future
obligation excerpts unresolved while supporting the separate general
recognition policy. The lookup can now adjudicate the two excerpts
independently when the original wording establishes same-period deductions
and an unsatisfied obligation schedule measured after the selected interval.
The retained model review is identical. The result cites the original
schedule under **Future obligations outside the reporting period**.
[Earlier focused review](../becton-dickinson-qualification-review/README.md)

Two labeled derivatives move the deductions to the next period or date the
unsatisfied obligation schedule inside FY2023. Both retain the cited
disclosure gap. Two authored review variants place a supported recognition
decision later in the batch or omit support for both general policies. The
first returns FY2023 revenue with the later policy citation. The second
withholds it at the recognition gate. The independent scorer evaluates the
two original replays. The existing true revenue conflict and mixed
tax-and-revenue conflict controls also withhold the amount.

The [focused cases](cases.json.gz) record the source hashes, requests and
replies, stopping points, decisions, independent scores, and reopened
citations. The record SHA-256 is
`203d8ecf2473cd8b27aa0b575848659f77396b232277c18622b47ed0c9447d9e`.

## Offline verification

Run from the checkout root in PowerShell with the locked project
dependencies installed. The executable fallback uses the main checkout's
environment for a dedicated worktree under `build`.

```powershell
$env:PYTHONPATH = 'src'
$python = if (Test-Path '.venv/Scripts/python.exe') { '.venv/Scripts/python.exe' } else { '../../.venv/Scripts/python.exe' }
& $python -B -c "import sys; sys.path.insert(0,'artifacts/phase06'); from revenue_extraction_fresh_replay import block_sockets; import pytest; sys.addaudithook(block_sockets); raise SystemExit(pytest.main(['-q','-p','no:cacheprovider','tests/test_bdx_deduction_timing.py','tests/test_bdx_qualification_review.py']))"
```
