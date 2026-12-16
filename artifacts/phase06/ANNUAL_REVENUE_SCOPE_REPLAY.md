# Jacobs annual revenue scope replay

The annual Ask verifier accepted nine scope decisions across the three years.
Each decision cites the selected revenue cell, its reporting period, a Note 14
passage, and Note 1's explanation that the spun-off business was presented as
discontinued operations for all periods. The controlled baseline classified
the same nine passages as conflicts. [Preserved FY2025 10-K](https://www.sec.gov/Archives/edgar/data/52988/000162828025053316/jec-20250926.htm)

| Fiscal year | Reporting interval | Continuing-operations revenue (USD) | Statement cell | Ask outcome |
| --- | --- | ---: | --- | --- |
| 2023 | 2022-10-01 to 2023-09-29 | 10,851,420,000 | `8:1435493` | Evidence unavailable |
| 2024 | 2023-09-30 to 2024-09-27 | 11,500,941,000 | `8:1434588` | Evidence unavailable |
| 2025 | 2024-09-28 to 2025-09-26 | 12,029,783,000 | `8:1433683` | Evidence unavailable |

For each year the harness checks the printed value, thousand-dollar scale,
USD, and original Table 40 coordinates. Ask reopened 115 original citation
URLs, including a set of four scope passages for each year. Note 14's heading,
table and footnote are at `8:3081765`, `8:3086815`, and `8:3117069`. The
table prints discontinued revenue of negative $3.200 million for FY2025,
$5,472.979 million for FY2024, and $5,500.994 million for FY2023. The explanation
in Note 1 is at `8:1824186`.

The answers mention the preserved fiscal-year naming review failure and the
remaining disclosure applicability gap. The unchanged first pass left the
remaining performance obligation passage at `8:1937963` without a decision in
all three cases, and the operating segments passage at `8:3251438` without a
decision in FY2023 and FY2024. The existing recognition coverage verdict and
evidence were reproduced. The amounts in the table are provisional observations.

## Reproduction

The harness exercises `POST /api/collection/lookup` with a local filing from
custody and a fixed intent reply. It uses the archived statement-review
protocol and the historical 200-token naming output allowance to isolate
scope adjudication. It checks each unchanged model request against the
archive, apart from the transport model alias. For each year it compares
the 21 #207 first-pass calls and two #208 recognition calls to their original
receipts. The scoped reviewer alone used live inference in the live run.
Its nine prompts measured 1,863 to 2,074 tokens with 360 output tokens
reserved in an 8,192-token context.

The controlled run substitutes deterministic scope replies. A wrong-year
statement header, a missing scope citation, and a forced same-scope verdict
each preserved the original FY2025 conflicts. The implementation test
`test_gate_requires_matched_original_statement_and_scope_sources` also uses
a synthetic original that contradicts the selected revenue for the same
period.

The [capture archive](annual-revenue-scope-captures.zip) contains the
baseline, controlled and live receipts. Its SHA-256 is
`17e1a636cea8e7a66e74fd9f2e58ad83a317662ef9365e69aa4bd4d5d0219a5e`.
Run from the repository root with the Ask worktree at `build/unified-ask`
and an unused output directory.

```powershell
$env:PYTHONPATH = 'build/unified-ask/src'
$scopeRun = 'build/scope-210-replay'
Expand-Archive -LiteralPath artifacts/phase06/annual-revenue-scope-captures.zip -DestinationPath $scopeRun
$runner = 'artifacts/phase06/annual_revenue_scope_replay.py'
& .venv/Scripts/python.exe -B $runner "$scopeRun/replay-baseline.json" --baseline
if ($LASTEXITCODE -ne 0) { throw 'Baseline failed.' }
& .venv/Scripts/python.exe -B $runner "$scopeRun/replay-controlled.json"
if ($LASTEXITCODE -ne 0) { throw 'Controlled replay failed.' }
& .venv/Scripts/python.exe -B $runner "$scopeRun/replay-live.json" --replay-scope "$scopeRun/live-ask-final.json"
if ($LASTEXITCODE -ne 0) { throw 'Live receipt replay failed.' }
Get-FileHash "$scopeRun/live-ask-final.json", "$scopeRun/replay-live.json"
```

All three commands enforce offline execution. The last two hashes match
`f524f3c3fd7b99afa3105a9e8c9ceb758ae269304293dfb1eacd6253db84e8f5`.
