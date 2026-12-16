# Recognition coverage character-gate replay

Removing the 11,000-character gate let the pinned reviewer evaluate all six
previously blocked requests from #207. The frozen verifier produced three
supported HEICO answers and withheld all three Jacobs answers. The independent
scorer reopened all 354 target citations and found zero unsupported numeric
answers. [Confirmed experiment](../../docs/RECOGNITION_COVERAGE_TOKEN_BUDGET_SPEC.md) ·
[#207 baseline](STEP_3_DISCLOSURE_RECOVERY_RESULTS.md)

| Filing observation | Initial evidence characters | Initial prompt tokens | Confirmation prompt tokens | Scored answer |
| --- | ---: | ---: | ---: | --- |
| HEICO FY2023 | 12,082 | 2,857 | 1,614 | USD 2,968,105,000 |
| HEICO FY2024 | 12,082 | 2,862 | 1,619 | USD 3,857,669,000 |
| HEICO FY2025 | 12,081 | 2,860 | 1,617 | USD 4,485,044,000 |
| Jacobs FY2023 | 12,005 | 2,905 | 1,640 | Evidence unavailable |
| Jacobs FY2024 | 12,004 | 2,903 | 1,638 | Evidence unavailable |
| Jacobs FY2025 | 12,003 | 2,900 | 1,635 | Evidence unavailable |

The frozen baseline reproduced all six saved cases. Its initial and recovery
coverage requests stopped before inference. The replay removed only that
character check and locked each noncoverage request and reply to its paired
#207 record. It used the same filings, verifier modules, model weights, runtime,
8,192-token context, and 650-token output allowance. Before each changed-arm
completion, the pinned local runtime formatted and tokenized the exact
messages. All 12 counts matched the prompt usage returned by the chat endpoint.
The first passes generated 46 tokens for each HEICO case and 49 for each Jacobs
case. Each confirmation generated 25 tokens.

The HEICO policy source at `8:1308097` states the company's transfer-of-control
rule and describes both point-in-time and over-time recognition. The verifier
marked Jacobs' links complete too. Its two selected excerpts at `8:1827996` and
`8:1835480` cover engineering, procurement and construction contract revenue
and variable consideration, respectively. That pair alone leaves the scope of
other consolidated streams unestablished. The unchanged Jacobs fiscal-year
naming and disclosure applicability checks independently withheld the amounts.
[HEICO FY2025 filing](https://www.sec.gov/Archives/edgar/data/46619/000004661925000082/hei-20251031.htm) ·
[Jacobs FY2025 filing](https://www.sec.gov/Archives/edgar/data/52988/000162828025053316/jec-20250926.htm)

The six CAVA controls used their recorded requests and replies under both
gates. The three partial controls still lacked restaurant revenue coverage.
The three complete controls matched their saved verified outcomes. All 180
CAVA citations reopened against the original. The CAVA controls used offline
replay, so the token measurements in the table cover the new target calls.

## Reproduction

Use Python 3.12.14 and the pinned #152 source snapshot and optional dependencies
described in the [#197 snapshot setup](SEMANTIC_DISCLOSURE_DISCOVERY_RESULTS.md#reproduction)
and the [#207 replay setup](STEP_3_DISCLOSURE_RECOVERY_RESULTS.md#replay-inputs).
The [capture archive](recognition-coverage-budget-captures.zip) contains the
formatted prompts, exact requests and replies, token counts and output
reservations, coverage verdicts, answer records, scores and original citations.
The archive SHA-256 is
`395e7c5edd6f0c0ae51fe793f145681f9adbd6ef5c71fe04adf2433bcac05607`.

```powershell
if (-not (Test-Path build/step3-replay-verifier)) {
  Expand-Archive -LiteralPath artifacts/phase06/step-3-disclosure-verifier.zip -DestinationPath build/step3-replay-verifier
}
if (-not (Test-Path build/step3-retained)) {
  Expand-Archive -LiteralPath artifacts/phase06/step-3-disclosure-recovery-captures.zip -DestinationPath build/step3-retained
}
Expand-Archive -LiteralPath artifacts/phase06/recognition-coverage-budget-captures.zip -DestinationPath build/recognition-budget-208-retained
$targetSnapshot = 'build/semantic-197-152'
$optionalDeps = (Resolve-Path build/step3-disclosure-extras).Path
$env:PYTHONPATH = "$targetSnapshot/src;$targetSnapshot/scripts;$targetSnapshot/artifacts/phase06;$optionalDeps"
& .venv/Scripts/python.exe -B artifacts/phase06/recognition_coverage_budget_experiment.py build/recognition-budget-208-offline `
  --verifier build/step3-replay-verifier --retained build/step3-retained/corrected/targets `
  --replay build/recognition-budget-208-retained
if ($LASTEXITCODE -ne 0) { throw 'Recognition coverage replay failed.' }
```

The offline command blocks sockets and compares every generated record
byte for byte with the archive. To run the controlled experiment live, use a
new output directory and omit `--replay`. The live runner checks the frozen
runtime and weights, then starts the reviewer on loopback port 18210.
