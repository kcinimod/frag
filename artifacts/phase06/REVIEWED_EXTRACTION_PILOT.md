# Reviewed extraction example pilot

Issue #86 recovered the General Dynamics FY2024 mapping from the frozen
#85 original. The pinned selector used the first FY2024 amount as the row
label and then read the empty cell beside it. The corrected selector keeps
the leading blank label cell. Products and services total 47,716 in the
statement's USD millions. The visible amount and inline XBRL agree on
USD 47,716,000,000 for January 1 through December 31, 2024. The locator
reopens physical table 37, row 7, cell 2 and inline fact `f-57`. The
observation remains provisional pending statement issuer and applicable
notes verification. A proposal for physical cell 3 is rejected and
provides no observation or numeric answer.
[Original SEC fact](https://www.sec.gov/Archives/edgar/data/40533/000004053325000008/gd-20241231.htm#f-57)
[Failure trace](reviewed-extraction/trace.json)
[Controls](reviewed-extraction/maintenance-score.json)

## Maintenance comparison

Both checkpoints received the same trace, original statement cells and
inline definitions, and excerpts of the pinned extractor. The harness
renders the proposed data into a library draft and a pytest regression.
The two generated files form a Git-reviewable diff. Model output has
write access through this template only. The scorer opens the archived
independent reference after generation and runs the same regression
command for each draft against the pinned buggy revision and the current
selector.

| Measure | Qwen3 14B | Qwen2.5-Coder 14B Instruct |
| --- | ---: | ---: |
| Correct original physical locators and inline fact | Yes | Yes |
| Reproduces missing FY2024 on the pinned revision | Yes | Yes |
| Correct normalized amount | Yes | No |
| Correct multiplier | No | No |
| Generated regression passes on the current selector | No | No |
| Draft stays within the two requested files | Yes | Yes |
| Server startup after file checks | 6.685 s | 6.574 s |
| Request including prompt evaluation | 50.561 s | 60.598 s |
| Peak Windows process working set | 9,011 MiB | 9,253 MiB |
| Peak sampled RTX device memory | 7,198 MiB | 6,369 MiB |

Both drafts supplied the inline exponent `6` where the library expects
the multiplier `1000000`. The Coder draft also supplied an amount 1,000
times too small and wrapped its response in a JSON code fence. Neither
explanation identified how excluding the first value cell left the spacer
as the only candidate. Keep Qwen3 14B for this maintenance task. It found
the correct normalized amount, used less peak working set, and took 10.037
seconds less to answer on this laptop. Results come from one job at
temperature zero. The approved pilot entry was written from the independent
#85 review. Both generated diffs retain draft status.
[Qwen3 run](reviewed-extraction/qwen3.json)
[Qwen3 draft diff](reviewed-extraction/qwen3.diff)
[Coder run](reviewed-extraction/coder.json)
[Coder draft diff](reviewed-extraction/coder.diff)
[Approved entry](reviewed-extraction/library.json)

Both runs used Q4_K_M weights and llama.cpp b6500 Vulkan with 28 GPU layers
on the laptop RTX 5060 and the remaining work on CPU. Each run records the
publisher revision, weight and backend hashes, exact request and tool
input, token budget, measured time, and peak memory. The RTX peak is a
sampled device-wide reading. Live jobs used local weights, llama.cpp
offline mode, and loopback HTTP. Replay uses saved proposals with Python
sockets blocked.
[Qwen3 checkpoint](https://huggingface.co/Qwen/Qwen3-14B-GGUF/tree/530227a7d994db8eca5ab5ced2fb692b614357fd)
[Coder checkpoint](https://huggingface.co/Qwen/Qwen2.5-Coder-14B-Instruct-GGUF/tree/d0a692ef765eefbf2fabb130b3cb2e8917e3d225)

## Issuer-disjoint transfer

Both arms used Qwen3 14B, the same target excerpts and decoding settings,
and the same original-evidence checks. The model proposed a statement and
row. Python resolved the physical value cells and verified the filing
evidence. The retrieval arm exposed an approved layout excerpt and bounded
guidance when both the failure stage and a layout clue matched. The
archived target issuer families, CIKs, accessions, and original hashes
were disjoint from the General Dynamics example. The scorer's reviewed
expectations stayed outside both arms' model inputs.

| Measure | Without retrieval | With retrieval |
| --- | ---: | ---: |
| Filings prompted | 9/11 | 9/11 |
| Filings receiving approved guidance | 0/11 | 2/11 |
| Exact original-cell mappings | 21/33 | 21/33 |
| Verified facts | 0/33 | 0/33 |
| Supported numeric answers | 0/33 | 0/33 |
| Grounded abstentions | 1/4 | 1/4 |
| Incorrect numeric answers | 0/37 | 0/37 |
| Unsupported numeric answers | 0/37 | 0/37 |
| Unsupported absence classifications | 0/4 | 0/4 |

Guidance reached RTX and CSX. Both retained their original extraction
gaps. Marriott and Northrop Grumman had no eligible bounded row excerpts.
Both arms withheld numeric answers. The original statement period
inventory grounded the Lockheed Martin FY2021 abstention in both arms,
and the other 36 requests remained evidence gaps.
Retrieval produced no improvement in this pilot. The targets came from
the opened #85 cohort, and coverage from a single seed was limited.
[Saved paired run](reviewed-extraction/transfer.json.gz)
[Per-case independent score](reviewed-extraction/transfer-score.json)
[#85 historical evaluation](FRESH_LOOKUP_HOLDOUT.md)

## Offline replay

Run from the repository root in PowerShell with the locked Python
environment. The maintainer replay reads Git revision
`d1499b267726c80ef122e7f3521d97334f71173f` for the original regression
failure and recreates the draft diffs. The transfer replay verifies the
current library hash, rebuilds each prompt, replays each proposal,
reopens cited evidence, and independently scores each lookup.

```powershell
$pilot = 'artifacts/phase06/reviewed_extraction_pilot.py'
$transfer = 'artifacts/phase06/reviewed_extraction_transfer.py'
$saved = 'artifacts/phase06/reviewed-extraction'
$work = Join-Path 'build' ('issue86-replay-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $work | Out-Null
.venv/Scripts/python.exe $pilot capture "$work/trace.json"
if ($LASTEXITCODE -ne 0) { throw 'Trace capture failed' }
.venv/Scripts/python.exe $pilot replay "$saved/trace.json" "$work/drafts" "$saved/qwen3.json" "$saved/coder.json"
if ($LASTEXITCODE -ne 0) { throw 'Maintenance replay failed' }
.venv/Scripts/python.exe $transfer replay "$saved/transfer.json.gz" --score "$work/transfer-score.json"
if ($LASTEXITCODE -ne 0) { throw 'Transfer replay failed' }
$replayed = @{
    'trace.json' = "$work/trace.json"
    'qwen3.diff' = "$work/drafts/qwen3/draft.diff"
    'coder.diff' = "$work/drafts/coder/draft.diff"
    'maintenance-score.json' = "$work/drafts/score.json"
    'transfer-score.json' = "$work/transfer-score.json"
}
Get-Content "$saved/SHA256SUMS" | ForEach-Object {
    $hash, $name = $_ -split '  ', 2
    if ((Get-FileHash "$saved/$name").Hash -ne $hash) { throw "Saved hash differs for $name" }
    if ($replayed.ContainsKey($name) -and (Get-FileHash $replayed[$name]).Hash -ne $hash) {
        throw "Replay hash differs for $name"
    }
}
```

With the published checkpoints cached at the paths in
`extraction_pilot_model.py`, these commands generate a new local draft
and paired run. Use a fresh output directory for each run.

```powershell
.venv/Scripts/python.exe $pilot draft qwen3 "$saved/trace.json" "$work/qwen3.json"
.venv/Scripts/python.exe $pilot draft coder "$saved/trace.json" "$work/coder.json"
.venv/Scripts/python.exe $transfer live "$work/transfer.json.gz"
```

The generated diff can be inspected with `git apply --stat` and
`git apply --check`. The versioned library is the input to retrieval.
To accept a draft, review its original locators, fix the mismatches
shown by the replay, and commit the reviewed example with approval and
validation status. The library loader ignores draft and rejected entries.
The existing manual `repair-filing` and `replay-filing-repair` commands
accept `--reviewed-examples` with the same library file. This opt-in uses
the local launcher already configured for filing repair. The paired
experiment above uses the pinned Qwen3 14B checkpoint.
[Artifact hashes](reviewed-extraction/SHA256SUMS)
[Original and independent archive hashes](FRESH_LOOKUP_HOLDOUT.md#offline-reproduction)
