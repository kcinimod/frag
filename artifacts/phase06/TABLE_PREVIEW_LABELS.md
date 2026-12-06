# Table previews with labels in filing order

**Question.** Does giving Qwen more labels in filing order help it open the
reviewed consolidated revenue table and choose the reviewed row?

**Baseline and variant.** Use the retained Q4_K_M expanded previews as the
baseline. The variant keeps the headings and opening labels and replaces the
320-character keyword highlight with up to 320 characters of subsequent labels
in filing order. Qwen judges relevance during its existing table-selection call.

**Fixed inputs.** Use the same 13 opened filings, two synthetic controls,
original questions and review, Qwen weights and decoding settings, 7,800-byte
batch budget, maximum of two opened tables, and row prompts and checks.

**Scoring and decision.** Compare reviewed table opened, reviewed row nominated,
and reviewed row first, plus the absent and distractor controls and request
count. This is an exploratory comparison on opened filings. Use it to decide
whether the preview variant merits further evaluation.

## Results

| Measure | Keyword highlights | Labels in filing order |
| --- | ---: | ---: |
| Reviewed table opened | 12/13 | 12/13 |
| Reviewed row nominated | 11/13 | 11/13 |
| Reviewed row ranked first | 9/13 | 8/13 |
| Exact requested-period evidence | 7/13 | 7/13 |
| Synthetic search controls passed | 2/2 | 2/2 |
| Model requests across all cases | 117 | 132 |

The variant ranked Pfizer's reviewed row first and moved the reviewed Urban
Outfitters and Lockheed Martin rows to alternate nominations. Both previews
missed Intuit at table selection and General Dynamics at row nomination.
The variant did not improve recall on these opened filings. The experiment
leaves the keyword preview as the default.

Both arms reproduced their saved requests and results byte for byte with
sockets blocked. [Baseline trace](unfamiliar-filing-search/q4-k-m.json.gz) ·
[Variant trace](unfamiliar-filing-search/q4-k-m-document-order-labels.json.gz)

## Run and replay on Windows

Use the locked Python environment and the cached Qwen3 4B Q4_K_M weights and
Vulkan runtime from the [unfamiliar-filing search](UNFAMILIAR_FILING_SEARCH.md).

```powershell
$script = 'artifacts/phase06/question_driven_search.py'
$cases = 'artifacts/phase06/unfamiliar-filing-search/cases.json'
$out = Join-Path build ('document-order-labels-' + [guid]::NewGuid())
.venv/Scripts/python.exe $script q4-k-m $out --cases $cases --document-order-labels
```

Add `--replay artifacts/phase06/unfamiliar-filing-search/q4-k-m-document-order-labels.json.gz`
with a new output directory to regenerate the requests with sockets blocked
and check the result byte for byte against the retained run.
