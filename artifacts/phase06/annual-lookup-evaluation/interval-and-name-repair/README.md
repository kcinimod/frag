# Annual interval and fiscal-year naming repair (#141)

The focused regression exercises the normal annual revenue lookup with
the six Becton Dickinson and Jacobs questions and their retained
[#134](../combined-gap-recovery/README.md) and
[#140](../post-134-evidence-recovery/README.md) records. This check uses
retained and authored replies at the local model boundary.

| Check | Observed result |
| --- | --- |
| Becton Dickinson FY2023–FY2025 | All three original revenue cells and issuer names reopen. Each citation includes the shared September 30 heading and its own Table 39 year cell. Each interval begins October 1 of the prior year. |
| Becton Dickinson heading and tagged start controls | The lookup retains the dated cell and reports an interval gap for missing headings, a neighboring year cell, a conflicting close, and a conflicting tagged start. |
| Becton Dickinson review boundary | The three cases reach applicable-note review on the same original revenue cells as #134. The focused controls withhold the amounts pending disclosure verification. |
| Jacobs FY2023–FY2025 | All three dated cells reopen with the issuer's Friday-closest-to-September-30 policy. The original SpinCo divestiture passage leaves the fiscal-year names unresolved. Each request stops before monetary and applicable-note review. |
| Jacobs naming controls | A direct name and an ordered name-to-date assignment establish the expected intervals. Conflicting names leave a specific evidence gap and stop before monetary review. These controls use labeled synthetic derivatives. |

Run the focused checks from the repository root in PowerShell.

```powershell
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_model_periods.py -k 'becton_dickinson_lookup or jacobs_lookup'
.venv/Scripts/python.exe -m mypy --cache-dir build/issue141-mypy
```

The focused check passed all 16 cases. Type checking passed for 86
source files. The live comparison and byte-for-byte offline replay
are pending agreement on the [pinned comparison brief](BRIEF.md).
