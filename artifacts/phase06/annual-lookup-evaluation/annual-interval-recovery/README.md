# Original annual reporting intervals (#137)

The pinned comparison recovered all 12 target annual reporting intervals
and preserved all six previously exact Avnet and Sprouts intervals. It held
the #134 original statements, rows, value cells, and Inline XBRL contexts
fixed. This focused comparison ends at interval verification. Issuer
fiscal-year naming and applicable-note verification have separate gates.

[Approved brief](BRIEF.md) · [Frozen score](live/score.json.gz) · [GitHub issue](https://github.com/kcinimod/frag/issues/137)

| Filing | Exact intervals before / after | Original heading evidence |
| --- | ---: | --- |
| AbbVie | 0 / 3 | Table 94, line 8, character 1519310. The leading stub prints “years ended December 31” beside the three year cells. |
| Align | 0 / 3 | Table 27, line 8, character 997868. The spanning “Year Ended December 31” header governs the three year columns. |
| Jacobs | 0 / 3 | Table 40, above the grid, line 8, character 1431324. The title’s adjacent “For the Fiscal Years Ended” caption lists the three dates, each confirmed by its own column heading. |
| Xylem | 0 / 3 | The original outside title is at line 8, character 1669424. Table 37 prints the governing “Year Ended December 31” stub at character 1670326 on the same row as the three year cells. |
| Avnet | 3 / 3 | Table 43, line 44, character 8081. The three chains each include a separate month/day cell. |
| Sprouts | 3 / 3 | Table 31, line 8, character 791813. The “Year Ended” heading governs the full dates, including January 1, 2023 for FY2022. |

Each compressed case record contains the original filing hash, selected
statement and row, the new model request and full reply, timing, and
reopened dated-cell citations. The citations include the original header
chain and the Inline XBRL start and end. The retained score includes the
historical request and response and the independent match to each observed
cell and interval.

## Pinned runtime and controls

The six calls used the #134 weight and binary hashes, Qwen3-4B-Instruct-2507
Q4_K_M, llama.cpp b6500, Vulkan1, and the 8,192-token context. Each call
reserved 900 tokens for generation. Align used 413 prompt tokens plus the
900-token reserve. Its retained call used 7,565 prompt tokens plus the same
reserve, which exceeded the budget by 273 tokens. The failed historical
reply is retained in the score and exercised at the lookup model boundary.

| Focused model call measure | Retained #134 | Scoped candidate |
| --- | ---: | ---: |
| Calls | 6 | 6 |
| Truncations | 0 | 0 |
| Other failures | 1 | 0 |
| Median | 2.79 s | 2.30 s |
| Inclusive p95 | 6.29 s | 6.70 s |
| Model call wall time | 22.70 s | 19.23 s |

These are interval-stage call timings from separate sessions, excluding
startup. The candidate p95 was higher because the first AbbVie call took
8.12 s. The other five calls each took 1.99–2.43 s. The candidate
reused #134 replies for unchanged statement selection and period requests.
It made one fresh scoped request per filing.

The first variant recovered 10 target intervals and four regression
intervals. The prompt revision recovered all 12 targets and three
regression intervals. Its Avnet nominations omitted month/day fragments.
The final candidate reopens a prior valid chain if the fresh nomination
only omits sources from it and the complete chain still passes all checks.
Wrong-column, conflicting-date, outside-scope, and exhausted-budget
controls retained the original dated cell while withholding the interval.

## PowerShell replay

Run from the repository root with the existing Python 3.12 environment.
Choose a fresh output path for each invocation. Socket-blocked replay
compares all six case records and the score byte for byte.

```powershell
$retained = 'artifacts/phase06/annual-lookup-evaluation/annual-interval-recovery/live'
.venv/Scripts/python.exe scripts/compare_scoped_intervals.py .venv/issue137-replay --replay $retained
.venv/Scripts/python.exe -m pytest tests/test_model_periods.py -k scoped_interval_lookup -p no:cacheprovider
```
