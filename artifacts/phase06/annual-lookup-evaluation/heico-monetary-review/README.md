# HEICO monetary evidence review (#147)

All three annual revenue lookups kept their original Table 26 net sales
cells and named October 31 intervals. The retained #141 caption reply
quoted a dollar marker in the locator field. The lookup now resolves the
marker to the selected cell when it appears immediately before that
cell's single tagged amount and has a unique eligible source. The monetary
review receives the complete original cell text and its physical locator.
The established Inline XBRL checks confirm the visible scale, currency,
period, and amount before applicable-note review.

| Request | Reporting interval | Original value and visible currency locator | Inline XBRL fact locator | Amount in USD |
| --- | --- | --- | --- | ---: |
| FY2023 | 2022-11-01 through 2023-10-31 | Table 26, row 5, cell 8 at `8:847068` | `8:847291` | 2,968,105,000 |
| FY2024 | 2023-11-01 through 2024-10-31 | Table 26, row 5, cell 5 at `8:846503` | `8:846726` | 3,857,669,000 |
| FY2025 | 2024-11-01 through 2025-10-31 | Table 26, row 5, cell 2 at `8:845939` | `8:846162` | 4,485,044,000 |

The original caption at `8:843230` prints the scale in thousands.
Every original revenue tag uses scale 3 and references the USD unit,
whose measure reopens at `8:13061`. Each returned revenue citation
reopens the original period, currency marker, unit, and scale. The filing
bytes and source hash are in the [original custody archive](../custody.zip).

In the [#141 repeat](../interval-and-name-repair/captures.zip), all three
lookups stopped before the monetary review. In the focused replay, each
passes the monetary check and reaches applicable-note review. The retained
model responses include no HEICO applicable-note decisions. This replay
records the seven attempted review batches in each request as unavailable.
Each lookup therefore still withholds a numeric answer pending assessment
of consolidation, revenue recognition, revenue breakdown, and any
applicable qualifications. The displayed cells remain available as
provisional observations.

| Control | Expected result |
| --- | --- |
| Ambiguous currency marker in the original context | A synthetic additional eligible dollar marker makes the copied symbol ambiguous. The requested cell remains dated with a monetary gap. |
| Wrong-column locator | An authored reply names the FY2024 cell for FY2025. The original FY2025 cell remains dated with a scope gap. |
| Missing currency marker | A synthetic removal of the FY2025 symbol leaves the selected cell without a visible currency locator. |
| Missing printed scale | A synthetic substitution removes the scale declaration. The Inline XBRL scale alone leaves a monetary gap. |
| Conflicting tagged currency | The synthetic CAD unit conflicts with the original visible USD evidence. The lookup retains the dated cell and currency disagreement. |
| Conflicting tagged scale | The synthetic scale of millions conflicts with the original caption in thousands. The lookup retains the dated cell and scale disagreement. |

All six controls stop before applicable-note review for the requested year.
The [focused records](cases.json.gz) contain every issued request, retained
or authored reply, model unavailability record, opened citation, and
case outcome. The three original case replays use the exact #141
caption request and reply with a new authored monetary audit reply at the
model boundary. The synthetic derivatives preserve physical coordinates
and record their source hashes. The replay compares the full generated
records against the retained records.

## Offline verification

Run from the root of the ticket or integration worktree in PowerShell.
The commands use the main checkout's Python environment.

```powershell
$python = '../../.venv/Scripts/python.exe'
$env:PYTHONPATH = (Resolve-Path src).Path
& $python -B -c "import sys; sys.path.insert(0, 'artifacts/phase06'); from revenue_extraction_fresh_replay import block_sockets; import pytest; sys.addaudithook(block_sockets); raise SystemExit(pytest.main(['-q', '-p', 'no:cacheprovider', 'tests/test_heico_monetary_review.py']))"
& $python -m mypy --cache-dir build/mypy-147
```

Nine focused checks passed with sockets blocked. Type checking passed for
88 source files in the ticket worktree.
