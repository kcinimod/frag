# Paired whole-filing measurement

The whole-filing scan did not meet the #107 criteria for an integration proposal. It added no exact mappings or fully cited answers and lost Lam Research's three exact annual mappings and grounded FY2022 absence. The measured run covered all 12 filings and 40 questions. Both arms and the scorer reproduced all 25 canonical files byte for byte with sockets blocked. [Replay receipt](measurement/replay-receipt.json)

| Check | Question-driven search | Whole-filing scan |
| --- | ---: | ---: |
| Reviewed rows nominated | 40 of 40 | 26 of 40 |
| Exact annual mappings | 24 of 36 | 21 of 36 |
| Required disclosure group-years discovered | 27 of 132 | 12 of 132 |
| Required disclosure group-years supported by the frozen span check | 20 of 132 | 9 of 132 |
| Verified facts | 0 | 0 |
| Fully cited numeric answers | 0 | 0 |
| Grounded absences | 1 of 4 | 0 of 4 |
| Incorrect or unsupported numeric answers | 0 | 0 |

All 726 planned scan chunks completed, covering 26,429 primary entries with zero failures or skips. The reviewed Lam Research row `T28R4` was in the scan's completed input. The model nominated neighboring row `T28R3`, and the original-evidence verifier found no acceptable nominated row. The same nomination failure affected all four Lam Research questions because they shared one scan. Dollar Tree, Chipotle and Five Below also lost the reviewed row at nomination. Case records include the evidence gap, original coordinates, model decisions and reopened citation excerpts. [Lam Research scan](measurement/scan/0000707549-25-000075.json.gz) · [Paired case scores](measurement/score.json.gz)

The canonical disclosure score checks original spans and their headings. A topic-scoped review identified three baseline Lam Research hedge group-years credited through another applicability topic. Requiring a same-topic verdict gives baseline support for 17 group-years and scan support for nine. This changes neither arm's answer count nor the integration decision. The frozen score and its replay retain the original 20 and nine totals.

| Cost across 40 questions | Question-driven search | Whole-filing scan |
| --- | ---: | ---: |
| Model requests | 280 | 726 |
| Prompt tokens | 380,373 | 1,385,789 |
| Completion tokens | 1,912 | 39,115 |
| Filing wall time, excluding server startup | 182.8 s | 968.4 s |
| Wall time per question across the cohort | 4.57 s | 24.21 s |

The scan took 5.30 times the baseline wall time after sharing one scan per filing across its questions. The wall times come from one local run. Test validation overlapped part of the capture. Startup took 5.94 seconds for the baseline and 5.50 seconds for the scan. The local service incurred zero API fees. Electricity and hardware costs were unmeasured. The cost record retains exact per-filing and question allocations, including request and token counts and raw request timings. [Costs](measurement/costs.json.gz)

## Experiment brief

Issue #110 carries out the approved experiment in [#107](https://github.com/kcinimod/frag/issues/107). Does whole-filing discovery improve exact annual revenue mappings or fully cited answers over the current question-driven search, and what does the broader coverage cost?

The baseline uses the expanded question-driven table and row search from #104 with the verifier that includes #106. The candidate uses the #111 `original-spans-v3` whole-filing discovery policy. Both receive the same #109 runner archive, Qwen3-4B-Instruct-2507 weights, llama.cpp runtime, deterministic decoding, standalone lookup rules and original-evidence verifier. The arms share the independent scorer.

The baseline uses the annual consolidated revenue row question, expanded table previews, a 7,800-byte batch limit and 80 output tokens per request. It repeats discovery for every question. The candidate scans each filing once with 7,000 UTF-8 bytes of primary and carried text per chunk and 320 output tokens per request. Both request temperature zero and seed zero, run a single local server slot with an 8,192-token context, and make one attempt per request with a 90-second timeout. A failed request stops the baseline question or marks the candidate chunk failed. The candidate accounts for oversized entries as skipped. The exact prompt templates, grammars, discovery rules and verifier are pinned by Git and the freeze. No cohort-specific prompts or subsequent tuning are permitted.

The scorer checks the selected row, physical value cell, raw and normalized amounts, fiscal year and annual interval, currency, scale, and consolidated scope. It checks required disclosure group-years by matching reviewed original spans to discovered passages, supported applicability decisions, and reopened citations. It also checks verified facts, complete answers, grounded absences and incorrect or unsupported numeric outputs. Every miss carries a stage and the underlying case diagnostics. Per-question scan costs allocate the one filing scan equally across its three or four questions. Startup and request timings are kept outside canonical outputs. The local runtime has no per-token service charge, so the cost comparison uses wall time and tokens.

An integration proposal can proceed only after byte-identical offline replay and if the scan improves exact mappings or fully cited answers, preserves every baseline exact mapping, supported answer and grounded absence, emits zero incorrect or unsupported numeric answers, and completes all planned primary coverage. Disclosure discovery gains are reported separately. The historical #104 measurement remains in its original location.

## Run and replay on Windows

From the repository root, use Python 3.12.14 in the locked environment and the [local #109 custody archives](../whole-filing-cohort/README.md). Preflight checks the committed code and archive seals, reruns the disjointness audit, and confirms the pinned local model before a live run. The runner processes get the runner archive only. An independent process reads the scorer archive.

```powershell
$runner = 'artifacts/phase06/whole_filing_measurement.py'
$custody = 'artifacts/phase06/whole-filing-cohort/custody/sealed'
$freeze = '40c3136ab69a209294b3d73de8dbb600bffdf9ad'
$live = Join-Path build ('whole-filing-live-' + [guid]::NewGuid())
.venv/Scripts/python.exe $runner $custody $live --freeze-revision $freeze
if ($LASTEXITCODE -ne 0) { throw 'Paired live measurement failed' }
```

To replay the published records, use the original archives and the retained model requests and replies. The replay workers block Python socket operations, rebuild the 24 arm ledgers and the score, and check every canonical file against the retained bytes. Replay requires neither model weights nor a running local model.

```powershell
$runner = 'artifacts/phase06/whole_filing_measurement.py'
$custody = 'artifacts/phase06/whole-filing-cohort/custody/sealed'
$freeze = '40c3136ab69a209294b3d73de8dbb600bffdf9ad'
$retained = 'artifacts/phase06/whole-filing-measurement/measurement'
$out = Join-Path build ('whole-filing-replay-' + [guid]::NewGuid())
.venv/Scripts/python.exe $runner $custody $out --freeze-revision $freeze --replay $retained
if ($LASTEXITCODE -ne 0) { throw 'Paired offline replay failed' }
```
