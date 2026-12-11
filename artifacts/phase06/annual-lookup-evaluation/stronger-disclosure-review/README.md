# Stronger local disclosure review (#169)

The fixed-context comparison **missed the gate**. Qwen3-8B Q4_K_M earned
full credit on one of five cases. Qwen3-4B-Instruct-2507 Q4_K_M earned full
credit on zero. The improvement was the Align Technology policy control.
The challenger missed both target cases and both ambiguity controls. The
40-question graph stage was gated out. These results do not warrant a
same-model search and disclosure review run.

A follow-up instruction refinement passed all five opened cases using
the same challenger. See the [development result and replay](prompt-refinement/README.md).

The [40-question follow-up](graph-transfer/README.md) cleared three
original blockers in the scorer. Independent review found a revenue-basis
disclosure missing from all three Avnet answers.

## Fixed-context results

| Filing observation | Reviewed decision | Baseline decision | Challenger decision |
| --- | --- | --- | --- |
| Avnet FY2025 | Inapplicable | Supported, fail | Supported, fail |
| CDW FY2024 | Inapplicable | Supported, fail | Supported, fail |
| Align Technology FY2024 | Supported | Inapplicable, fail | Supported, pass |
| Xylem FY2023 | Unresolved | Supported, fail | Supported, fail |
| Xylem FY2024 | Unresolved | Supported, fail | Supported, fail |

Both arms treated Avnet's internal segment monitoring as a condition of
consolidated revenue. At CDW both applied the remaining-performance-obligation
disclosure to FY2024 revenue despite the lead-in placing recognition in future
periods. The challenger cited Align Technology's ASC 606 lead-in and the
contract paragraphs that describe when revenue is recognized. At Xylem
neither arm withheld a decision when the excerpts left the change's
comparative applicability or the specific estimate's effect unstated.
The retained judgments explain each decision and citation check.
[Approved brief](BRIEF.md) · [Evidence judgments by blinded reply ID](BLIND_JUDGMENTS.json)

Both arms used the same 26 checked original excerpts, five prompts, reply
contract, 8,192-token context, and llama.cpp b6500 runtime. Preflight
counted 460 to 1,098 rendered prompt tokens for the baseline and 464 to
1,102 for the challenger. The challenger's native Jinja template used
`enable_thinking=false`, which adds an empty thinking block to the rendered
prefix. Both models offloaded 37 of 37 layers to Vulkan1 on the same RTX
5060 Laptop GPU. There were five live review calls and zero reused replies
per model.

| Model | Median review request | Inclusive p95 | Server startup |
| --- | ---: | ---: | ---: |
| Qwen3-4B-Instruct-2507 Q4_K_M | 1.47 s | 2.93 s | 4.45 s |
| Qwen3-8B Q4_K_M | 2.36 s | 3.29 s | 5.76 s |

These timings cover five review requests per arm. The focused regression
suite overlapped the capture, so timings describe the observed session.
Several reply explanations ended at or near the inherited 240-character
reason limit. The Align Technology explanation earned credit because its
cited text supported the stated policy and decision despite the clipped
ending. See the retained reason, judgment, and score for each reply.

The evidence judgments were recorded from the review packet before the
scorer displayed per-arm decisions. The packet omits model names and
server metadata. Its review IDs are deterministic, and reply formatting
can also reveal an arm to a reviewer who has access to the code or ledger.
The archive has no independent timestamp for locking the judgments.

## Capture and replay

The [fixed-context capture](fixed-context-capture.zip) contains the exact
requests, raw replies, source locators and hashes, model settings,
template preflight, request and startup timings, server logs, blinded
review input, and scored records. Its SHA-256 is
`5207d99e34a2e35e9aa8dee9257b12403654877d71f5ddb4564d2f475d372b49`.

Run these verified commands from the repository root in Windows PowerShell.
The replay reopens the original filing excerpts,
checks all ten saved requests and replies against the fixed inputs, and
reproduces the scored case records and gate decision byte for byte with
sockets blocked.

```powershell
uv sync --locked --extra disclosure-review
if ($LASTEXITCODE -ne 0) { throw 'Locked dependency setup failed.' }
$python = (Resolve-Path '.venv/Scripts/python.exe').Path
$env:PYTHONPATH = 'src'
$record = 'artifacts/phase06/annual-lookup-evaluation/stronger-disclosure-review'
New-Item -ItemType Directory -Path build -Force | Out-Null
$retained = Join-Path build ('issue169-retained-' + [guid]::NewGuid())
$replay = Join-Path build ('issue169-score-replay-' + [guid]::NewGuid() + '.json')
Expand-Archive -LiteralPath "$record/fixed-context-capture.zip" -DestinationPath $retained
& $python -B scripts/compare_disclosure_challenger.py score $retained "$record/BLIND_JUDGMENTS.json" $replay
if ($LASTEXITCODE -ne 0) { throw 'Fixed-context replay failed.' }
if ((Get-FileHash -LiteralPath $replay).Hash -ne (Get-FileHash -LiteralPath "$retained/score.json").Hash) {
    throw 'The fixed-context replay differs.'
}
```

To repeat inference, prepare frozen requests and supply the checkout that
contains the two pinned GGUF files under `.frag-model/challengers` and
llama.cpp b6500 under `build/llama-b6500-vulkan`. In the dedicated worktree
layout used for this run, that checkout is two levels up. Each preflight
server exits before the next server starts. The capture runner writes an
unscored blind review file for the fresh replies.

The baseline command used the retained b6500 binary and baseline weight
path with `--offline --host 127.0.0.1 --port 18210 --alias frag-layout-guidance`,
`--ctx-size 8192 --threads 4 --threads-batch 4 --parallel 1 --n-gpu-layers 99
--device Vulkan1`. Fresh captures record both command lines.

```powershell
$runtimeRoot = if (Test-Path 'build/llama-b6500-vulkan/llama-server.exe') {
    (Resolve-Path '.').Path
} else {
    (Resolve-Path '../..').Path
}
$frozen = Join-Path build ('issue169-requests-' + [guid]::NewGuid() + '.json')
$fresh = Join-Path build ('issue169-fixed-live-' + [guid]::NewGuid())
& $python -B scripts/compare_disclosure_challenger.py prepare $frozen
if ($LASTEXITCODE -ne 0) { throw 'Fixed-context preparation failed.' }
& $python -B scripts/compare_disclosure_challenger.py capture $fresh $frozen $runtimeRoot
if ($LASTEXITCODE -ne 0) { throw 'Fixed-context capture failed.' }
```
