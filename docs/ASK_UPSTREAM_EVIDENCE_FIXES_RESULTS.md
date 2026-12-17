# Original comparative periods and segment reconciliations in Ask

## FIGS comparative period

Ask verifies FY2023–FY2024 reported consolidated revenue growth of 1.82%
using the $545,646,000 and $555,558,000 observations from the FY2024
10-K. The dated FY2023 cell was available in the earlier run, but Ask
could not assign its fiscal-year label. The statement discovery agent
now accepts a comparative calendar-year name when the original cover
focus, tagged annual durations, aligned printed columns, and explicit
evidence agree. Conflicting names, foreign tags, non-calendar intervals,
and incomplete or misaligned period evidence still block inference.
[FIGS FY2024 10-K](https://www.sec.gov/Archives/edgar/data/1846576/000162828025008688/figs-20241231.htm)

## Camping World original disclosure

Ask verifies FY2024 consolidated revenue of $6,099,974,000 and
FY2023–FY2024 growth of −2.03% using the same FY2024 filing. Original
segment rows reconcile to the published subtotal and a separately
tagged signed intersegment elimination carries it to the original
consolidated amount. The two steps are checked independently for each
period. The recognition review still checks the transactions to which
the original policies apply. The consolidation nomination selects the
operative scope passage, and forecast-only schedules do not count as
operative recognition policies.
[Camping World FY2024 10-K](https://www.sec.gov/Archives/edgar/data/1669779/000155837025001939/cwh-20241231x10k.htm)

## Verification

The normal Ask endpoint used the local pinned Qwen3-4B-Instruct-2507
reviewer. The Stabilis original residual Other control remained
provisional, and the synthetic Forestar missing-consolidation control
remained withheld. All emitted evidence links were checked by reopening
the archived originals.

- Seven targeted Ask outcomes reproduced offline, with 269 original links
  reopened. Both growth results reached sufficient evidence through the
  normal endpoint and recovery budget. The reopened Camping World growth
  links contain both signed eliminations and both segment subtotals.
- All 64 archived requests reproduced offline, with 1,911 original
  citations reopened. The statuses, amounts, percentages, and the recorded
  disclosure controls matched the prior results.
- The final affected test run passed 196 tests, including missing and
  mismatched segment amounts, fiscal-year conflicts, and exact source links.
  Production and changed test modules passed mypy. The repository-wide
  type check still reports the same pre-existing diagnostics in four
  unchanged test files.

The [replay bundle](../artifacts/phase06/ask-upstream-evidence-257.zip)
contains the frozen input payloads, exact recorded model responses, Ask
receipts, and scores. Use the installed app environment, extract the
bundle to a new directory, and point the replay runner to the current
checkout's code and assets. This example replays both Camping World
requests through Ask with networking disabled by the harness.

```powershell
$replayRoot = Join-Path $PWD 'build/ask-upstream-evidence-replay'
Expand-Archive artifacts/phase06/ask-upstream-evidence-257.zip $replayRoot
$runnerDir = Join-Path $replayRoot 'artifacts/phase06'
New-Item -ItemType Directory -Force $runnerDir | Out-Null
Copy-Item -Recurse artifacts/phase06/ask-steps-1-4-holdout $runnerDir
$replayBuild = Join-Path $replayRoot 'build'
$env:PYTHONPATH = (Resolve-Path src).Path
& .venv/Scripts/python.exe -B "$replayBuild/ask-close-evidence-gaps-2026-12-17/run_candidate.py" `
    --inputs "$replayBuild/stream-generalization/inputs-complete/camping-world/inputs.json" `
    --output "$replayRoot/camping-world-replay" --assets web/dist `
    --replay-from "$replayBuild/stream-generalization/upstream-257/release-final/camping-world/live"
```
