# Expanded revenue extraction baseline

Issue #66 replays 12 development filings and four #61 regressions at
`3f02b8d72f9c141f5cfdd5d063712777dbdf0066`, the #65 preparation base.
Its production source is identical to the #61 revised extractor at
`c2787f8663a2d0b1bcafedb46c1d2bbda1cfad92`.

| Cohort | Reviewed rows selected | Exact observations | Issuers with every observation exact | Verified observations |
| --- | ---: | ---: | ---: | ---: |
| Development | 7/12 | 9/36 | 3/12 | 0/36 |
| #61 regressions | 1/4 | 0/12 | 0/4 | 0/12 |
| Total | 8/16 | 9/48 | 3/16 | 0/48 |

An exact match requires the reviewed fiscal year, start and end dates,
original value-cell byte offset, raw and normalized amounts, scale,
currency, and consolidated scope. Qualcomm, AMD, and Honeywell supplied
all nine exact observations. Each remains provisional.

## First stops and downstream replay

The first stop comes from the ordinary selector and inspector. A failure
to select the reviewed row is assigned to statement recognition or row
recognition using the selector's original heading and candidate checks.
The diagnostic run then calls the same inspector with the reviewed
table, row, and an original heading anchor if the selector could not
resolve it. It leaves the fiscal headers, units, issuer and notes for
the existing code to resolve. The ordinary and diagnostic runs both
returned the same nine exact observations.

| Filing | First stop | Result with reviewed table and row |
| --- | --- | --- |
| Lowe's | Period mapping | Could not resolve one row of fiscal-year labels |
| TJX | Statement recognition | Could not resolve a shared fiscal year-end |
| Ross Stores | Period mapping | Could not resolve a shared fiscal year-end |
| Williams-Sonoma | Period mapping | Could not resolve a shared fiscal year-end |
| Starbucks | Row recognition | Could not resolve one row of fiscal-year labels |
| Texas Instruments | Period mapping | Could not resolve a shared fiscal year-end |
| Qualcomm | Verification | Three exact, inline checks pass, applicable notes, calendar, and issuer still unresolved |
| AMD | Verification | Three exact, inline checks pass, applicable notes, calendar, and issuer still unresolved |
| Exxon Mobil | Row recognition | Could not resolve a shared fiscal year-end |
| Caterpillar | Statement recognition | Could not resolve a shared fiscal year-end. Row rules also fail to establish the total |
| Union Pacific | Statement recognition | Could not resolve a shared fiscal year-end |
| Honeywell | Verification | Three exact, inline checks pass, applicable notes still unresolved |
| Dollar General | Period mapping | Could not establish the fiscal calendar |
| Johnson & Johnson | Statement recognition | Could not resolve a shared fiscal year-end |
| Best Buy | Statement recognition | Could not resolve a shared fiscal year-end |
| Macy's | Statement recognition | Could not resolve a shared fiscal year-end |

The generic shared fiscal year-end diagnostic covers three observed
header patterns. The ranking counts each pattern and verification gap
once per issuer. Issuers can appear in multiple rows.

| Recurring cause | Issuers |
| --- | ---: |
| Statement headings missed by recognition, including multi-block headings and titles combined with units or dates | 6 |
| Fiscal Year(s) Ended with full date columns missed by header rules | 4 |
| Calendar year-end combined with title or units missed by header rules | 3 |
| Year-only columns without an explicit year-end in the table headers | 3 |
| Consolidated total missed by row rules | 3 |
| Applicable notes unresolved | 3 |
| Fiscal-year label mapping unresolved | 2 |
| Fiscal calendar unresolved during verification | 2 |
| Statement issuer unresolved during verification | 2 |

Dollar General had a distinct calendar disclosure stop during mapping.
Johnson & Johnson combines the statement title, units and note in one
block. Caterpillar embeds the title with the year-end phrase, and Macy's
puts the title and units in a separate table. The report retains the
original header text and specific diagnostics for every filing.

The existing inline verifier accepts an observation only after the
inspector supplies the statement policy and units. At that boundary the
audit supplied the reviewed original value cells, normalized amounts and
reporting dates. All **9 of 9** inline checks passed. The other **13
filings** stopped before the mapper supplied the verifier inputs. Full
verification still passed **0 of 48** observations, including those with
inline corroboration. The result records ordinary and diagnostic facts,
requirements, source locators and the stage reached for each filing.
[Per-filing replay and ranked causes](expanded-extraction/baseline-audit.json)

## Existing filing workflow

The earlier development and opened cohorts each replayed 15 saved
questions in both the cold and warm passes. For each group, all 30
answers and abstentions matched their complete saved payloads, including
12 verified lookups, 12 verified growth results, four `unavailable`
outcomes with grounded evidence, and two `evidence_unavailable` outcomes.
Every local HTTP citation matched its retained response, including the
original excerpt text and status. The earlier group matched **122**
citation responses and the opened group matched **152**. Saved planner
responses were replayed with sockets blocked.
[Earlier cases](continuation-regression-earlier-live.json.gz) ·
[Opened cases](continuation-regression-opened-live.json.gz)

## Reproduce on Windows

Run from the repository root with the project Python environment and Git
history containing the pinned revision. The replay loads the archived
production source, validates original hashes, and blocks sockets. The
output contains no run timings and should match the retained report
byte for byte.

```powershell
$out = "build/issue66-audit-$([guid]::NewGuid()).json"
New-Item -ItemType Directory -Force build | Out-Null
.venv/Scripts/python.exe artifacts/phase06/audit_expanded_extraction.py $out
if ($LASTEXITCODE -ne 0) { throw 'Extraction audit failed.' }
$baseline = 'artifacts/phase06/expanded-extraction/baseline-audit.json'
if ((Get-FileHash $out).Hash -ne (Get-FileHash $baseline).Hash) {
    throw 'Extraction audit differs from the retained baseline.'
}
```

The development archive includes the SEC submission and Company Facts
snapshots. The regression archive contains the four original HTML files
from #61, checked against its freeze. Both independent reviews and their
receipts are retained alongside the replay inputs.
[Development originals](expanded-extraction/development-inputs.zip) ·
[Development review](expanded-extraction/development-review.json) ·
[#61 originals](expanded-extraction/regression-originals.zip) ·
[#61 review](revenue-extraction-fresh/review.json)
