# Sealed whole-filing scan cohort

Issue #109 sealed 12 domestic Form 10-K originals with 36 present-period
questions and four independently confirmed absent-period controls. One
primary filing rendered its entire statement with positioned HTML blocks.
The first reserve met the physical table cell requirement. The
[frozen protocol](PROTOCOL.md) and [issuer order](order.json) were committed
before collection.

The [receipt](receipt.json) records the separate archive hashes and zero
issuer-family, CIK, accession, and original SHA-256 overlaps with the
recorded development and evaluation inventories. It includes the 12
originals sealed in #103 and measured in #104, as well as the five
opened #108 originals.

The cohort includes five calendar-year, two fixed noncalendar, and
five 52/53-week reporters. Two statements use full dates in the fiscal
headers, and five put the governing monetary caption inside the table.
The scorer reference requires 132 disclosure group-years, including
discontinued operations, acquisitions, a divestiture, held-for-sale
treatment, and hedging.

The custodian reviewed the primary audited statement and applicable
notes independently of either arm. The scorer archive preserves physical
cell and fiscal-header coordinates, original byte spans and hashes, USD
and scale evidence, fiscal intervals corroborated by accession-specific
SEC Company Facts, consolidated scope, disclosure applicability by year,
and the complete statement period inventories for the four absences.

Both archives remain in Git-ignored local custody under
`custody/sealed`. Release the runner archive only after qualification
and the freeze of both arms and the scorer. Keep the scorer archive in
scorer custody until scoring. The [#108 qualification](../whole-filing-lookup/README.md)
found a disclosure regression that prevents freezing the current scan candidate.

## Offline verification

From the repository root in Windows PowerShell, use the existing locked
Python environment and the selection freeze commit in local Git history.
The command requires the local #109 custody archives and the original
sealed #103 archives under `../fresh-live-lookup/custody` relative to
this folder.

```powershell
$custody = 'artifacts/phase06/whole-filing-cohort/custody'
$verifier = 'artifacts/phase06/prepare_fresh_live_lookup.py'
.venv/Scripts/python.exe $verifier --whole-filing verify "$custody/sealed"
if ($LASTEXITCODE -ne 0) { throw 'The whole-filing cohort did not verify.' }
```

Verification blocks Python sockets, checks the seals and archive member
allowlists, confirms the protocol and order match the selection freeze
commit, reopens reviewed original evidence and period inventories, and
recomputes the historical comparisons and coverage totals. It checks #103's
archive seals against #104's freeze and published original list, and ties
the #108 ledgers to the identities of their original filings.

## Custodian rebuild

Use the retained SEC downloads for a byte-for-byte rebuild. Load
`selection.json` from scorer custody. SEC live metadata can change after
collection.

```powershell
$custody = 'artifacts/phase06/whole-filing-cohort/custody'
$verifier = 'artifacts/phase06/prepare_fresh_live_lookup.py'
$receipt = Get-Content artifacts/phase06/whole-filing-cohort/receipt.json -Raw | ConvertFrom-Json
$rebuilt = "$custody/rebuild-$([guid]::NewGuid().ToString('N'))"
.venv/Scripts/python.exe $verifier --whole-filing seal "$custody/downloads" "$custody/selection.json" $rebuilt --selection-revision $receipt.selection_revision
if ($LASTEXITCODE -ne 0) { throw 'Cohort sealing failed.' }
.venv/Scripts/python.exe $verifier --whole-filing verify $rebuilt
if ($LASTEXITCODE -ne 0) { throw 'The rebuilt archives differ from the published seals.' }
```
