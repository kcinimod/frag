# Opened filing qualification for issue #102

## Qualification brief

Can live Qwen3 4B Q4_K_M search supply the original statement row needed
for verified annual revenue lookup and applicable disclosures? Use the four
opened originals and twelve annual questions from #100. Run Autodesk first.
The candidate adds live table and row search to the #100 verification path.
Run the current rules-only standalone path as the paired baseline. Use
the saved #100 results and frozen filing reviews to score both where applicable.

Keep filing bytes, questions, original cell checks, and candidate disclosure
checks fixed. Score exact observations, reviewed disclosure discovery and
support, and verified answers with reopenable citations. Require 12 of 12
answers, 62 of 62 reviewed disclosure group-years found and supported, and
zero unsupported numeric answers. Run the missing, conflicting, inapplicable,
previously supported, and absent-period controls. Regenerate the candidate
and score with sockets blocked before qualifying this configuration for the
separate sealed holdout.

The first pass used each question verbatim. Three comparative years selected
unsupported rows, while the rules-only baseline located all twelve physical
cells and withheld the amounts at verification. The follow-up changes the
search input to request the annual metric row across all years. The original
question still determines which observation the lookup must verify. Keep the
search prompts, model, source bytes, checks, and scoring fixed. Compare this
change with the first pass on the opened filings and use the same gate.

## Results

| Run | Exact original cells | Verified and cited answers | Reviewed group-years found and supported | Unsupported numeric answers |
| --- | ---: | ---: | ---: | ---: |
| Verbatim questions, Autodesk first | 2/3 | 2/3 | 12/18 | 0 |
| Verbatim questions, four filings | 9/12 | 9/12 | 47/62 | 0 |
| Annual row question, Autodesk first | 3/3 | 3/3 | 18/18 | 0 |
| Annual row question, four filings | 12/12 | 12/12 | 62/62 | 0 |
| Rules-only standalone baseline, four filings | 12/12 | 0/12 | 0/62 | 0 |

The candidate reproduced the twelve #100 lookup records and reopened each
revenue cell and applicable disclosure against the original. The verbatim
run missed Autodesk FY2023 and Republic Services FY2022 at table nomination,
and Hilton FY2022 at row selection. The annual row question leaves fiscal
year interpretation to the original statement checks.

The extra Lockheed Martin FY2021 question exposed a remaining absence gap in
both the final candidate and rules-only baseline. The candidate found the
reviewed revenue row, but other visible header cells prevented the period
checker from establishing the complete statement inventory. The lookup
withheld an amount and gave an evidence gap. The released #77 absent-period
regressions still reopen their reviewed period inventories. The #100 tests
also exercise missing, conflicting, inapplicable, and previously supported
disclosures.

The opened lookup gate passed. A sealed evaluation still needs to measure
grounded absences on the independently reviewed controls in its own cohort.
An intake smoke test used the opened Republic Services 10-K and a synthetic
FY2021 question. The live candidate withheld the number, reopened the
statement-period citation, and replayed byte for byte through the external
archive entry point. This question is outside the scored cohort.

## Run and replay

Run from the pinned checkout on Windows with the locked environment and the
cached [Qwen3 4B Q4_K_M and Vulkan runtime](UNFAMILIAR_FILING_SEARCH.md).
The live runner checks the hashes of the weights and runtime files before
starting llama.cpp b6500 on loopback with Vulkan1, 99 GPU layers, four prompt
and generation threads, one slot, and an 8,192-token context. Requests use
temperature 0, seed 0, a JSON grammar, and a maximum of 80 reply tokens.
The stored requests are the search payloads sent to the local chat endpoint
with model alias `frag-layout-guidance`. Replies are the exact returned
message contents. The case records include unverified evidence, applicable
notes, and reopened citations. The standalone lookup uses a deterministic
plan and its replay record omits the configurable local planner alias.

```powershell
$python = '.venv/Scripts/python.exe'
$runner = 'artifacts/phase06/live_revenue_lookup.py'
$scorer = 'artifacts/phase06/score_opened_live_lookup.py'
$retained = 'artifacts/phase06/opened-live-lookup'
$out = Join-Path build ('opened-live-' + [guid]::NewGuid())
& $python $runner "$out/autodesk" --opened autodesk
& $python $runner "$out/all" --opened all
& $python $runner "$out/rules" --opened all --rules
& $python $scorer "$out/all/run.json.gz" "$out/all/score.json.gz"
```

Use the retained replies for byte-for-byte reproduction. Both the replay
and scorer block Python socket operations. The regression tests compare
compressed bytes for the Autodesk and full opened runs and scores.

```powershell
& $python $runner "$out/replay" --opened all --replay "$retained/all-run.json.gz"
& $python $scorer "$out/replay/run.json.gz" "$out/replay/score.json.gz"
foreach ($file in @('run', 'score')) {
    if ((Get-FileHash "$out/replay/$file.json.gz").Hash -ne (Get-FileHash "$retained/all-$file.json.gz").Hash) {
        throw "The opened $file did not reproduce."
    }
}
$tests = Join-Path build ('opened-live-tests-' + [guid]::NewGuid())
& $python -m pytest -q --basetemp $tests tests/test_live_revenue_lookup.py tests/test_original_note_replay.py tests/test_opened_absent_periods.py
```

The first diagnostic runs replay with `--verbatim-search`. The standalone
rules-only baseline requires no model files, and rerunning it regenerates its
run record with sockets blocked. Use the same scorer for its paired result.

## Sealed intake

The [freeze manifest](opened-live-lookup/freeze.json) pins both runner modes,
the opened scorer, the real model and runtime, and the retained records.

Supply a separately pinned runner ZIP with the #85 runner manifest schema.
Pack the manifest, source metadata, original filings, and questions. Keep
reviews and expected answers in the separate scorer archive. The runner
accepts the supplied archive and hash for either arm and emits the same
case-level search, evidence, and answer records.

```powershell
# Set $sealedInputs and $sealedSha to the separately frozen archive and its digest.
& $python $runner "$out/sealed-candidate" --inputs $sealedInputs --inputs-sha256 $sealedSha
& $python $runner "$out/sealed-rules" --inputs $sealedInputs --inputs-sha256 $sealedSha --rules
& $python $runner "$out/sealed-replay" --inputs $sealedInputs --inputs-sha256 $sealedSha --replay "$out/sealed-candidate/run.json.gz"
```

The sealed run needs a separate scoring command and archive for its independently
reviewed questions. Issue #102 exercised the opened originals only.
