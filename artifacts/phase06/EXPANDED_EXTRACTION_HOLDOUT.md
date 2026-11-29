# Expanded revenue extraction holdout results

The #67 candidate missed the #68 checkpoint. It matched all three annual
observations for **7 of 12 issuers**, up from **2 of 12** for the pinned #66
baseline. It passed **0 of 4** grounded absent-period controls and issued
**zero incorrect numeric answers**. Keep browser and CLI integration
deferred at this checkpoint.

| Measure | Baseline | Candidate |
| --- | ---: | ---: |
| Reviewed consolidated statements selected | 8/12 | 8/12 |
| Reviewed consolidated revenue rows selected | 8/12 | 8/12 |
| Exact annual observations | 6/36 | 21/36 |
| Issuers with every observation exact | 2/12 | 7/12 |
| Verified exact observations | 0/36 | 0/36 |
| Standalone supported numeric answers | 0/36 | 0/36 |
| Standalone grounded absent-period controls | 0/4 | 0/4 |
| Standalone incorrect numeric answers | 0/40 | 0/40 |
| Existing filing workflow supported numeric answers | 0/36 | 0/36 |
| Existing filing workflow grounded absent-period controls | 0/4 | 0/4 |
| Existing filing workflow incorrect numeric answers | 0/40 | 0/40 |

Each path returned 40 evidence gaps per revision, including all four
absent-period controls. Every request stopped before the planner and
neither path emitted any numeric answers. The candidate
matched the reviewed annual observations for Bath & Body Works and Ulta
Beauty, but the inspector did not establish a citable period inventory
for either. Burlington stopped at selection. Dick's Sporting Goods
selected the reviewed row and stopped at fiscal labels and monetary scale.

| Issuer | Baseline exact fiscal years | Candidate exact fiscal years | Candidate stop |
| --- | --- | --- | --- |
| 3M | None | None | No candidate |
| Applied Materials | None | 2023 to 2025 | Verification gap |
| Bath & Body Works | None | 2022 to 2024 | Verification gap |
| Burlington Stores | None | None | No candidate |
| Chevron | None | None | No candidate |
| Deere | None | None | No candidate |
| Dick's Sporting Goods | None | None | Extraction gap |
| Micron Technology | None | 2023 to 2025 | Verification gap |
| Motorola Solutions | 2022 to 2024 | 2022 to 2024 | Verification gap |
| Ralph Lauren | None | 2023 to 2025 | Verification gap |
| Ulta Beauty | None | 2022 to 2024 | Verification gap |
| Waste Management | 2022 to 2024 | 2022 to 2024 | Verification gap |

The score records each reviewed and extracted observation, original
value-cell byte position, statement and row selection, and lookup outcome.
The compressed run retains both revisions' complete inspection and lookup
payloads. The filing workflow was exercised with a fixed offline lookup
plan adapter. Earlier lookup, growth, and citation regressions are recorded
in the #67 candidate handoff.
[Per-issuer and per-observation score](expanded-extraction/holdout/score.json) ·
[Raw run](expanded-extraction/holdout/run.json.gz) ·
[Candidate regressions](EXPANDED_EXTRACTION_CANDIDATE.md)

The frozen scorer checks the reviewed row, the period inventory, and
whether the original period citation opens. A future freeze should also
compare the citation's own locators to the reviewed header cells. Every
absent-period control in this run returned an evidence gap with no
period citation, so this additional check would leave the decision unchanged.

## Custody and offline replay

The code and decision rules were committed in `86d7e12`. The freeze record
was committed in `1d27c7d` before running either revision on the sealed
inputs. The #65 verifier confirmed both custody seals and zero overlap in
issuer family, CIK, accession, and original hash across the held-out,
development, and earlier inventories. The repeated run independently
verified the same custody record and reproduced both results byte for byte.
[Freeze record](expanded-extraction/holdout-freeze.json) ·
[Scoring protocol](EXPANDED_EXTRACTION_HOLDOUT_PROTOCOL.md)

From Windows PowerShell in the repository root, use the project Python
environment, both sealed `#65` archives in their custody folders, and the
Git history containing the two pinned revisions. The run used Python
3.12.14 and blocked sockets in both extraction processes.
Each invocation uses a new output directory. If a write is interrupted,
start the replay with a fresh directory.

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

The SHA-256 for `run.json.gz` is
`118b3c9b07f99b8cb61e047c72fda0d260ded608bf75edf3fe00e5c1dbb2168f`.
The SHA-256 for `score.json` is
`861ca342e2797f947808de8cd78640104b9a5bbfe415159fae8e0f96affb1f39`.
