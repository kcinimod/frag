# AbbVie and CDW FY2021 named inventory recheck (#146)

Both original FY2021 requests return an evidence gap. Each statement has three
dated annual observations. The first stopping point is issuer naming, which
leaves the lookup without a complete, unambiguous named statement period
inventory. Both requests concern one issuer's FY2021 revenue. Companion
observations are unnecessary for these requests.

| Lookup | Reopened consolidated statement | Established original intervals | Missing requirement |
| --- | --- | --- | --- |
| AbbVie FY2021 | Table 94, Consolidated Statements of Earnings heading at `8:1518507`, annual caption at `8:1519310` | January 1 through December 31 of 2022, 2023, and 2024. Year cells at `8:1520059`, `8:1519816`, and `8:1519573`, respectively. | Each interval needs an original issuer fiscal-year label or applicable naming rule. The cover at `8:474226` and the management discussion at `8:884169` describe fiscal-year closes. |
| CDW FY2021 | Table 31, Consolidated Statements of Operations heading at `8:1006366`, annual caption at `8:1007447` | January 1 through December 31 of 2022, 2023, and 2024. Year cells at `8:1008350`, `8:1008041`, and `8:1007732`, respectively. | Each interval needs an original issuer fiscal-year label or applicable naming rule. The policy at `8:1266376` specifies a recurring December 31 close. |

The returned citations reopen all six physical revenue cells with their annual
headers and Inline XBRL intervals. The two original outcomes reproduce the
[#141 repeat records](../interval-and-name-repair/captures.zip) using the
original filing bytes and questions in [custody.zip](../custody.zip). The
[#143 review](../abbvie-cdw-naming-review/README.md) contains the per-interval
locator and naming disposition. CDW's original replay retains the invalid
model naming reference at `period-names-2` from #141. The synthetic cases
below supply well-formed references for their test passages.

| Offline control | Verified outcome |
| --- | --- |
| Avnet FY2022 original | Grounded abstention preserved. The statement inventory and naming citations reopen for FY2023 through FY2025. |
| Sprouts FY2021 original | Grounded abstention preserved. The statement inventory and naming citations reopen for FY2022 through FY2024. |
| CDW complete synthetic naming | The lookup establishes all three annual names, reopens the statement and the appended naming passages, and reports FY2021 absent. |
| CDW incomplete synthetic naming | The 2023 interval lacks a name. The lookup preserves all three dated cells and reports the named inventory gap. |
| CDW conflicting synthetic naming | The December 31, 2024 interval is assigned both FY2024 and FY2025. The lookup preserves all three dated cells and reports the disagreement. |

The original case records include retained requests and replies in the #141
captures. The [synthetic records](inventory-controls.json.gz) retain the three
synthetic lookup results, requests, replies, and reopened citations. No live
model calls were used.

## Offline verification

From the repository root in PowerShell, with the project's Python environment
available, run the socket-blocked replay. The dedicated ticket worktree uses
the main checkout's virtual environment at `../../.venv/Scripts/python.exe`.

```powershell
$python = '../../.venv/Scripts/python.exe'
$env:PYTHONPATH = (Resolve-Path src).Path
& $python -B -c "import sys; sys.path.insert(0, 'artifacts/phase06'); from revenue_extraction_fresh_replay import block_sockets; import pytest; sys.addaudithook(block_sockets); raise SystemExit(pytest.main(['-q', '-p', 'no:cacheprovider', 'tests/test_annual_absence_followup.py']))"
& $python -B -m mypy --cache-dir build/mypy-146
```

Seven focused checks passed with sockets blocked. Type checking passed for 88
source files in the ticket worktree.
