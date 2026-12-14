# FRAG

Local, evidence-first SEC financial QA work in progress. The CLI and browser
workspace preserve original source bytes and expose verified and provisional consolidated
revenue for FY2022 and FY2023 from the selected Microsoft FY2023 10-K.

From the repository root in Windows PowerShell, with uv installed:

```powershell
uv sync --locked
uv run --locked --offline mypy
uv run --locked --offline pytest -q
```

Python 3.12 is selected by `.python-version`; uv can install it if needed. Setup
may require downloads. Subsequent `uv run --offline` commands use the installed
environment and lockfile. The source store uses the Python standard library,
and the browser API uses Flask.

For the browser workspace, install Node.js 24 and run these commands from the
repository root after `uv sync --locked`:

```powershell
npm.cmd --prefix web ci
npm.cmd --prefix web run build
uv run --offline frag serve --store artifacts/phase01/local-store/browser
```

Open [the local source inspector](http://127.0.0.1:5000/sources). Upload an HTML file,
choose its provenance, and preserve the source. Try `tests/fixtures/synthetic.html`
with the **Synthetic fixture** option. To inspect browser uploads through the CLI,
run `uv run --offline frag inspect --store artifacts/phase01/local-store/browser`.
Click **Refresh** to see sources ingested through the CLI while the page was open.
To get a filing from **SEC EDGAR**, enter a company ticker or SEC CIK, the
calendar year it was filed, and the form (for example, `MSFT`, `2023`, `10-K`).
Click **Find filings**, choose a result by filing date or reporting period, and
click **Download selected filing**. This opens the saved HTML source record with
its hash and SEC provenance. To enable searches and fresh downloads, put the
following line in the Git-ignored `.env` file at the repository root, using your
project name and monitored contact address:

```dotenv
SEC_USER_AGENT="Your Organization contact@your-domain.example"
```

Start the UI with the saved setting:

```powershell
uv run --locked --offline --env-file .env frag serve --store artifacts/phase01/local-store/browser
```

Use the Microsoft FY2023 10-K
shortcut or **Saved sources** to inspect a cached filing offline. Revenue
extraction supports the Microsoft FY2023 layout and the Microsoft FY2022
layout when its accession is supplied. The FY2022 filing's facts are provisional.
[SEC EDGAR submissions API](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)
Use `--port` to choose another available port. Setup may fetch dependencies.
After updating FRAG, restart `frag serve` and reload the page so the browser
and API use the same version.
Offline review of saved sources uses only localhost.

To repeat the automated browser check with an installed Google Chrome, stop
at the build step above and run:

```powershell
uv run --locked --offline --with playwright python artifacts/phase01/browser-replay.py
```

The check starts its own localhost server, uploads synthetic inputs and the
retained filing to a temporary store, and blocks page requests to other origins.
Omit `--offline` on the first run if uv needs to fetch Playwright.

Open **Ask** to see the trace diagram on the left and the conversation on the
right. Enter an issuer and fiscal year, such as `NVIDIA FY2023 revenue`. The
live trace records interpretation, filing reuse or acquisition, and evidence
checks from the same request. **Retrieve evidence** includes the scope and index
details. **View trace** recalls a prior turn in the current
tab. **Source inspector** manages and inspects saved filings. On mobile, Ask
opens to **Chat** and the **Trace** tab opens the diagram. Tap a verified answer
to open its original filing evidence.

If Ask requests an issuer, year, or operation, reply in the same composer.
For example, answer `NVIDIA` when Ask requests a company for `What was FY2023
revenue?`. Use **Ask a different question** to leave the pending request and
submit a fresh one. After the clarification is complete, the next question
requires its own issuer.

After building the browser workspace, verify desktop and mobile Ask with
Google Chrome and the controlled SEC transport:

```powershell
uv run --locked --offline --with playwright python -B scripts/replay_unified_ask.py
```

The following runnable example uses an explicitly labeled **synthetic document**:

```powershell
uv run --offline frag ingest tests/fixtures/synthetic.html --store artifacts/phase01/local-store --provenance synthetic --company "Synthetic Example" --form 10-K
uv run --offline frag inspect --store artifacts/phase01/local-store
```

To inspect just one source using the `source_id` returned by ingest:

```powershell
$source = uv run --offline frag ingest tests/fixtures/synthetic.html --store artifacts/phase01/local-store --provenance synthetic --company "Synthetic Example" --form 10-K | ConvertFrom-Json
uv run --offline frag inspect $source.source_id --store artifacts/phase01/local-store
```

For a locally supplied original HTML document, use the same ingest command with
its disk path and `--provenance local_original`. Optional metadata flags are
`--company`, `--accession`, `--form`, `--filing-date YYYY-MM-DD`, and `--source-url`.
Omitted metadata is JSON `null`. The source record retains the supplied claims
as `supplied_unverified`. The parser checks the Microsoft FY2023 10-K's inline
cover fields and matches the statement's annual headers to inline XBRL
contexts. To extract provisional facts from the Microsoft FY2022 10-K,
supply `--accession 0001564590-22-026876`. Declare synthetic inputs as `synthetic`.

## Download and inspect the Microsoft filing

Set `SEC_USER_AGENT` to your project or organization name and a monitored contact
address before a fresh download. The command requests only the Microsoft FY2023
10-K. It makes up to three attempts for transient failures and honors
`Retry-After` within a ten-second wait limit. The SEC asks scripted clients to
identify themselves, minimize requests, and stay within ten requests per second
across all machines. [SEC access guidance](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data)
[SEC user-agent guidance](https://www.sec.gov/about/webmaster-frequently-asked-questions)

```powershell
$secStore = 'artifacts/phase01/local-store/sec'
uv run --locked --offline --env-file .env frag download --store $secStore
```

Here `--offline` governs uv's dependency setup. On a cache miss, `frag download`
contacts SEC EDGAR. Once there is a cached download, the same command reuses the
saved original and checks its hash without contacting the SEC or requiring the
user agent. The download and inspect commands return the source record as JSON.
If inspection shows an unsupported document or a damaged original, use a new
store for another download and keep the previous store for review.

```powershell
$secStore = 'artifacts/phase01/local-store/sec'
$cached = uv run --locked --offline frag download --store $secStore | ConvertFrom-Json
uv run --locked --offline frag inspect $cached.source_id --store $secStore
```

For a local fallback, set `$filingPath` to the path to your original HTML. Use a
separate store so the original provenance stays intact if both inputs have
identical bytes.

```powershell
$localStore = 'artifacts/phase01/local-store/microsoft-local'
$local = uv run --locked --offline frag ingest $filingPath --store $localStore --provenance local_original | ConvertFrom-Json
uv run --locked --offline frag inspect $local.source_id --store $localStore
```

The live download succeeded with a monitored contact email in the user agent.
The response includes an extra script element and has its own source hash.
Offline inspection passed. [Acquisition run record](artifacts/phase01/SEC_ACQUISITION.md)

## Phase 6 original-cell extraction replay

Run from the repository root after `uv sync --locked`. The trace and
reviewed-row byte comparisons were verified on Windows with Python 3.12.14.
Replay needs neither model weights nor a running model server.
[Issue #95 results and retained traces](artifacts/phase06/ORIGINAL_CELL_EXTRACTION_BASELINE.md)

```powershell
$out = Join-Path build ('question-extraction-' + [guid]::NewGuid())
$script = 'artifacts/phase06/question_driven_search.py'
$traces = 'artifacts/phase06/extractor-experiments'
$cases = Join-Path $traces 'question-search-extraction-cases.json'
.venv/Scripts/python.exe $script q4-k-m (Join-Path $out 'q4') --cases $cases --expanded-inventory --replay "$traces/question-extraction-q4.json.gz"
if ($LASTEXITCODE -ne 0) { throw 'Q4_K_M replay failed' }
.venv/Scripts/python.exe $script q8-0 (Join-Path $out 'q8') --cases $cases --expanded-inventory --replay "$traces/question-extraction-q8.json.gz"
if ($LASTEXITCODE -ne 0) { throw 'Q8_0 replay failed' }
.venv/Scripts/python.exe $script q4-k-m (Join-Path $out 'reviewed-rows') --cases $cases --reference-rows
if ($LASTEXITCODE -ne 0) { throw 'Reviewed-row replay failed' }
if ((Get-FileHash "$out/reviewed-rows/reference-rows.json").Hash -ne (Get-FileHash "$traces/question-extraction-reference-rows.json").Hash) {
    throw 'Reviewed-row result differs from the retained JSON'
}
```

### Statement caption ownership replay

Replay the saved Qwen3 4B caption proposals through the Python scope
checks with sockets blocked. The output includes the caption-trial
observations, synthetic controls, #98 regressions, and reviewed-row
transfer results.
[Results and report hash checks](artifacts/phase06/ORIGINAL_CELL_CAPTION_SCOPE.md)

```powershell
$out = Join-Path build ('statement-caption-scope-' + [guid]::NewGuid())
.venv/Scripts/python.exe artifacts/phase06/statement_caption_replay.py $out
if ($LASTEXITCODE -ne 0) { throw 'Statement caption replay failed' }
```

## Offline replay and source records

Replay the retained synthetic input or Microsoft HTML with networking
actively forbidden in each ingest and inspection process.

```powershell
uv run --locked --offline python artifacts/phase01/replay.py
uv run --locked --offline python artifacts/phase01/replay.py --microsoft
```

`uv --offline` prevents uv downloads. The replay harness and regression tests
add a Python audit hook that rejects all socket operations in CLI processes.
Both replays use temporary stores and write JSON to stdout. The Microsoft replay
decompresses the preserved original, ingests it twice, checks the catalogue for
one source, and inspects the two saved facts and bytes after removing the input.
For the standalone PowerShell ingest and inspect commands using that same original,
see the [Phase 1 handoff](artifacts/phase01/HANDOFF.md#reproduce).

The store keeps unchanged bytes under `originals/<sha256>.html`, separately from
the source catalogue `sources.sqlite3`. `sha256:<hex>` identifies source bytes.
Inspection checks their hash. Identical bytes and metadata reuse the first record
and its provenance, even from another input path. Conflicting metadata or
provenance returns an error and leaves the first record intact; replay with the
same metadata. Different bytes create a different source. Copy the entire store
for offline inspection elsewhere; `original_path` resolves to the current copy.
Treat the store as trusted local state, and keep backups of original evidence.

Successful commands print JSON to stdout. Operational errors print JSON to stderr
and exit 1; invalid command syntax exits 2. `inspect` without an ID lists all
sources and their count. Each source exposes parser and evidence versions, fact
statuses, extraction diagnostics, and open verification requirements. Amounts are
decimal strings, with JSON `null` for unknown normalized amounts. The parser reads
HTML as data. The locators point to the original HTML using one-based line and
character offsets and physical table, row, and cell ordinals. Column ordinals use
the logical grid after spans are applied. Expand an observation in the browser
to see its bounded applicable notes and source coordinates. Comparison status
and scope caveats appear below the observations. Verification currently covers
the retained Microsoft filing and uses an independently inspected reference
with a recorded source hash.

## Calculate verified revenue growth

In the browser, select the preserved filing, enter the prior and current fiscal
years, and choose **Calculate revenue growth**. The result includes a trace and
links that open the original cells and disclosures as text in new tabs.

From PowerShell, after ingesting a filing as shown above:

```powershell
.venv/Scripts/frag.exe growth $local.source_id 2022 2023 --store $localStore
```

The same calculator serves both entry points. The CLI emits JSON with typed
percent, operand roles, citations, and comparison caveats. An evidence issue
returns `status: "unavailable"` with the reason and any available observations.
A verified zero baseline returns `status: "undefined_zero_baseline"` with a
labeled absolute change. [Calculator validation and replay](artifacts/phase02/GROWTH_HANDOFF.md)

## Ask the filing for annual revenue

Use the filing-scoped CLI command below to ask about a specific original.
In the browser, use **Ask** and name one issuer and fiscal year, for example
“What was Microsoft's reported consolidated revenue in FY2023?”. The answer
uses verified evidence from the source identified by the lookup.

For reported consolidated revenue growth, provide both fiscal years in
chronological order. Try “How did revenue change from FY2022 to FY2023?”,
“Revenue growth from fiscal year 2022 to fiscal year 2023”, or “What was
revenue growth between FY2022 and FY2023?”. The answer includes the
percentage, calculation steps, and evidence from the original filing.

Run the explicit setup from the repository root in Windows PowerShell. It
downloads the pinned Windows x64 CPU build and Q4_K_M weights on cache miss,
checks both SHA-256 digests, and unpacks the runtime into `.frag-model`.

```powershell
.\scripts\setup-local-model.ps1
```

Start the planner in its own PowerShell window from the repository root.
It loads the saved weights in offline mode and listens on loopback.

```powershell
.\scripts\start-local-model.ps1
```

Use the browser workspace or ask from PowerShell after ingesting the local
filing shown above. The CLI reads the question at its prompt, which keeps
the text out of shell command history. Enter `What was revenue in FY2023?`
when prompted. The application saves a run only when you pass `--record`.

```powershell
.venv/Scripts/frag.exe ask $local.source_id --store $localStore
.venv/Scripts/frag.exe ask $local.source_id --store $localStore --record .frag-model/my-lookup.json
```

The `--record` option requires a new path and saves the full validation run.
Stop the planner with Ctrl+C in its PowerShell window, then replay against
the same store.

```powershell
.venv/Scripts/frag.exe replay-lookup .frag-model/my-lookup.json --store $localStore
```

[Model and runtime pins, measurements, and retained validation runs](artifacts/phase02/LOOKUP_HANDOFF.md)

To record and replay a growth answer using the same filing store, ask while
the planner is running, then stop the planner before running replay.

```powershell
.venv/Scripts/frag.exe ask $local.source_id 'How did revenue change from FY2022 to FY2023?' --store $localStore --record .frag-model/my-growth.json
.venv/Scripts/frag.exe replay-ask .frag-model/my-growth.json --store $localStore
```

[Growth chat validation and measurements](artifacts/phase02/CHAT_GROWTH_HANDOFF.md)

Importable entry points are `frag.store.SourceStore`, `SourceMetadata`, and
`SourceError`. Use `SourceStore(Path(...)).ingest(...)` and `.inspect(...)` with
the same metadata and provenance semantics as the CLI.

See the [Phase 1 handoff](artifacts/phase01/HANDOFF.md) and
[project status](docs/PROJECT_STATUS.md) for acceptance evidence and limitations.

## Annual revenue across SEC filings

Use **Ask** on the browser home screen or `ask-collection`
in PowerShell. Start the local model as described under **Ask the filing for
annual revenue**, then name one company or ticker and one fiscal year. For
example, enter `NVIDIA FY2023 revenue`. The model interprets the question and
the lookup verifies the issuer and fiscal year against original filing evidence.
If an eligible original is already saved, the lookup reuses it without
contacting EDGAR. On a cache miss, the application uses the configured
`SEC_USER_AGENT` to acquire and preserve the matching 10-K and then checks
its revenue evidence. Use **Saved sources** to inspect the downloaded filing.
The question interpreter can use a separate local server via
`FRAG_QUESTION_MODEL_PORT` and `FRAG_QUESTION_MODEL_ALIAS`.
[Model setup and measured question coverage](artifacts/phase06/question-interpretation/README.md)

Build the reproducible collection and keep its store and validation records.

```powershell
$collectionRun = Join-Path 'build' ([guid]::NewGuid().ToString())
uv run --locked --offline python artifacts/phase03/collection-replay.py --work-dir $collectionRun
$collectionStore = Join-Path $collectionRun 'store'
$collectionRecord = Join-Path $collectionRun 'manual-lookup.json'
.venv/Scripts/frag.exe index-collection --store $collectionStore
.venv/Scripts/frag.exe ask-collection "What was Microsoft's revenue in FY2023?" --store $collectionStore --record $collectionRecord
.venv/Scripts/frag.exe replay-collection $collectionRecord --store $collectionStore
```

The same question entry point accepts reported consolidated revenue growth.

```powershell
.venv/Scripts/frag.exe ask-collection "What was Microsoft's reported consolidated revenue growth from FY2022 to FY2023?" --store $collectionStore
.venv/Scripts/python.exe artifacts/phase03/collection-replay.py --growth
```

See the [one-pass growth baseline](artifacts/phase03/GROWTH_BASELINE.md) for
the retained offline runs and context limit.

Select **Bounded recovery** in the browser or pass `--mode bounded` in
PowerShell to search the same snapshot for a fiscal year omitted from the
first pass. The CLI accepts `--max-calls` and `--max-seconds`. Use the
offline harness to save and replay the same question in both modes.

```powershell
$recoveryRun = Join-Path 'build' ([guid]::NewGuid().ToString())
.venv/Scripts/python.exe artifacts/phase03/collection-replay.py --bounded --work-dir $recoveryRun
.venv/Scripts/frag.exe replay-collection (Join-Path $recoveryRun 'recovery-recovered.json') --store (Join-Path $recoveryRun 'store')
```

[Bounded recovery cases and budget behavior](artifacts/phase03/BOUNDED_RECOVERY.md)

To reproduce the paired Phase 3 comparison on Windows, make sure
`nvidia-smi` is on PATH and run the harness with a new output directory.
It uses the preserved corpus, records both modes for each question, and
reopens the cited evidence offline.

```powershell
.venv/Scripts/python.exe artifacts/phase03/collection-replay.py --paired --work-dir .venv/phase03-paired
```

[Phase 3 handoff and measured results](artifacts/phase03/HANDOFF.md)

Omit the question argument to enter it at the prompt. The application creates
a validation record only when you pass `--record`. A recorded lookup can be
replayed with the original saved filings and the model stopped.
[Corpus, expected results, and browser smoke commands](artifacts/phase03/COLLECTION_HANDOFF.md)

## FinQA annotated-evidence diagnostic

Replay the saved dev outcomes without starting the planner or downloading
FinQA. The command prints the number of replayed questions and the internal
result summary.

```powershell
.venv/Scripts/python.exe -m frag.finqa replay artifacts/phase04/finqa-dev-run.json
```

[PowerShell commands for pinned input acquisition and a fresh dev run](artifacts/phase04/FINQA_DIAGNOSTIC.md)

Use the [offline scoring parity commands](artifacts/phase04/FINQA_DIAGNOSTIC.md#offline-scoring-parity)
to check execution and program matches against the pinned FinQA evaluator
and account for every question in the saved dev cohort.

## FinQA evidence comparison

The paired dev evaluation compares annotated excerpts with keyword retrieval
on the same questions. The [Windows run and offline replay instructions](artifacts/phase04/FINQA_COMPARISON.md)
include the measured results and the protocol frozen for public test.

## FinQA public test

Run or resume the same pinned public test cohort in both evidence modes.
Use the [pinned input and runtime setup](artifacts/phase04/FINQA_PUBLIC_TEST.md#run-resume-and-inspect-on-windows).
Run these commands from the repository root in Windows PowerShell.

```powershell
$env:TEMP = (Resolve-Path build).Path
$env:TMP = $env:TEMP
$cache = 'build/finqa'
$checkpoint = Join-Path $cache 'public-test.sqlite'
$report = 'artifacts/phase04/finqa-public-test-report.json.gz'
build/finqa-venv/Scripts/python.exe -m frag.finqa_test run $cache $checkpoint
build/finqa-venv/Scripts/python.exe -m frag.finqa_test status $cache $checkpoint
build/finqa-venv/Scripts/python.exe -m frag.finqa_test score $cache $checkpoint $report
build/finqa-venv/Scripts/python.exe -m frag.finqa_test replay $cache $report
```

Use the same checkpoint to resume. The status command can also run in a
second window during inference.

## SEC held-out acceptance

The SEC checkpoint reports accuracy, citation support, grounded abstention,
and task completion across 18 reserved cases. The checkpoint gives the
PowerShell commands to prepare the frozen snapshot and copy the runner archive
from custody. [SEC held-out acceptance checkpoint](artifacts/phase04/SEC_ACCEPTANCE.md)

After preparing that snapshot in PowerShell, verify the saved cases offline.

```powershell
.venv/Scripts/python.exe "$snapshot/artifacts/phase04/sec_holdout_runner.py" replay "$snapshot/recorded/freeze.json" --inputs "$snapshot/inputs.zip" --work "$snapshot/replay" --saved-run "$snapshot/recorded/live/report.json"
```

The command prints `{"matched": 18}`. Run the scorer commands in the custody
environment to verify the recorded metrics.

## Phase 5 SEC scorer controls

From the repository root in PowerShell, replay the 15 saved development
questions offline and audit the answers against the original filings.

```powershell
$replay = "build/issue33-positive-$([guid]::NewGuid())"
& artifacts/phase05/acceptance-replay.ps1 -Destination $replay
if ($LASTEXITCODE -ne 0) { throw 'Offline replay failed.' }
.venv/Scripts/python.exe artifacts/phase05/acceptance_score.py . "$replay/live.json" "$replay/replay/report.json" "$replay/acceptance-score.json"
if ($LASTEXITCODE -ne 1) { throw 'Expected the existing Microsoft citation failure.' }
```

Replay reports 30 matches. The scorer exits with code 1 for the known
Microsoft currency citation gap and writes the per-case findings to JSON.
The negative controls alter a saved answer and a citation to verify that
replay detects both mismatches. [Scorer and offline replay controls](artifacts/phase05/ACCEPTANCE_SCORER.md)

## Phase 6 exact acceptance replay

From the repository root in PowerShell, use the pinned Python and model
environment and the opened Phase 6 archives from custody. The continuation
freeze exports the committed revision. Supply `-Custody` to the live, replay,
and score commands if the archive directory differs from the default.

```powershell
$run = "build/phase06-exact-$([guid]::NewGuid())"
& artifacts/phase06/acceptance.ps1 -Mode Freeze -Continuation -Destination $run
& artifacts/phase06/acceptance.ps1 -Mode Live -Destination $run
& artifacts/phase06/acceptance.ps1 -Mode Replay -Destination $run
& artifacts/phase06/acceptance.ps1 -Mode Score -Destination $run
```

Replay runs with sockets blocked and writes `runner/replay/report.json`.
A mismatch fails the replay command and leaves the per-case payloads and
diagnostics in the report. Score writes `scoring/score.json` and exits with
code 2 if the acceptance gate fails. [Exact replay protocol and controls](artifacts/phase06/EXACT_REPLAY.md)

## Annual reporting interval replay (#137)

From the repository root in PowerShell, replay the six focused case records
and score with sockets blocked.

```powershell
$retained = 'artifacts/phase06/annual-lookup-evaluation/annual-interval-recovery/live'
.venv/Scripts/python.exe scripts/compare_scoped_intervals.py .venv/issue137-replay --replay $retained
.venv/Scripts/python.exe -m pytest tests/test_model_periods.py -k scoped_interval_lookup -p no:cacheprovider
```

See the measured intervals, source locators, and context budget.
[Focused comparison](artifacts/phase06/annual-lookup-evaluation/annual-interval-recovery/README.md)

## Phase 6 opened-cohort development gate

The #53 PowerShell commands reproduce the retained #44-question run with
the pinned candidate and reviewed citation ranges. They also rerun the
earlier development, collection, and browser checks.
[Opened-cohort results and reproduction commands](artifacts/phase06/CONTINUATION_GATE.md#reproduce-on-windows)

## Phase 6 SEC extraction holdout

From PowerShell at the repository root in scorer custody, verify the #59
archives and original evidence without starting a selector.

```powershell
.venv/Scripts/python.exe artifacts/phase06/revenue_selection_holdout.py '../FRAG-SEC-Holdout-59'
```

The command reports the reviewed observation and control counts. Complete
the final inventory recheck and freeze before releasing the runner archive.
[Custody and final recheck commands](artifacts/phase06/REVENUE_SELECTION_HOLDOUT.md)

## Phase 6 extraction follow-up replay

From the repository root, replay rules-only extraction on the opened #54
and #59 bundles with sockets blocked.

```powershell
New-Item -ItemType Directory -Path build -Force | Out-Null
$out = Join-Path 'build' ('extraction-followups-' + [guid]::NewGuid() + '.json')
.venv/Scripts/python.exe artifacts/phase06/revenue_extraction_followups.py ../FRAG-SEC-Holdout-54 ../FRAG-SEC-Holdout-59 $out
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Get-FileHash -LiteralPath $out
```

[Development scores and expected replay hash](artifacts/phase06/REVENUE_EXTRACTION_FOLLOWUPS.md)

## Phase 6 expanded extraction holdout replay

Run in Windows PowerShell from the repository root with the project Python
environment and the sealed #65 runner and scorer archives in custody.

```powershell
$holdout = 'artifacts/phase06/expanded_extraction_holdout.py'
$freeze = 'artifacts/phase06/expanded-extraction/holdout-freeze.json'
$published = 'artifacts/phase06/expanded-extraction/holdout'
New-Item -ItemType Directory -Force build | Out-Null
$replay = "build/issue68-replay-$([guid]::NewGuid().ToString('N'))"
.venv/Scripts/python.exe $holdout run $freeze ../FRAG-SEC-Holdout-65 $replay
if ($LASTEXITCODE -ne 0) { throw 'Holdout replay failed.' }
foreach ($name in 'run.json.gz', 'score.json') {
    if ((Get-FileHash "$replay/$name").Hash -ne (Get-FileHash "$published/$name").Hash) {
        throw "Holdout replay differs for $name."
    }
    Get-FileHash "$replay/$name"
}
```

[Checkpoint decision and per-issuer results](artifacts/phase06/EXPANDED_EXTRACTION_HOLDOUT.md)

## Phase 6 fresh verification holdout replay

Run from the repository root in Windows PowerShell with the project
environment on Python 3.12.14 and the two pinned revisions in Git history.
Both filing workers block sockets. The PowerShell check compares the replay
hashes with the published result and score.

```powershell
$evaluator = 'artifacts/phase06/fresh_verification_holdout.py'
$published = 'artifacts/phase06/fresh-verification'
New-Item -ItemType Directory -Force build | Out-Null
$replay = "build/issue77-replay-$([guid]::NewGuid().ToString('N'))"
.venv/Scripts/python.exe $evaluator run $published "$published/freeze.json" $replay
if ($LASTEXITCODE -ne 0) { throw 'Holdout replay failed.' }
foreach ($name in 'run.json.gz', 'score.json') {
    if ((Get-FileHash "$replay/$name").Hash -ne (Get-FileHash "$published/$name").Hash) {
        throw "Holdout replay differs for $name."
    }
    Get-FileHash "$replay/$name"
}
```

[Checkpoint decision and remaining evidence gaps](artifacts/phase06/FRESH_VERIFICATION_HOLDOUT.md)

## Phase 6 local filing repair

Use `frag repair-filing` on a preserved domestic Form 10-K to capture the
ordinary extraction stop and retry with locators proposed by the local model.
Use `frag replay-filing-repair` to compare a saved retry against the preserved
original. [Windows commands and pilot evidence](artifacts/phase06/FILING_REPAIR.md)

### Reviewed extraction example pilot

Run the retained maintenance and retrieval replays from the repository root
with the locked Python environment. The maintenance replay recreates the
draft diffs and runs their regressions on the pinned buggy revision.

```powershell
$saved = 'artifacts/phase06/reviewed-extraction'
$work = Join-Path 'build' ('issue86-replay-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $work | Out-Null
.venv/Scripts/python.exe artifacts/phase06/reviewed_extraction_pilot.py capture "$work/trace.json"
if ($LASTEXITCODE -ne 0) { throw 'Trace capture failed' }
.venv/Scripts/python.exe artifacts/phase06/reviewed_extraction_pilot.py replay "$saved/trace.json" "$work/drafts" "$saved/qwen3.json" "$saved/coder.json"
if ($LASTEXITCODE -ne 0) { throw 'Maintenance replay failed' }
.venv/Scripts/python.exe artifacts/phase06/reviewed_extraction_transfer.py replay "$saved/transfer.json.gz" --score "$work/transfer-score.json"
```

For a preserved domestic 10-K, set `$sourceId` and `$store` to its existing
source ID and store path, then explicitly opt in to the library.

```powershell
$library = "$saved/library.json"
.venv/Scripts/frag.exe repair-filing $sourceId --store $store --record "$work/repair.json" --reviewed-examples $library
.venv/Scripts/frag.exe replay-filing-repair "$work/repair.json" --store $store --reviewed-examples $library
```

[Pilot report, live model commands, and replay hashes](artifacts/phase06/REVIEWED_EXTRACTION_PILOT.md)

### Autodesk applicable-note replay

Run from the repository root in Windows PowerShell with the locked Python
environment. The replay blocks sockets.

```powershell
New-Item -ItemType Directory -Force build | Out-Null
$replay = "build/autodesk-notes-$([guid]::NewGuid().ToString('N')).json.gz"
.venv/Scripts/python.exe artifacts/phase06/autodesk_notes_replay.py $replay
if ($LASTEXITCODE -ne 0) { throw 'Autodesk replay failed.' }
if ((Get-FileHash $replay).Hash -ne (Get-FileHash artifacts/phase06/autodesk-notes-trace.json.gz).Hash) {
    throw 'Autodesk replay differs from the published record.'
}
```

[Original filing review and case results](artifacts/phase06/AUTODESK_NOTES_TRACE.md)

### Hilton, Lockheed Martin, and Republic Services applicable-note replay

Run this socket-blocked replay from the repository root in Windows PowerShell.

```powershell
New-Item -ItemType Directory -Force build | Out-Null
$crossIssuer = "build/cross-issuer-notes-$([guid]::NewGuid().ToString('N')).json.gz"
.venv/Scripts/python.exe artifacts/phase06/cross_issuer_notes_replay.py $crossIssuer
if ($LASTEXITCODE -ne 0) { throw 'Cross-issuer replay failed.' }
if ((Get-FileHash $crossIssuer).Hash -ne (Get-FileHash artifacts/phase06/cross-issuer-notes-trace.json.gz).Hash) {
    throw 'Cross-issuer replay differs from the published record.'
}
```

[Filing reviews and four-issuer audit](artifacts/phase06/CROSS_ISSUER_NOTES_AUDIT.md)

### Applicable-note discovery experiment

Run the socket-blocked replay from the repository root in PowerShell with
the locked environment and CPython 3.12.14.

```powershell
New-Item -ItemType Directory -Force build | Out-Null
$replay = "build/applicable-note-$([guid]::NewGuid().ToString('N')).json.gz"
.venv/Scripts/python.exe artifacts/phase06/applicable_note_experiment.py $replay
if ($LASTEXITCODE -ne 0) { throw 'Applicable-note replay failed.' }
if ((Get-FileHash $replay).Hash -ne (Get-FileHash artifacts/phase06/applicable-note-experiment.json.gz).Hash) {
    throw 'Applicable-note replay differs from the saved record.'
}
```

[Case scores and pinned inputs](artifacts/phase06/APPLICABLE_NOTE_EXPERIMENT.md)

To replay the expanded disclosure shortlist in the same environment:

```powershell
New-Item -ItemType Directory -Force build | Out-Null
$expanded = "build/expanded-note-discovery-$([guid]::NewGuid().ToString('N')).json.gz"
.venv/Scripts/python.exe artifacts/phase06/expanded_note_discovery.py $expanded
if ($LASTEXITCODE -ne 0) { throw 'Expanded disclosure replay failed.' }
if ((Get-FileHash $expanded).Hash -ne (Get-FileHash artifacts/phase06/expanded-note-discovery.json.gz).Hash) {
    throw 'Expanded disclosure replay differs from the saved record.'
}
```

[Expanded coverage and control results](artifacts/phase06/EXPANDED_NOTE_DISCOVERY.md)

### Applicable notes from the original filings

Run the Autodesk slice first, then verify the four-issuer replay against the
retained output using the same locked Python 3.12.14 environment.

```powershell
New-Item -ItemType Directory -Force build | Out-Null
$script = 'artifacts/phase06/original_note_replay.py'
$autodesk = "build/issue100-autodesk-$([guid]::NewGuid()).json.gz"
$cohort = "build/issue100-cohort-$([guid]::NewGuid()).json.gz"
.venv/Scripts/python.exe $script $autodesk --autodesk
if ($LASTEXITCODE -ne 0) { throw 'Autodesk original-note replay failed.' }
.venv/Scripts/python.exe $script $cohort
if ($LASTEXITCODE -ne 0) { throw 'Opened cohort original-note replay failed.' }
$retained = 'artifacts/phase06/original-note-replay.json.gz'
if ((Get-FileHash $cohort).Hash -ne (Get-FileHash $retained).Hash) {
    throw 'Original-note replay differs from the retained record.'
}
```

[Reviewed group-years, control results, and pinned inputs](artifacts/phase06/ORIGINAL_NOTE_REPLAY.md)

## Phase 6 fresh revenue lookup replay

Run from the repository root in Windows PowerShell with the locked project
environment on Python 3.12.14 and both pinned revisions in Git history.

```powershell
$evaluator = 'artifacts/phase06/fresh_lookup_holdout.py'
$published = 'artifacts/phase06/fresh-lookup'
New-Item -ItemType Directory -Force build | Out-Null
$replay = "build/issue85-replay-$([guid]::NewGuid().ToString('N'))"
.venv/Scripts/python.exe $evaluator run $published $replay
if ($LASTEXITCODE -ne 0) { throw 'Fresh lookup replay failed.' }
foreach ($name in 'run.json.gz', 'score.json') {
    if ((Get-FileHash "$replay/$name").Hash -ne (Get-FileHash "$published/$name").Hash) {
        throw "Fresh lookup replay differs for $name."
    }
    Get-FileHash "$replay/$name"
}
```

[Checkpoint decision and per-case results](artifacts/phase06/FRESH_LOOKUP_HOLDOUT.md)

## Phase 6 live search on opened filings

Run from the repository root in Windows PowerShell with the locked Python
environment. The live command uses the cached Qwen3 4B Q4_K_M weights and
Vulkan runtime. The replay reads recorded replies and blocks sockets.

```powershell
$runner = 'artifacts/phase06/live_revenue_lookup.py'
$scorer = 'artifacts/phase06/score_opened_live_lookup.py'
$out = Join-Path build ('opened-live-' + [guid]::NewGuid())
$retained = 'artifacts/phase06/opened-live-lookup'
.venv/Scripts/python.exe $runner "$out/live" --opened all
if ($LASTEXITCODE -ne 0) { throw 'Opened live lookup failed.' }
.venv/Scripts/python.exe $runner "$out/replay" --opened all --replay "$retained/all-run.json.gz"
if ($LASTEXITCODE -ne 0) { throw 'Opened live lookup replay failed.' }
.venv/Scripts/python.exe $scorer "$out/replay/run.json.gz" "$out/replay/score.json.gz"
if ($LASTEXITCODE -ne 0) { throw 'Opened lookup scoring failed.' }
```

[Autodesk slice, paired baseline, and qualification results](artifacts/phase06/OPENED_LIVE_LOOKUP.md)

## Phase 6 whole-filing cohort verification

Run from the repository root in Windows PowerShell with the locked Python
environment and both the #103 and #109 custody archives.

```powershell
$custody = 'artifacts/phase06/whole-filing-cohort/custody'
$verifier = 'artifacts/phase06/prepare_fresh_live_lookup.py'
.venv/Scripts/python.exe $verifier --whole-filing verify "$custody/sealed"
if ($LASTEXITCODE -ne 0) { throw 'The whole-filing cohort did not verify.' }
```

[Cohort seals, custody paths, and rebuild command](artifacts/phase06/whole-filing-cohort/README.md)

## Phase 6 applicable-note gap trace

Run from the repository root in Windows PowerShell with Python 3.12.14 from
the locked environment, the local #109 custody archives, and the historical
Git revisions. The command replays all 40 question-driven #110 lookups with
sockets blocked and checks the published trace.

```powershell
$trace = 'artifacts/phase06/applicable-note-gap-trace/trace.json.gz'
$out = Join-Path build ('applicable-note-gap-trace-' + [guid]::NewGuid())
.venv/Scripts/python.exe scripts/trace_applicable_notes.py $out --compare $trace
if ($LASTEXITCODE -ne 0) { throw 'Applicable-note trace replay failed' }
```

[Case findings and original evidence](artifacts/phase06/applicable-note-gap-trace/README.md)

## Phase 6 Hershey disclosure recovery

Run from the repository root with the same Windows environment and archives
as the applicable-note gap trace. The command checks all four experiment
outputs byte for byte with sockets blocked.

```powershell
$out = Join-Path build ('hershey-note-recovery-' + [guid]::NewGuid())
$record = 'artifacts/phase06/hershey-note-recovery'
.venv/Scripts/python.exe scripts/replay_hershey_notes.py $out --compare $record
if ($LASTEXITCODE -ne 0) { throw 'Hershey disclosure replay failed' }
```

[Paired results, original citations, and controls](artifacts/phase06/hershey-note-recovery/README.md)

## Phase 6 opened-cohort disclosure recovery

Run from the repository root with the same Windows environment and archives
as the applicable-note gap trace. The command replays both variants across
all 40 questions and checks all four experiment outputs byte for byte.

```powershell
$out = Join-Path build ('disclosure-recovery-' + [guid]::NewGuid())
$record = 'artifacts/phase06/disclosure-recovery'
.venv/Scripts/python.exe scripts/replay_disclosure_recovery.py $out --compare $record
if ($LASTEXITCODE -ne 0) { throw 'Disclosure recovery replay failed' }
```

[Case outcomes, reopened evidence, and controls](artifacts/phase06/disclosure-recovery/README.md)

## Phase 6 original monetary caption replay

From the repository root, replay the candidate's saved local-model replies
against the original CrowdStrike and Dollar Tree filings. The runner blocks
sockets and verifies the output byte for byte.

```powershell
$out = Join-Path build ('issue122-replay-' + [guid]::NewGuid())
.venv/Scripts/python.exe scripts/lookup_model_periods.py $out `
    --inputs artifacts/phase06/model-periods/inputs.zip `
    --inputs-sha256 97857029f28dfb02c95d55c1c5bbe09064575ed7e61f8e3043a2db326d99996d `
    --model-statements --model-money --replay artifacts/phase06/model-money/live-run.json.gz
if ($LASTEXITCODE -ne 0) { throw 'Monetary caption replay failed' }
```

[Baseline comparison and original citations](artifacts/phase06/model-money/README.md)

## Phase 6 applicable-note replay

From the repository root, replay the candidate's saved disclosure replies
against the original CrowdStrike and Dollar Tree filings. The runner blocks
sockets and verifies the regenerated evidence record byte for byte.

```powershell
$out = Join-Path build ('issue123-replay-' + [guid]::NewGuid())
.venv/Scripts/python.exe scripts/lookup_model_periods.py $out `
    --inputs artifacts/phase06/model-periods/inputs.zip `
    --inputs-sha256 97857029f28dfb02c95d55c1c5bbe09064575ed7e61f8e3043a2db326d99996d `
    --model-statements --model-money --model-notes --replay artifacts/phase06/model-notes/live-run.json.gz
if ($LASTEXITCODE -ne 0) { throw 'Applicable-note replay failed' }
```

[Comparison, evidence gaps, and controls](artifacts/phase06/model-notes/README.md)

## Phase 6 fiscal-calendar naming replay

### Bounded review of original revenue disclosures

The annual lookup pilot enables `--bounded-disclosure-review` with
`--model-statements --model-money --model-notes`. Install the optional
dependency from the repository root in PowerShell.

```powershell
uv sync --locked --extra disclosure-review
.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider tests/test_bounded_disclosure_review.py
```

The [pilot record](artifacts/phase06/annual-lookup-evaluation/bounded-disclosure-review/README.md)
contains the 40-case results and the sockets-blocked replay commands.

### Fresh 8B verifier evaluation

The held-out candidate missed the evidence gate. All candidate requests
timed out upstream, so none reached the 8B disclosure verifier.
[Results and PowerShell replay](artifacts/phase06/8b-verifier-holdout/MEASUREMENT.md)

### Annual revenue breakdown rounding

Pass `--allow-rounded-breakdown` with `--model-statements --model-money
--model-notes` in the model-led annual lookup to enable reconciliation at
published precision. The answer reports the original statement amount and
discloses any accepted rounding difference. The retained-reply checks
cover all three Avnet examples and preserve the original captures.

```powershell
$env:PYTHONPATH = 'src'
.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider tests/test_breakdown_precision_followup.py
```

### Issuer fiscal-year labels

Run from the repository root in Windows PowerShell. The runner reopens
original issuer naming evidence and checks all 18 lookup records and the
score byte for byte with sockets blocked.

```powershell
$out = Join-Path build ('issue132-replay-' + [guid]::NewGuid())
.venv/Scripts/python.exe scripts/compare_fiscal_calendar_naming.py $out --replay
if ($LASTEXITCODE -ne 0) { throw 'Fiscal-calendar naming replay failed' }
```

The model-led annual lookup accepts `--infer-fiscal-year-names` with
`--model-statements --recover-fiscal-year-names`. It discloses inferred
labels and cites the annual filing evidence. Historical captures use their
recorded settings. Run the focused checks against the retained #161 filings
and replies from the repository root.

```powershell
$env:PYTHONPATH = 'src'
.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider tests/test_issuer_naming_review.py -k 'inferred or inference or noncalendar'
```

The candidate lookup uses `--match-fiscal-calendar-evidence` with
`--recover-fiscal-year-names` and `--model-statements`.
[Comparison, original evidence, and replay](artifacts/phase06/annual-lookup-evaluation/fiscal-calendar-naming/README.md)

## Phase 6 combined annual revenue comparison

From the repository root in PowerShell, capture the #134 candidate on all
40 opened questions against the retained #128 baseline.

```powershell
$python = '.venv/Scripts/python.exe'
$live = Join-Path build ('annual-gap-recovery-live-' + [guid]::NewGuid())
& $python scripts/compare_annual_gap_recovery.py $live
if ($LASTEXITCODE -ne 0) { throw 'Combined annual revenue capture failed.' }
```

Replay the archived comparison with sockets blocked.

```powershell
$python = '.venv/Scripts/python.exe'
$evidence = 'artifacts/phase06/annual-lookup-evaluation/combined-gap-recovery'
$retained = Join-Path build ('annual-gap-recovery-retained-' + [guid]::NewGuid())
$replay = Join-Path build ('annual-gap-recovery-replay-' + [guid]::NewGuid())
Expand-Archive -LiteralPath "$evidence/captures.zip" -DestinationPath $retained
& $python scripts/compare_annual_gap_recovery.py $replay --replay $retained
if ($LASTEXITCODE -ne 0) { throw 'Combined annual revenue replay failed.' }
```

[Results and retained evidence](artifacts/phase06/annual-lookup-evaluation/combined-gap-recovery/README.md)
