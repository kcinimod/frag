# Expanded applicable-note discovery on four opened filings

Expanded retrieval finds all 62 reviewed disclosure group-years across the
12 opened lookups. The original offline candidate found 24 group-years by
shortlisting consolidation and recognition. The second retrieval pass adds
the remaining 38 from prose, financial tables, and related MD&A. It uses
the same pinned originals, questions, and review denominator.
[Original experiment and verification results](APPLICABLE_NOTE_EXPERIMENT.md)
[Frozen reviews and locator corrections](CROSS_ISSUER_NOTES_AUDIT.md)

| Issuer | Ordinary | Core policy discovery | Expanded discovery | Verified annual facts from fixed checks |
| --- | ---: | ---: | ---: | ---: |
| Autodesk | 0/18 | 6/18 | 18/18 | 0/3 |
| Hilton | 0/16 | 6/16 | 16/16 | 0/3 |
| Lockheed Martin | 0/16 | 6/16 | 16/16 | 0/3 |
| Republic Services | 0/12 | 6/12 | 12/12 | 0/3 |
| **Total** | **0/62** | **24/62** | **62/62** | **0/12** |

The retrieval rules use visible passage text and table row labels with nearby
captions. Issuer, fiscal year, and original coordinates enter only the scorer.
It awards coverage when all expected locations for the group and year appear
in the shortlist. Hilton's FY2024 acquisition group requires two separate
passages, and its FY2024 loyalty group requires the policy, contract-liability
rollforward, and both attribution footnotes. The Lockheed Martin score for
each year requires that year's detailed sales table, the segment totals, and
the intersegment table. Autodesk's transaction-model group requires the
rollout chronology and the paragraph on revenue and incentive presentation.
Republic Services' FY2023 and FY2024 acquisition scores require the note's
statement about materiality and omission of pro forma results.
The saved record includes full HTML spans, original coordinates, and per-case
matches.

The ancillary pass returned 32 distinct candidates, of which 28 match the
reviewed locations. The additional results are two Autodesk descriptions of
the direct sales model and two Lockheed Martin MD&A disclosures for Terran
Orbital and segment revenue. The pass excluded the Autodesk cash-flow
reclassification paragraph and the Republic Services 2025 acquisition
paragraph. Those controls have original locators in the saved record.

## What remains open

The added spans are diagnostic output. The existing policy checks and
lookup execution still run the original candidate path and accept zero of
the 12 facts. There are zero numeric answers. The fiscal years in the coverage
score come from the independent review. This experiment leaves automated
period applicability and verification of the added passages open. The rules
were developed and evaluated on the same four opened filings. A separate
fresh cohort is needed to measure generalization.

## Offline replay in PowerShell

From the repository root with the locked environment and CPython 3.12.14:

```powershell
New-Item -ItemType Directory -Force build | Out-Null
$expanded = "build/expanded-note-discovery-$([guid]::NewGuid().ToString('N')).json.gz"
.venv/Scripts/python.exe artifacts/phase06/expanded_note_discovery.py $expanded
if ($LASTEXITCODE -ne 0) { throw 'Expanded disclosure replay failed.' }
if ((Get-FileHash $expanded).Hash -ne (Get-FileHash artifacts/phase06/expanded-note-discovery.json.gz).Hash) {
    throw 'Expanded disclosure replay differs from the saved record.'
}
```

The script blocks Python socket operations and reuses the pinned baseline
and original hash checks from the first experiment. The output SHA-256 is
`9df7326b51abf3fbb312a83a52726b7be617860d1b99ba5bce430bad0426472c`.
[Saved expanded replay](expanded-note-discovery.json.gz)
