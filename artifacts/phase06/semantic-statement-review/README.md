# Semantic annual statement review controls (#183)

The #184 comparison and socket-blocked replay commands are in the [opened cohort runbook](COHORT.md).

The focused replay used the original runner archive and the nine retained
Qwen3-4B review replies. It translated the historical excerpt references into
the table-qualified identifiers used by the normal filing-scoped lookup.
Each control isolated one nominated table in the full original filing.
The replay reused downstream responses only when the full request matched.
Requests with no saved match reached an evidence gap.

| Filing and original table | Statement validation | First stop |
| --- | --- | --- |
| HealthEquity 2025, table 26 | Accepted the combined operations and comprehensive income statement | Fiscal-period extraction |
| H2O America 2024, table 26 | Accepted the full statement of comprehensive income | Fiscal-period extraction |
| Vestis 2025, table 13 | Accepted the consolidated and combined income statement | Fiscal-period extraction |
| Flexsteel 2025, table 14 | Accepted the income and comprehensive income statement | Fiscal-period extraction |
| Xponential Fitness 2024, table 32 | Accepted consolidated operations including losses with split parentheses | Fiscal-period extraction |
| Carpenter Technology 2025, table 104 | Rejected the revenue row cited as heading. The proposed earnings row displays pretax income. | Statement scope |
| Vestis 2025, table 32 | The reviewer made no claim for revenue disaggregation. | Statement scope |
| Northwest Pipe 2024, table 120 | The reviewer made no claim for the segment summary. | Statement scope |
| Kontoor Brands 2024, table 69 | Rejected the embedded revenue label cited as heading. The proposed earnings row repeats revenue. | Statement scope |

[Control record](controls.json) retains the original hashes, claims and
reopened heading, revenue and earnings locators for every accepted table.
The lookup withheld all nine numeric answers. Synthetic cases cover
fabricated and cross-table citations, an incorrect revenue reference,
pretax and revenue earnings nominations, incompatible periods, dimensioned
contexts, incompatible concepts, qualified earnings labels, intervening
headings, geographic or segment scope, and an unresolved competing
nomination. The opened-cohort live score is tracked in #184.

Replay from the `build/issue-183` worktree with the local Python environment
and #181 runner archive. The script blocks sockets and verifies the pinned
runner and review reply hashes before lookup.

```powershell
$env:PYTHONPATH = 'src'
New-Item -ItemType Directory -Path build -Force | Out-Null
../issues-180-181-integration/.venv/Scripts/python.exe -B scripts/replay_semantic_statement_controls.py `
    ../issue-181/build/measurement/input/inputs.zip `
    ../intel-4b-residency-probe/filings-8fc5c1db `
    ../intel-4b-residency-probe/review-b892592d `
    build/semantic-controls.json
(Get-FileHash build/semantic-controls.json).Hash -eq (Get-FileHash artifacts/phase06/semantic-statement-review/controls.json).Hash
```

The expected comparison is `True`.
