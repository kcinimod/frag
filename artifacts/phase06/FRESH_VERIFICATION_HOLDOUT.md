# Fresh revenue verification holdout

Issue #77 missed the #64 checkpoint. Both revisions matched every reviewed
annual observation for **4 of 12** fresh issuer families. The candidate
grounded **0 of 4** absent-period controls and returned **zero incorrect
numeric answers**. The checkpoint required at least 11 complete issuers,
four grounded controls, and zero incorrect numeric answers. Browser and CLI
integration remains deferred.

| Measure | #68 candidate baseline | #76 candidate |
| --- | ---: | ---: |
| Reviewed consolidated statements and rows selected | 9/12 | 9/12 |
| Exact annual mappings | 12/36 | 12/36 |
| Issuers with every mapping exact | 4/12 | 4/12 |
| Verified standalone facts | 0/36 | 0/36 |
| Verified filing workflow facts | 0/36 | 0/36 |
| Supported lookup answers in either path | 0/36 per path | 0/36 per path |
| Grounded absent-period controls in either path | 0/4 per path | 0/4 per path |
| Incorrect or unsupported numeric answers | 0/40 per path | 0/40 per path |

Each revision returned 40 evidence gaps per path. The four controls asked
about FY2021 for American Eagle, Abercrombie & Fitch, and Buckle, and FY2022
for Urban Outfitters. Abercrombie & Fitch stopped at standalone selection.
The other three lacked a complete citable statement period inventory.
The existing filing workflow lacked that inventory on all four controls.

## Earliest standalone evidence gaps

| Issuer | Exact years per revision | Earliest candidate check for present requests |
| --- | --- | --- |
| American Eagle Outfitters | 0/3 | Fiscal headers. The shared year-end and fiscal label checks rejected the split date rows. |
| Abercrombie & Fitch | 0/3 | Statement and row selection. The audited statement has a combined operations and comprehensive income heading. |
| Urban Outfitters | 0/3 | Annual mapping. The inspector reported an unsupported currency or scale declaration and failed to establish fiscal focus. |
| Buckle | 3/3 | Fiscal calendar verification. The candidate passed the statement-issuer check that stopped the baseline. |
| Pfizer | 3/3 | Statement issuer verification. Fiscal-calendar and applicable-note requirements also remained open. |
| Merck | 0/3 | Statement and row selection. The reviewed statement uses the single-word row label “Sales.” |
| Broadcom | 3/3 | Fiscal calendar verification. The candidate passed the statement-issuer check that stopped the baseline. |
| Meta Platforms | 3/3 | Applicable-note verification. |
| ServiceNow | 0/3 | Statement and row selection. The audited revenue row appears in the consolidated statement of comprehensive income. |
| Intuit | 0/3 | Fiscal header and label checks. |
| Booking Holdings | 0/3 | Original currency and monetary scale checks. |
| Yum! Brands | 0/3 | Fiscal header and label checks. |

## Diagnostic review of the recorded gaps

The frozen score groups some failures by the missing output. The preserved
diagnostics establish the first recorded check for those cases. Both
revisions had the same filing workflow diagnostics.

| Filing workflow check | Issuers | Present requests | Absent-period controls |
| --- | --- | ---: | ---: |
| Source identity at the Microsoft cover fallback | Abercrombie & Fitch, Buckle, Intuit, Merck, Pfizer, ServiceNow, Yum! Brands | 21 | 2 |
| Unique consolidated revenue row | American Eagle Outfitters, Broadcom | 6 | 1 |
| Original currency or amount scale | Booking Holdings, Urban Outfitters | 6 | 1 |
| Applicable notes | Meta Platforms | 3 | 0 |

| Standalone absent-period control | Baseline first recorded check | Candidate first recorded check |
| --- | --- | --- |
| American Eagle Outfitters FY2021 | Shared fiscal year-end and label mapping | Shared fiscal year-end and label mapping |
| Abercrombie & Fitch FY2021 | Statement and row selection | Statement and row selection |
| Urban Outfitters FY2022 | Visible currency or scale, followed by unresolved fiscal focus in the fallback | Visible currency or scale, followed by unresolved fiscal focus in the fallback |
| Buckle FY2021 | Citable statement period inventory unavailable | Citable statement period inventory unavailable |

The score retains each reviewed observation, exact-match decision, and
lookup outcome. The compressed run retains the full extraction, inspection,
answer, diagnostic, and citation-reopening payloads.
[Per-case score](fresh-verification/score.json) ·
[Complete run](fresh-verification/run.json.gz)

## Freeze and replay

The cohort used the first eligible 2025 10-K for each of the 12 preordered
families. All 12 primary choices qualified. The independent review associated
visible statement rows, fiscal headers, and cell positions with inline
reporting periods, and corroborated all 36 amounts and dates against SEC
Company Facts. The disjointness audit found zero family, CIK, accession or
original hash overlaps with the 44 earlier originals, 12 #65 development
originals, and 12 #65 held-out originals.
[Protocol](FRESH_VERIFICATION_PROTOCOL.md) ·
[Frozen cohort, sources, and questions](fresh-verification/freeze.json)

The evaluator was committed in `f86e5b8` and the freeze in `48c1a06`
before either runner received the originals. Both pinned revisions ran
in separate socket-blocked processes on identical inputs. The scorer
received the independent references separately. The fixed lookup-plan
adapter exercised the existing answer and citation interfaces offline.
The second comparison reproduced the complete run and score byte for byte.
[Runner inputs](fresh-verification/runner/inputs.zip) ·
[Scorer references](fresh-verification/scorer/expected.zip)

Run from the repository root in Windows PowerShell with Python 3.12.14
and Git history containing the two frozen commits.

```powershell
$evaluator = 'artifacts/phase06/fresh_verification_holdout.py'
$published = 'artifacts/phase06/fresh-verification'
New-Item -ItemType Directory -Force build | Out-Null
$replay = "build/issue77-replay-$([guid]::NewGuid().ToString('N'))"
.venv/Scripts/python.exe $evaluator run $published "$published/freeze.json" $replay
if ($LASTEXITCODE -ne 0) { throw 'Holdout replay failed.' }
foreach ($name in 'run.json.gz', 'score.json') {
    if ((Get-FileHash "$replay/$name").Hash -ne (Get-FileHash "$published/$name").Hash) {
        throw "Holdout replay differs for $name."
    }
    Get-FileHash "$replay/$name"
}
```

| Replay artifact | SHA-256 |
| --- | --- |
| `run.json.gz` | `f0186d55fa8c7b9a1e562d60e82eb1d47c33361dcbdbdf76f8f6119fa276c970` |
| `score.json` | `20c1f641294ec99c8f6cd0fb98b2c060adb1908f0b0c3ce23d1942e02244e6bf` |
