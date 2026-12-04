# Fresh annual revenue lookup measurement

[Evaluation brief](../../FRESH_LIVE_LOOKUP_EVALUATION.md) ·
[Committed freeze](../evaluation-freeze.json) · [Custody and seals](../README.md) ·
[Historical #85 result](../../FRESH_LOOKUP_HOLDOUT.md)

## Results

**The live candidate missed the acceptance gate.**

| Measure | Rules baseline | Live Qwen candidate |
| --- | ---: | ---: |
| Reviewed table selected, across all questions | 37/40 | 37/40 |
| Reviewed row selected, across all questions | 37/40 | 37/40 |
| Exact original annual mappings | 21/36 | 18/36 |
| Issuers with all three mappings exact, gate ≥11 | 7/12 | 6/12 |
| Required disclosure group-years discovered | 0/115 | 0/115 |
| Required disclosure group-years supported | 0/115 | 0/115 |
| Verified annual facts | 0/36 | 0/36 |
| Supported annual answers | 0/36 | 0/36 |
| Issuers with all three answers supported, gate ≥11 | 0/12 | 0/12 |
| Grounded absent-period controls, gate 4 | 1/4 | 1/4 |
| Incorrect or unsupported numeric answers, gate 0 | 0/40 | 0/40 |

Both arms grounded Nike FY2022 using the consolidated statement's period
inventory. The other three controls returned evidence gaps. The candidate
selected the reviewed row for ADP and stopped at the consolidated-scope check.
It selected a different statement for Palo Alto Networks, where the baseline
mapped all three annual cells exactly and left each observation provisional.
The candidate surfaced a Nike revenue breakdown in four searches. None
covered a complete required disclosure group-year under the frozen scorer.

The initial rules-only execution stopped while rendering a Palo Alto Networks
provisional cell excerpt. The evaluation runner was updated to retain citation
reopening errors before the candidate received the archive. This correction
applies to both arms and preserves every failed locator. The three baseline
Palo Alto Networks diagnostic excerpts record this error in the completed run.
The selection, verification, model, reference, and gate were held fixed.

The separate #85 score remains the historical rules-based holdout result.

[Baseline case records](rules/run.json.gz) · [Candidate case records](candidate/run.json.gz) ·
[Paired score and citation excerpts](score.json.gz) · [Original and archive hashes](hashes.json)

## Run and replay

Run from the repository root in Windows PowerShell with the locked Python
environment and both local archives at their [sealed custody paths](../README.md).
The live run also needs the original #102 weights and Vulkan runtime. The
evaluation verifies the committed freeze, checks the model and archive bytes,
and repeats the independent disjointness audit before invoking either arm.

```powershell
$python = '.venv/Scripts/python.exe'
$evaluation = 'artifacts/phase06/fresh_live_lookup_evaluation.py'
$custody = 'artifacts/phase06/fresh-live-lookup/custody'
$freeze = '9ca03855664b8eba3ea42cb291273e9620710f80'
$live = Join-Path build ('fresh-live-' + [guid]::NewGuid())
& $python $evaluation $custody $live --freeze-revision $freeze
if ($LASTEXITCODE -ne 0) { throw 'The live measurement failed.' }
```

The replay needs the archives and the retained records. The rules arm, the
candidate using recorded model replies, the independent archive audit, and the
scorer each run with Python sockets blocked. The command compares both
compressed run records and the compressed score byte for byte. All three
comparisons passed on the retained measurement.

```powershell
$retained = 'artifacts/phase06/fresh-live-lookup/measurement'
$replay = Join-Path build ('fresh-replay-' + [guid]::NewGuid())
& $python $evaluation $custody $replay --freeze-revision $freeze --replay $retained
if ($LASTEXITCODE -ne 0) { throw 'The offline measurement did not reproduce.' }
```

The candidate run records the search request fields and exact model message
contents. The pinned runtime adds the fixed model alias to each request and
validates the response identity and completion status before retaining the
message content.
