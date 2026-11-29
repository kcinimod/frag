# Expanded revenue extraction cohorts

Issue #65 preserves 12 development and 12 held-out domestic 10-Ks. Each
filing has three reviewed observations. The held-out set adds four lookup
questions for years outside the statement period inventory, one per issuer.
No extractor or application run was used to select sources or establish
references.

| Priority layout | Development issuers | Held-out issuers |
| --- | ---: | ---: |
| Compact statement heading | 3 | 2 |
| Multi-block statement heading | 9 | 10 |
| Separate units block | 4 | 7 |
| Units integrated into the heading or fiscal table | 8 | 5 |
| Fiscal header split across rows | 9 | 8 |
| Calendar-year periods | 5 | 4 |
| 52/53-week periods | 7 | 8 |
| At least one 53-week observation | 6 | 5 |

Compact headings fit in one statement block. Multi-block presentations
use separate blocks to establish the statement and issuer. Split headers
spread a common date, year, or fiscal-year heading over multiple rows.
Periods are counted from the accession-specific start and end dates.
The development review lists the pattern tags for each original.

Selection followed the prespecified orders with no issuer replacements.
The receipt records the local preparation timestamp and the protocol and
selection-plan hashes captured before downloads.
The currently mapped ExxonMobil ticker points to a later holding company.
The development set uses the predecessor that filed the 2025 10-K and
checks both registrants as one family. The audit found zero overlaps in
issuer family, CIK, accession, and original hash against 44 earlier SEC
originals across 39 CIKs and between the new cohorts. The inventory cites
the source manifests, including the five earlier SEC runner reserves.
[Selection protocol](EXPANDED_EXTRACTION_PROTOCOL.md) ·
[Prior inventory](expanded-extraction/prior-inventory.json)

The same reviewer examined the original filing HTML in offline Chrome.
The review records the displayed statement heading, units, row label,
fiscal headers, fiscal-year mapping, physical cells, inline IDs, and
original byte offsets. All 72 reviewed amounts and reporting intervals
agree with SEC Company Facts for their accession. Reported aggregates
that include other income carry a scope note in the review. The filings
and their accessions remain linked in the development manifest.
[Development inputs](expanded-extraction/development-inputs.zip) ·
[Development references](expanded-extraction/development-review.json)

## Verify the custody receipt

The held-out runner archive contains originals, SEC submission metadata,
and questions. The scorer archive contains the expected outcomes, evidence
locators, SEC Company Facts snapshots, and the private selection order.
Both archives reside outside the checkout in separate custody folders and
remain withheld through the candidate freeze. Custody is local and
procedural under the current account.

From the repository root, run the verifier in scorer custody. It needs
Python and the two local archives. It reads only local files.

```powershell
.venv/Scripts/python.exe artifacts/phase06/verify_expanded_extraction.py ../FRAG-SEC-Holdout-65
```

The command checks the four disjointness identifiers, statement headings,
fiscal headers, row labels, physical value cells, inline periods, Company
Facts matches, case inventories, and both archive hashes against the receipt.
Its success summary reports aggregate counts.
[Receipt](expanded-extraction/receipt.json)
