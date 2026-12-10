# Combined annual revenue follow-up (#161)

The [comparison brief](BRIEF.md) defines the candidate, the retained #152
baseline, and the evidence gates. Live inference requires agreement on the
brief. The user approved the brief before the candidate capture began.

## PowerShell capture and replay

Use the locked dependencies with Python 3.12.14 and zlib 1.3.2. Run from
the repository root. In a dedicated worktree under `build`, the commands
use the main checkout's locked Python, model, and runtime files.

```powershell
$runtimeRoot = if (Test-Path 'build/llama-b6500-vulkan/llama-server.exe') { '.' } else { '../..' }
$python = Join-Path $runtimeRoot '.venv/Scripts/python.exe'
$env:PYTHONPATH = 'src;artifacts/phase06'
$live = Join-Path build ('issue161-live-' + [guid]::NewGuid())
& $python scripts/compare_post_134_revenue_evidence.py $live --post-152-followup --runtime-root $runtimeRoot
if ($LASTEXITCODE -ne 0) { throw 'Issue #161 annual revenue capture failed.' }
```

The live run writes `candidate/`, `score.json.gz`, and `comparison.json`
under `$live`. The candidate directory preserves startup, all candidate
records and timings, and the server log. Replay uses those files and the
same custody and retained #152 baseline from the checkout.

```powershell
$replay = Join-Path build ('issue161-replay-' + [guid]::NewGuid())
& $python scripts/compare_post_134_revenue_evidence.py $replay --post-152-followup --replay $live
if ($LASTEXITCODE -ne 0) { throw 'Issue #161 annual revenue replay failed.' }
```

Replay compares the 40 candidate records, frozen score, and comparison
byte for byte with sockets blocked. The comparison includes the 27 starting
gaps and the decision for each evidence gate.

## Verified preparation

The historical #152 CLI replay reproduced all 40 historical records, its
frozen score, and its comparison byte for byte with sockets blocked.

```powershell
$historical = Join-Path build ('issue161-test-152-' + [guid]::NewGuid())
$historicalReplay = Join-Path build ('issue161-test-152-replay-' + [guid]::NewGuid())
Expand-Archive -LiteralPath artifacts/phase06/annual-lookup-evaluation/remaining-evidence/captures.zip -DestinationPath $historical
& $python scripts/compare_post_134_revenue_evidence.py $historicalReplay --remaining-evidence --replay $historical
if ($LASTEXITCODE -ne 0) { throw 'Historical #152 replay failed.' }
```

An offline report control supplied the retained #152 cases to both arms.
It returned 40 cases and 27 dispositions, preserved the frozen per-case
evidence, and failed the required gain gate. A second report control
substituted the independently verified #157 Wingstop FY2022 case in the
candidate arm. The frozen score retained every baseline claim, and the
comparison reopened the five focused original locators and passed the gain
gate. These controls verify the report using [#152 cases](../remaining-evidence/)
and a [focused case](../wingstop-combined-reconciliation/). Candidate
outcomes and costs await the live run.
