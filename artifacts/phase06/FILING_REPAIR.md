# Local filing repair pilot

Issue #70 runs the standalone extractor on a preserved domestic Form 10-K.
When extraction stops on an eligible layout, the CLI gives a local model
the first stop, any diagnostics, and excerpts of candidate statements.
The model returns original cell IDs. The retry checks each proposed value
against its displayed date column and resolves the fiscal labels, currency,
and scale from the filing. The original verifier checks the observations and
disclosures.

The pilot covers a shared annual label above full-date columns. The stored
facts and ordinary extraction remain available through the source store. The
repair result lives in the run record.

| Filing | Standalone first stop | Exact mappings | Verified facts | Local model call | Generation |
| --- | --- | ---: | ---: | ---: | ---: |
| TJX | `verification_gap` | 3/3 (FY2023–2025) | 0/3 | 14.98 s | 7.25 s |
| Ross Stores | `verification_gap` | 3/3 (FY2022–2024) | 0/3 | 12.89 s | 7.19 s |

The initial pilot at `9a21d3f` stopped at statement recognition for TJX and
at fiscal period mapping for Ross Stores. With the #67 extraction rules,
the baseline already maps the three annual observations for each issuer and
stops at verification without a diagnostic message. The fresh local retries
also reach `verification_gap` and report the evidence gaps below.

The local model call includes digest checks, server startup, and generation.
The independent score checks physical value cells, fiscal years, reporting
start and end dates, raw and normalized amounts, currency, scale, and scope
against the #66 review. The TJX retry reports a supplied company conflict and
open inline XBRL concept, fiscal calendar, and applicable-notes checks. The
Ross Stores retry reports open statement issuer, fiscal calendar, and
applicable-notes checks. The conflicting value control returns
`invalid_locator` and zero observations. Microsoft retains verified FY2022
and FY2023 observations from ordinary extraction and skips inference.
[Independent score and remaining stops](filing-repair/score.json)

## Windows PowerShell

Run these commands from the repository root after the README dependency
setup. The prepare command preserves the two #66 originals and the Microsoft
control in the named store, checking their hashes.

~~~powershell
$store = 'build/filing-repair-store'
$pilot = 'artifacts/phase06/filing_repair_pilot.py'
$ids = .venv/Scripts/python.exe $pilot $store | ConvertFrom-Json
~~~

To reproduce the live measurement, use the cached
`Qwen3-4B-Instruct-2507-Q4_K_M.gguf` in `.frag-model/challengers` and llama.cpp
`b6500-a7a98e0f` in `build/llama-b6500-vulkan`. The CLI checks the weights,
runtime executable, and Vulkan DLL hashes. The measured GPU was the NVIDIA
GeForce RTX 5060 Laptop GPU (`Vulkan1`). Each live command starts its own
loopback server. The JSON records include its settings and timings.

~~~powershell
$out = Join-Path 'build' ('filing-repair-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $out | Out-Null
foreach ($label in 'tjx','ross','microsoft') {
    .venv/Scripts/frag.exe repair-filing $ids.$label --store $store --record "$out/$label.json"
    if ($LASTEXITCODE -ne 0) { throw "Filing repair failed for $label" }
}
.venv/Scripts/python.exe $pilot $store --make-conflict $out
~~~

Replay one saved run with `replay-filing-repair`. The scoring command replays
all four saved runs with Python socket operations blocked and compares the
complete deterministic output, including every original locator. It reads
the #66 review only during scoring and needs only the local Python environment
and repository artifacts.

~~~powershell
$records = 'artifacts/phase06/filing-repair'
.venv/Scripts/frag.exe replay-filing-repair "$records/tjx.json" --store $store
.venv/Scripts/python.exe $pilot $store --score $records
~~~
