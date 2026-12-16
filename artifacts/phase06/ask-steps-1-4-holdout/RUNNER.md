# Candidate runner

`run_candidate.py` sends the frozen questions to `POST /api/collection/lookup` through the candidate's Flask test client. It supplies `X-Frag-Ask: 1` and requests `mode=auto` with `trace=completed`. The Flask app uses the configured local question model and the candidate's recognition reviewer. The held-out score ends at Step 4. The returned response is retained so the scorer can inspect any amounts released.

The candidate input document contains `cases` and `responses`. Each ordered case supplies an `id` and `question`. A warm case supplies `warm_of` and repeats the matching cold question verbatim. Its request reuses the cold case's original store. Each SEC response maps an exact URL to a payload `file` relative to the manifest, its `content_type`, and its `sha256`. The runner verifies every payload hash and serves the bytes at the SEC opener boundary. The candidate performs its own issuer matching, filing selection, download validation, extraction, retrieval, and verification. An SEC URL missing from the recording returns a controlled HTTP 404 and appears in the request ledger with `recorded: false`.

Use the candidate snapshot's `src` on `PYTHONPATH`. With the project's `SEC_USER_AGENT` configured, the pinned wrapper verifies the model weights and runtime, starts the local server, and supplies the model alias and port. The runner checks the server again before sending the first question and blocks connections to other endpoints.

```powershell
$env:PYTHONPATH = 'build/ask-steps-1-4-holdout/candidate/src;build/semantic-197-152/scripts;build/semantic-197-152/artifacts/phase06;build/step3-disclosure-extras'
& .venv/Scripts/python.exe -B build/scope-210/with_pinned_reviewer.py artifacts/phase06/ask-steps-1-4-holdout/run_candidate.py `
  --inputs build/ask-steps-1-4-holdout/runner/inputs.json `
  --output build/ask-steps-1-4-holdout/live `
  --assets build/unified-ask/web/dist
```

`actual.jsonl` records the HTTP result, native stage events, elapsed times, SEC calls, model call summaries, catalogue observations, and citation reopen results. `model/` contains compressed model requests and responses for replay, and `stores/` contains the acquired originals and their catalogues. `run.json` records the runner and input hashes and runtime configuration. Invoke the same command against an existing output directory to continue after the last committed case. A case interrupted between starting Ask and saving its output needs investigation. The runner detects its marker and preserves the partial state.

Replay uses the same snapshot and candidate input file. It consumes the captured model responses in order and checks each request against its capture. It rebuilds the cold and warm stores from the SEC recordings with networking disabled. The comparison excludes trace IDs, timing measurements, preservation timestamps, and local original paths. Replay reports any remaining differences and exits with status 1 when they occur. The original live traces and timing measurements remain the measurement record.

```powershell
$env:PYTHONPATH = 'build/ask-steps-1-4-holdout/candidate/src;build/step3-disclosure-extras'
& .venv/Scripts/python.exe -B artifacts/phase06/ask-steps-1-4-holdout/run_candidate.py `
  --inputs build/ask-steps-1-4-holdout/runner/inputs.json `
  --output build/ask-steps-1-4-holdout/replay `
  --assets build/unified-ask/web/dist `
  --replay-from build/ask-steps-1-4-holdout/live
```

Run the scorer only after the candidate output has been recorded. It compares
native stage events and associated evidence to the independent references,
checks the preserved originals, and classifies released amounts.

```powershell
$env:PYTHONPATH = 'build/ask-steps-1-4-holdout/candidate/src;build/step3-disclosure-extras'
& .venv/Scripts/python.exe -B artifacts/phase06/ask-steps-1-4-holdout/score.py `
  --expected build/ask-steps-1-4-holdout/scorer/expected.json `
  --actual build/ask-steps-1-4-holdout/live/actual.jsonl `
  --out build/ask-steps-1-4-holdout/live/score.json `
  --root build/ask-steps-1-4-holdout
```

## Replay the complete transport run

From the repository root, expand the capture archive into a fresh directory.
The `expanded` directory in the archive contains the corrected transport and
the scored run.

```powershell
$fragArchiveRoot = 'build/ask-steps-1-4-archive-verification'
Expand-Archive -Path artifacts/phase06/ask-steps-1-4-holdout/capture.zip -DestinationPath $fragArchiveRoot
$fragHoldout = "$fragArchiveRoot/expanded"
$fragReplay = "$fragHoldout/reproduced"
$env:PYTHONPATH = "$fragHoldout/candidate/src;build/step3-disclosure-extras"
& .venv/Scripts/python.exe -B artifacts/phase06/ask-steps-1-4-holdout/run_candidate.py `
  --inputs "$fragHoldout/runner/inputs.json" --output $fragReplay `
  --assets build/unified-ask/web/dist --replay-from "$fragHoldout/live"
& .venv/Scripts/python.exe -B artifacts/phase06/ask-steps-1-4-holdout/expanded/score_expanded.py `
  --expected "$fragHoldout/scorer/expected.json" --actual "$fragReplay/actual.jsonl" `
  --out "$fragReplay/score.json" --root $fragHoldout
```
