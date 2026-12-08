# Annual statement and revenue row selection

Primary statement validation recovered the exact original revenue cell for
all 18 present-period questions among the 19 #128 selection stops. It
preserved the 18 original baseline cells, bringing selection coverage to
36 of 36 reviewed cells on the opened cohort. For AbbVie FY2021, the
selected statement displays FY2022–FY2024. Lookup returned an evidence gap
because establishing an absence requires verified period inventory and
issuer fiscal-year evidence.

| Filing | Stopped fiscal years | Independently reviewed table and row | Other tables accepted by the #128 reviewer |
| --- | --- | --- | --- |
| AbbVie | 2021–2024 | 94 / 3, Net revenues | 220, geographic revenue |
| Align Technology | 2022–2024 | 27 / 4, Net revenues | 73 and 76, segment and geographic revenue |
| CAVA | 2022–2024 | 23 / 7, Revenue | 29 and 47, revenue note and segment reconciliation |
| HEICO | 2023–2025 | 26 / 5, Net sales | 54 and 55, revenue disaggregation and industry revenue |
| Jacobs | 2023–2025 | 40 / 3, Revenues | 45, revenue disaggregation |
| Xylem | 2022–2024 | 37 / 5, Revenue | 51, revenue by application |

The reviewer supported the original table and row in all 19 stops. Each
lookup stopped at the uniqueness check after the reviewer also accepted a
competing table. The candidate checks the nominated title against original
statement wording and requires tagged consolidated operating results and
earnings for the same annual interval ending on the cover date. It checks
the physical label and competing revenue rows. Synthetic controls exercise
competing full statements with and without an additional review timeout,
tagged components, unfamiliar totals, an untagged printed total, interim
and segment titles, and a supplemental table sharing the statement title
and annual earnings. This candidate requires recognizable statement wording
and supported operating and earnings tags. The comparison covers the opened
cohort.

All 40 #128 baseline cases reproduce from their retained replies. The
candidate uses the same statement requests and replies and keeps downstream
verification active. The 19 recovered lookups reached period requests without
historical replies and returned evidence gaps. Across the cohort the candidate
returned 38 evidence gaps, the historical grounded Avnet abstention, and the
historical unsupported Sprouts abstention. It returned zero numeric answers
and established zero incorrect fiscal-year links. No live inference was
needed for the selection comparison. The observed gain qualifies the selection
candidate for the combined opened-cohort check under [#129](https://github.com/kcinimod/frag/issues/129).

[Approved brief](BRIEF.md) · [Case records and score](captures.zip) · [#128 capture and scorer custody](../fiscal-period-regression/README.md)

The candidate archive contains all 40 canonical records with their exact
requests, replies and failure states, plus the score with SHA-256 spans for
reopening each credited statement, title, label and physical value cell.
Archive SHA-256 is
`a0e8f07c7351a4e1afeccb85d77f1c41c84b1cb12e94cb3f62f69974576c51a2`.

## Replay

Run from the repository root in PowerShell with locked Python 3.12.14 and
zlib 1.3.2. The runner blocks sockets and verifies all 40 candidate case
records and the score byte for byte.

```powershell
$replay = Join-Path build ('statement-selection-replay-' + [guid]::NewGuid())
& .venv/Scripts/python.exe scripts/compare_statement_selection.py $replay --replay
if ($LASTEXITCODE -ne 0) { throw 'Statement selection replay failed.' }
```

The model-led lookup CLI accepts `--validate-primary-statement` with
`--model-statements` to exercise the candidate.
