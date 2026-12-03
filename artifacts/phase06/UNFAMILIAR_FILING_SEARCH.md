# Qwen3 4B search on unfamiliar filings

## Experiment brief

**Question.** How often does question-driven search find the consolidated
annual revenue table and row on filings outside its earlier search trials?

**Baseline and changed variable.** Use the #95 expanded-inventory prompts
with Qwen3-4B-Instruct-2507 Q4_K_M as the paired baseline. Repeat with Q8_0.
The earlier #95 results provide historical context for both quantizations.

**Fixed inputs.** Use the preserved 10-Ks and one annual consolidated
revenue question per issuer from the 15-filing reviewed-row transfer set.
Exclude Merck and Colgate-Palmolive because the caption trial already ran
this search on them. Preserve the earlier synthetic absent and distractor
controls. Both arms use the same original bytes, question order, prompts,
candidate IDs, local Vulkan runtime, decoding settings, and existing checker.
The archive's independently reviewed rows are used for scoring.

**Scoring.** Count the reviewed table among the initial nominations, the
reviewed table among the tables opened, and the reviewed row as the first
choice. Identify the first search stage that missed for each case. Report the
five opened #77 issuers and eight opened #85 issuers individually and report
the synthetic controls alongside them. Keep the raw requests and replies
and check that they replay with sockets blocked.

**Decision.** Use the misses to identify where verification has a valid row
to work from and where search still needs investigation. These opened
filings support an exploratory transfer check.

## Results

The two runs used identical initial table-batch requests. Each run built
its later requests from its own nominations. Both retained traces replayed
byte for byte with sockets blocked.

| Run | Opened cohort | Reviewed table nominated | Reviewed table opened | Reviewed row nominated | Reviewed row first |
| --- | --- | ---: | ---: | ---: | ---: |
| Q4_K_M | #77 | 4/5 | 4/5 | 4/5 | 2/5 |
| Q4_K_M | #85 | 8/8 | 8/8 | 7/8 | 7/8 |
| **Q4_K_M** | **Total** | **12/13** | **12/13** | **11/13** | **9/13** |
| Q8_0 | #77 | 3/5 | 3/5 | 3/5 | 2/5 |
| Q8_0 | #85 | 8/8 | 8/8 | 7/8 | 6/8 |
| **Q8_0** | **Total** | **11/13** | **11/13** | **10/13** | **8/13** |

| Issuer | Reviewed row | Q4_K_M first choice | Q8_0 first choice |
| --- | --- | --- | --- |
| Abercrombie & Fitch | T88R3 | T88R3 | T88R3 |
| Urban Outfitters | T23R4 | T23R4 | T52R3 (table missed) |
| Pfizer | T115R8 | T288R5 (reviewed row nominated) | T288R5 (reviewed row nominated) |
| Intuit | T143R9 | T295R15 (table missed) | T88R5 (table missed) |
| Yum | T48R11 | T21R7 (reviewed row nominated) | T48R11 |
| Lockheed Martin | T28R7 | T28R7 | T14R7 (reviewed row nominated) |
| CSX | T22R4 | T22R4 | T22R4 |
| Republic Services | T37R4 | T37R4 | T37R4 |
| Church & Dwight | T21R4 | T21R4 | T21R4 |
| Hilton | T28R12 | T28R12 | T28R12 |
| Autodesk | T33R10 | T33R10 | T33R10 |
| Campbell's | T27R4 | T27R4 | T27R4 |
| General Dynamics | T37R7 | T37R5 (reviewed row omitted) | T37R5 (reviewed row omitted) |

At least one quantization chose the reviewed row first for 10 of 13
filings. Both omitted Intuit's primary table, preferred another table at
the final choice for Pfizer, and chose the Products component over General
Dynamics' unlabeled revenue total. Both passed the two synthetic search
controls, withholding a nomination on the absent case and finding the
reviewed total row on the distractor.

The historical #95 cell checker matched seven requested observations in
each run. On Lockheed Martin, it recovered the reviewed row from the Q8_0
alternates. On Abercrombie & Fitch, it withheld evidence after both runs
found the reviewed row. These search results describe previously opened
filings outside the earlier question-driven search trials.
[Cases](unfamiliar-filing-search/cases.json) ·
[Q4_K_M trace](unfamiliar-filing-search/q4-k-m.json.gz) ·
[Q8_0 trace](unfamiliar-filing-search/q8-0.json.gz)

## Run and replay

Run from the repository root with the locked Python environment and the
cached Qwen3 4B weights and Vulkan runtime. The runner verifies the cached
files against the recorded hashes. The two runs share a local server port
and execute in sequence.

```powershell
$out = Join-Path build ('unfamiliar-filing-search-' + [guid]::NewGuid())
$script = 'artifacts/phase06/question_driven_search.py'
$retained = 'artifacts/phase06/unfamiliar-filing-search'
$cases = Join-Path $retained 'cases.json'
foreach ($arm in @('q4-k-m', 'q8-0')) {
    .venv/Scripts/python.exe $script $arm (Join-Path $out $arm) --cases $cases --expanded-inventory
    if ($LASTEXITCODE -ne 0) { throw "$arm live run failed" }
}
```

Replay uses the retained replies, verifies the regenerated requests, and
blocks socket operations.

```powershell
$out = Join-Path build ('unfamiliar-filing-search-replay-' + [guid]::NewGuid())
$script = 'artifacts/phase06/question_driven_search.py'
$retained = 'artifacts/phase06/unfamiliar-filing-search'
$cases = Join-Path $retained 'cases.json'
foreach ($arm in @('q4-k-m', 'q8-0')) {
    $trace = Join-Path $retained "$arm.json.gz"
    .venv/Scripts/python.exe $script $arm (Join-Path $out $arm) --cases $cases --expanded-inventory --replay $trace
    if ($LASTEXITCODE -ne 0) { throw "$arm offline replay failed" }
    if ((Get-FileHash "$out/$arm/run.json.gz").Hash -ne (Get-FileHash $trace).Hash) {
        throw "$arm replay differs from the retained trace"
    }
}
```
