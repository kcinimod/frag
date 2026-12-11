# Bounded disclosure review for annual revenue (#168)

The [approved brief](BRIEF.md) fixes the 40 opened questions, 12 original
filings, model, scorer, and prior request and reply records. The pilot uses
the same filing-scoped annual lookup and allows the local model to select
additional original context for unresolved narrative nominations.

## Gate decision

The pilot **missed the evidence-gain gate**. All 19 starting gaps remain.
It preserved the 17 verified numeric answers and four grounded
abstentions, reopened all 1,675 answer citations, and returned zero
incorrect or unsupported numeric answers and zero unsupported
abstentions. All 40 cases retained their prior outcome and stopping
point. The score and comparison in the final capture report each case.

The final graph reviewed 32 nominations and opened additional evidence in
15 of the 19 gap cases. It performed 30 opens across 27 adjacent
paragraphs and three referenced tables. Python reopened all 66 original
locators returned by those actions. All 32 reviews stayed unresolved.

- In CDW FY2024, the graph opened Table 38 from the lead-in at `8:1380420`.
  The opened cells describe future performance obligations. The retained
  decisions leave the applicability gap open for FY2024 consolidated
  revenue.
- In Avnet FY2025, the live reviewer opened `71:6331`, the adjacent
  description of the Farnell operating group, and withheld a decision
  about the internal monitoring passage at `71:9306`. In the authored
  regression control, opening the original “16. Segment information”
  heading at `71:2414` helps classify that passage as internal
  performance monitoring. The normal lookup then verifies the original
  USD 22,200,754,000 statement amount. The live score excludes the
  authored reply.
- The authored controls also retain a gap when applicability is returned
  as conflicting, reject an invalid locator and an uncited conclusion,
  and stop at the two-open limit. The synthetic wide-discovery control
  retains its gap when the initial review omits a source later opened
  as context for a different nomination.

## Trial log

The baseline and all candidates use the same original filings and frozen
scorer. The 661 fixed calls in each candidate include six historical
failures. Every candidate reused those exact requests and replies by case
and stage. No additional model requests ran outside the graph. Graph calls
used diminishing context budgets for each observation. All trials used
the same brief, and none includes the issuer-specific changes in
#165 through #167.

| Trial | Cases opening context | Successful context opens | Live graph calls | Reused graph calls | Lookup median / p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| #163/#164 baseline | | | | | 0.59 s / 16.23 s |
| Free-form locator | 12 / 40 | 14 | 46 | 0 | 0.52 s / 6.28 s |
| Enumerated actions | 0 / 40 | 0 | 32 | 0 | 0.53 s / 5.85 s |
| Context-first trial | 15 / 40 | 30 | 60 | 0 | 0.51 s / 9.15 s |
| Final reviewed implementation | 15 / 40 | 30 | 60 | 0 | 0.69 s / 9.81 s |

- The [free-form locator capture](initial-capture.zip) was recorded at
  `8ad585cb8ba0829e992263469ee83f914fdb5873`. There were 31 invalid-locator
  or kind decisions and one exhausted context budget among 32 reviews.
  SHA-256 `23f3dcd9f772738532e354b84067c8fd82063af92ee5973be28feb38cc226589`.
- The [enumerated-action capture](finite-actions-capture.zip) was recorded
  at `aa10ea84b3b3fa72d5ff992ff57b075af1a63746`. The model returned
  unresolved applicability decisions without opening context.
  SHA-256 `2f160c1eda5c7df5d7bcbc4971337e7a0459d488442bb37fb7e94c198efa770b`.
- The [context-first trial capture](context-first-trial-capture.zip) was
  recorded at `4a00bacd5eee01330f3db01ad7071f6116df2539`. The graph asked
  the model to open context before reconsidering an already unresolved
  nomination. Python reopened 66 original context locators.
  SHA-256 `820b57c45ba037c4de8fed3619b5a19fb16cba62cde0e66005a7853b245f4b72`.
- The [final capture](final-capture.zip) includes the review fixes for
  disclosure coverage and physical section boundaries. Total lookup
  time was 107.53 s and startup took 4.89 s.
  SHA-256 `78eca2815f602ebe030b2bfd0f8265a111c1c0bd9ac03466266e1a91b0b65675`.

Each trial preserved the 17 verified answers and four grounded abstentions
and reopened all 1,675 answer citations. Each missed the evidence-gain
gate, leaving all 19 starting gaps. The candidate timings reflect
selective reuse and separate sessions. The earlier baseline paid for
81 live calls and reused 580 replies, so the timing differences do not
measure the effect of the graph alone.

## Reproduce the comparison

For each of the four trial archives, all 40 case records, the frozen
score, and the comparison reproduced byte for byte with sockets blocked.

Run from the repository root in Windows PowerShell. The lockfile includes
the optional LangGraph dependency.

```powershell
uv sync --locked --extra disclosure-review
$record = 'artifacts/phase06/annual-lookup-evaluation/bounded-disclosure-review'
$revision = '0624ba66f947e3074ec90114285e52167be9bb77'
$retained = Join-Path build ('issue168-retained-' + [guid]::NewGuid())
$replay = Join-Path build ('issue168-replay-' + [guid]::NewGuid())
Expand-Archive -LiteralPath "$record/final-capture.zip" -DestinationPath $retained
.venv/Scripts/python.exe -B scripts/compare_bounded_disclosure_review.py $replay --revision $revision --replay $retained
if ($LASTEXITCODE -ne 0) { throw 'Bounded disclosure review replay failed.' }
```

For a fresh local capture, set the runtime root to the checkout containing
`.frag-model/challengers` and `build/llama-b6500-vulkan`. The runner verifies
the model weights, runtime, frozen settings, and original filings.

```powershell
$runtimeRoot = if (Test-Path 'build/llama-b6500-vulkan/llama-server.exe') { '.' } else { '../..' }
$live = Join-Path build ('issue168-live-' + [guid]::NewGuid())
.venv/Scripts/python.exe -B scripts/compare_bounded_disclosure_review.py $live --revision $revision --runtime-root $runtimeRoot
if ($LASTEXITCODE -ne 0) { throw 'Bounded disclosure review capture failed.' }
```

Each archive contains all 40 candidate cases, the score and comparison,
per-case timings, startup, and the llama.cpp log. Every case includes its
request and reply ledger and graph steps. The comparison lists the prior
and candidate outcome and stopping point, opened context, and citation
counts. [baseline.zip](baseline.zip) keeps the #163/#164 case and timing
records. [The custody archive](../custody.zip) keeps the frozen originals
and independently reviewed scoring data.

To replay an earlier trial, set `$trialRevision` and `$trialArchive`
to the matching commit and archive above. Use the installed environment
from the current checkout and import the application from the detached
trial checkout.

```powershell
$python = (Resolve-Path '.venv/Scripts/python.exe').Path
$archive = (Resolve-Path "$record/$trialArchive").Path
$worktree = Join-Path build ('issue168-trial-tree-' + [guid]::NewGuid())
git worktree add --detach $worktree $trialRevision
if ($LASTEXITCODE -ne 0) { throw 'Creating the trial worktree failed.' }
Push-Location $worktree
$priorPythonPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = 'src'
    $retained = Join-Path build ('retained-' + [guid]::NewGuid())
    $replay = Join-Path build ('replay-' + [guid]::NewGuid())
    Expand-Archive -LiteralPath $archive -DestinationPath $retained
    & $python -B scripts/compare_bounded_disclosure_review.py $replay --revision $trialRevision --replay $retained
    if ($LASTEXITCODE -ne 0) { throw 'Trial replay failed.' }
} finally {
    $env:PYTHONPATH = $priorPythonPath
    Pop-Location
}
```
