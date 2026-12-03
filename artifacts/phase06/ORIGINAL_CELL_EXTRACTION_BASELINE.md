# Original-cell extraction with Qwen search held fixed

Issue #95 records an experiment on five opened issuers from issue #77 that
were absent from the initial question-driven search benchmark. The experiment
asks which original-cell checks still stop extraction after search reaches the
right statement row. [Experiment issue](https://github.com/kcinimod/frag/issues/95)

Both Qwen3-4B-Instruct-2507 runs used the expanded table previews, the same
prompts and metric definitions, and the same Python evidence checks. The ten
questions cover consolidated revenue, operating income, capital expenditures,
and operating cash flow. The independent references come from the #77 revenue
reviews and the reviewed non-revenue cells in the case definitions. Exact
evidence requires agreement on the amount, fiscal interval, Inline XBRL fact,
and physical source cell. A separate run gave the same checker the reviewed
rows directly, and the revenue check scored all three displayed years per row.

| Check | Q4_K_M | Q8_0 |
| --- | ---: | ---: |
| Correct primary table opened | 10/10 | 10/10 |
| Correct first row | 10/10 | 10/10 |
| Requested amount matched | 4/10 | 4/10 |
| Requested fiscal interval matched | 4/10 | 4/10 |
| Requested Inline XBRL fact matched | 4/10 | 4/10 |
| Requested physical cell matched | 4/10 | 4/10 |
| Exact requested observations | 4/10 | 4/10 |
| Exact observations across all five revenue rows | 3/15 | 3/15 |
| Synthetic row controls | 2/2 | 2/2 |

The reviewed-row run reproduced the extraction results. Fiscal headers or
fiscal-label-to-date mapping blocked five requested observations across American
Eagle Outfitters, Buckle, and Broadcom. Booking Holdings' monetary caption,
which excepts share and per-share data, blocked its revenue observation.
Meta's three requested observations and Booking Holdings' operating cash flow
matched the original evidence. Each field count uses all ten questions as its
denominator. The four emitted observations matched on every field, and the
other six stopped before those fields could be scored. The frozen scorer
stores a single exact-match result per observation. The extra Meta FY2021
control returned no evidence. A grounded abstention would require additional
filing evidence.

Review for #95 independently reopened all 20 reference cells, covering 15
annual revenue observations and five other observations. Their displayed and
normalized amounts, Inline XBRL fact IDs, and fiscal intervals matched the
saved references, including the cells where the extractor stopped early.

Retain both search traces as the fixed regression baseline for a future
fiscal-header and monetary-scale spec. These scores measure original-cell
extraction on opened filings. Collection retrieval, applicable notes, and
full answer verification were outside the experiment.

[Evaluation cases](extractor-experiments/question-search-extraction-cases.json) ·
[Q4_K_M trace](extractor-experiments/question-extraction-q4.json.gz) ·
[Q8_0 trace](extractor-experiments/question-extraction-q8.json.gz) ·
[Reviewed-row results](extractor-experiments/question-extraction-reference-rows.json) ·
[Original filings and reference custody](FRESH_VERIFICATION_HOLDOUT.md#freeze-and-replay)

## Offline replay

Both replays block sockets, check each saved prompt, and compare the
reproduced traces byte for byte. The reviewed-row replay also reproduced the
retained JSON byte for byte. [Windows PowerShell commands](../../README.md#phase-6-original-cell-extraction-replay)
