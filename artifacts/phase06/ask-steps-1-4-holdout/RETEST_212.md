# Steps 1–4 regression repeat after the cover-page fix

The six questions and their order, independent expected evidence, SEC response
bytes, scoring code, and pinned local model match the completed
[#211 pilot](README.md). The candidate snapshot differs in three modules
changed by [#212](../../../docs/FILING_COVER_MARKUP_SPEC.md), the original HTML
reader and the annual and quarterly cover-date readers. The original cases
have already been opened, so this repeat measures regressions and remaining
failures on those cases.

## Results

| Step | #211 baseline | After #212 |
| --- | --- | --- |
| 1. Resolve request | 6 of 6 passed | 6 of 6 passed. The two-issuer clarification made zero SEC requests. |
| 2. Acquire filing | 2 of 5 passed | 5 of 5 passed. The four cold requests preserved the correct originals, and Chemed's repeat reused its filing with zero SEC requests. |
| 3. Retrieve evidence | 2 numeric requests reached retrieval | All 5 reached retrieval. Four failed and one lacked enough trace detail to score disclosure retrieval. |
| 4. Check evidence | 2 numeric requests reached verification | All 5 reached verification. Ask withheld every numeric answer. |

Chemed, including its repeat, and Cavco stopped at the evidence tying the
statement cells to the requested fiscal period. Badger Meter stopped at
the stand-alone Q3 revenue cell. Comfort Systems USA had both correct
statement values in the ranked evidence. The trace leaves disclosure
retrieval indeterminate, and the verifier kept both values provisional.
The five numeric requests represent four unique questions and one warm repeat.

All six Ask responses and per-case scores reproduced with networking disabled.
The [retest capture](retest-212.zip) contains the candidate, freeze, model replies,
traces, and scores. Its SHA-256 is
`0133d6d2e09671aa64d9478c1d13f6447963d0ae54c108b7f4fb42eac097ec6c`.

## Replay

Use the complete baseline capture's `expanded` directory. The instructions
in [RUNNER.md](RUNNER.md) show how to extract that archive. From the repository
root, extract the retest capture and use its candidate and saved model replies.

```powershell
$fragBaseline = 'build/ask-steps-1-4-holdout/expanded'
$fragRetest = 'build/steps-1-4-retest-archive'
Expand-Archive -Path artifacts/phase06/ask-steps-1-4-holdout/retest-212.zip -DestinationPath $fragRetest
$env:PYTHONPATH = "$fragRetest/candidate/src;build/step3-disclosure-extras"
& .venv/Scripts/python.exe -B artifacts/phase06/ask-steps-1-4-holdout/run_candidate.py `
  --inputs "$fragBaseline/runner/inputs.json" --output "$fragRetest/reproduced" `
  --assets build/unified-ask/web/dist --replay-from "$fragRetest/live"
& .venv/Scripts/python.exe -B artifacts/phase06/ask-steps-1-4-holdout/expanded/score_expanded.py `
  --expected "$fragBaseline/scorer/expected.json" --actual "$fragRetest/reproduced/actual.jsonl" `
  --out "$fragRetest/reproduced/score.json" --root $fragBaseline
```
