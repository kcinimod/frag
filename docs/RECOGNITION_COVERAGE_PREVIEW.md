# Revenue recognition coverage in Ask

The preview checks whether original recognition policies cover the full reported consolidated revenue observation. Each stream must come from a product or service breakdown that reconciles to that observation, or the filing must establish a policy covering the consolidated observation. FRAG uses the filing's own row labels to check links to stream-specific policy evidence. When those labels and the policy use different wording, the preview can preserve an evidence gap. A filing-wide policy can also support a reconciled product partition when the filing's recognition disclosures establish one policy for the consolidated observation.

A bounded recovery pass opens nearby original policy context. Confirmed links supply original citations. Missing or conflicting scope leaves the amount provisional. The model-assisted lookup versions the coverage check and keeps earlier captures replayable without requesting the new stage. Ask uses a separate versioned recognition cache for rechecked and model-assisted evidence. [Spec and tickets](https://github.com/kcinimod/frag/issues/198)

## Try in Ask

From the Ask worktree in PowerShell, start the browser with its usual store and local model configuration. The preview is opt-in while validation is limited to the pinned Qwen3 4B reviewer and opened cases.

```powershell
$env:PYTHONPATH = (Resolve-Path src).Path
$python = (Resolve-Path ../../.venv/Scripts/python.exe).Path
& $python -B -c 'from frag.cli import main; raise SystemExit(main())' serve --store artifacts/phase01/local-store/browser --verify-recognition-coverage
```

Open Ask and enter `What was CAVA revenue in FY2024?`. With the full policies verified, the response includes the original notes. If recognition evidence is incomplete, the response explains the gap and links to the original evidence it could establish. Repeat the lookup using the saved filing. Open the citations from the response in both runs. The API regression test exercises these outcomes with the preserved CAVA filing and controlled model replies.

## Verification

The [retained validation capture](../artifacts/phase06/recognition-coverage-validation.zip) contains ten live Qwen3 4B coverage checks. All three partial CAVA cases withheld coverage of restaurant revenue, all three complete CAVA cases cleared the check, and the three Sprouts cases and Deckers FY2025 retained complete coverage. The capture tests the coverage decision with the frozen original observations. It does not measure live model-led statement selection in Ask. The archive SHA-256 is `75019ef0d8cae8f76fb11c9d8bac97b863ab2f40d54c2d62bf2d7ff1ae1fe801`.

The focused Ask and coverage tests passed 26 cases. The broader applicability and Ask test selection passed 154 cases with one skip before the final whole-company response adjustment. The full Ask suite reported 1,072 passes, four failures, and 12 skips. All four historical replay failures also occurred on the untouched Ask revision `26d8cc9`.

Use the original capture archive to replay the coverage decisions without model servers. Run these commands from the Ask worktree.

```powershell
$env:PYTHONPATH = "$(Resolve-Path src);$(Resolve-Path artifacts/phase06)"
$python = (Resolve-Path ../../.venv/Scripts/python.exe).Path
$run = Join-Path ../../build ('recognition-coverage-review-' + [guid]::NewGuid())
$retained = Join-Path $run retained
Expand-Archive -LiteralPath artifacts/phase06/recognition-coverage-validation.zip -DestinationPath $retained
& $python -B scripts/check_recognition_coverage.py (Join-Path $run cava-replay) --replay (Join-Path $retained cava)
if ($LASTEXITCODE -ne 0) { throw 'CAVA coverage replay failed.' }
& $python -B scripts/check_recognition_coverage.py (Join-Path $run controls-replay) --controls --replay (Join-Path $retained controls)
if ($LASTEXITCODE -ne 0) { throw 'Recognition coverage control replay failed.' }
```
