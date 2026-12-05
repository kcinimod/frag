# Can a prompt apply the disclosure checks?

Neither prompt recovered any of the four provisional lookups. Both prompts helped nominate plausible evidence from the bounded original-filing excerpts. Adding the detailed rules produced the same applicability claims and standalone outcomes. The test used local Qwen3-4B-Instruct-2507 Q4_K_M with temperature 0, seed 0, and the same candidate excerpts for both prompts. [Experiment brief](BRIEF.md) · [Requests, replies, and reopened verdicts](run.json.gz)

| Cases | Model nominations | Standalone lookup with the unchanged verifier |
| --- | --- | --- |
| Intuitive Surgical FY2022–FY2024 | Both prompts supplied the original Cash Flow Hedges passage. It says the amounts reclassified into revenue and expenses were immaterial for the periods presented. Both prompts called it support for each year. | All three remained provisional. The verifier reopened the passage and still required an original annual tie for the revenue reclassification. |
| KLA FY2023 | Both prompts identified an evidence gap. They supplied the purchase-allocation disclosure for the private acquisition and the separate Orbograph disposition. | Provisional. The allocation did not connect the acquired business to consolidated results. |
| Gilead FY2024 positive control | Both prompts nominated the original supported product-sales hedge table and an overlapping span that combines the lead-in, annual table, and following discussion. | The original table remained supported. The overlapping span entered the paragraph path and produced an unresolved verdict. The added verdict withheld the previously verified answer in both arms. |

The two prompts made three sufficiency claims each that the verifier did not accept. The Intuitive Surgical passage was new to the #115 shortlist and worth reopening. A separate check would need to tie its reference to the periods presented to the relevant fiscal years before treating the immateriality disclosure as sufficient. The test also exposes a preservation regression when overlapping model nominations create new mandatory checks. These are results from four opened provisional lookups and one positive control, with a keyword-based shortlist and one local model.

## Head-to-head verification follow-up

The #115 Python replay recovered six lookups. This prompt diagnostic focused on the four cases that remained provisional and one positive control. To compare verification directly, give Python and the model the same original statement and disclosure evidence for all six recovered cases and the same wrong-year, wrong-scope, and conflicting-amount controls. Score their verdicts against the same independent reference. Record evidence nomination and verification separately so a promising passage and a supported answer each get the appropriate credit. This follow-up is a proposed experiment.

## Offline replay on Windows

Run from the repository root with the locked Python environment and the local #109 runner archive. The replay regenerates the exact requests, reuses the retained model replies with Python sockets blocked, and checks the reproduced outcomes and gzip hash.

```powershell
$run = 'artifacts/phase06/model-disclosure-prompt/run.json.gz'
$out = Join-Path build ('disclosure-prompt-replay-' + [guid]::NewGuid() + '.json.gz')
.venv/Scripts/python.exe scripts/test_disclosure_prompt.py $out --replay $run
if ($LASTEXITCODE -ne 0 -or (Get-FileHash $run).Hash -ne (Get-FileHash $out).Hash) {
    throw 'The disclosure prompt replay differs'
}
```
