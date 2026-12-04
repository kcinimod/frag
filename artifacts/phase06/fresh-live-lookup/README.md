# Sealed fresh live revenue lookup cohort

Issue #103 sealed 12 domestic 10-K originals and 40 annual revenue
questions. The independent reference has 36 present-period observations
and four confirmed absences, each backed by a complete statement period
inventory. The first 12 issuers in the prespecified order met the
eligibility rules and the reserves were unused.
[Frozen protocol](../FRESH_LIVE_LOOKUP_PROTOCOL.md) ·
[Selection order](order.json)

The [receipt](receipt.json) records both archive hashes and six historical
inventory comparisons. Every comparison found zero issuer-family, CIK,
accession, and original SHA-256 overlaps. Counts are per inventory and
some inventories include the same historical original. A separate
comparison found zero ticker or source-hash overlaps with the four
#102 qualification originals.

The cohort spans four calendar-year, six fixed noncalendar, and two
52/53-week reporters. The reference requires 115 disclosure group-years
across revenue recognition, consolidation, disaggregation, acquisitions,
held-for-sale treatment, and gross-versus-net presentation. The
review records two unresolved judgments about the line items affected
by comparative reclassifications. The reference uses the displayed
consolidated totals for those periods.

## Review and custody

The preparer reviewed the original audited tables and applicable
disclosures independently of FRAG and checked the displayed amounts
and durations against accession-specific SEC Company Facts. The
scorer archive preserves the reviewed cell and header coordinates and
half-open byte ranges in the original HTML. Its disclosure ranges
include linked Inline XBRL continuations so split paragraphs and
section headings reopen together. Where a 52-week reporter uses
month-end presentation dates, the review records the disclosed actual
week-end dates alongside the presented intervals.

The two archives are held in local, Git-ignored custody under this
directory. The runner archive contains 12 original HTML byte streams,
12 SEC submissions responses, and a manifest of source metadata and
questions. The scorer archive contains the independent review,
eligibility decisions, and Company Facts. The published receipt
contains the seals and aggregate audit. The custody directory uses
the same account-level procedural separation as #85.

Issue #104 pinned both arms, model configuration, scorer, and acceptance
criteria and rechecked the development inventory before releasing the
runner archive. The scorer archive stayed in separate custody.
[Paired measurement and replay](measurement/README.md)

## Offline verification

From the repository root in Windows PowerShell, use the locked Python
environment and the local custody directory:

```powershell
$custody = 'artifacts/phase06/fresh-live-lookup/custody'
.venv/Scripts/python.exe artifacts/phase06/prepare_fresh_live_lookup.py verify $custody
if ($LASTEXITCODE -ne 0) { throw 'The sealed cohort did not verify.' }
```

The command blocks sockets, checks both ZIP hashes against the
committed receipt, enforces the runner entry allowlist, reopens the
reference from the preserved originals and Company Facts, and
recomputes the disjointness and coverage audit.

## Custodian rebuild

The original collection command uses the frozen issuer order and caches
the SEC responses. Set `$env:FRAG_SEC_USER_AGENT` to the custodian's
organization and monitored email address before downloading. The
independent review decisions are available as `selection.json` in
the scorer archive. Keep a local copy under scorer custody when
rebuilding. It records the accepted registrants, original table, row
and cell positions, checked amounts, the disclosure and heading
anchors, and the exclusion log.

```powershell
$downloads = 'build/issue103-custody/downloads'
$selection = 'build/issue103-custody/selection.json'
$rebuilt = "build/issue103-custody/reseal-$([guid]::NewGuid().ToString('N'))"
$receipt = Get-Content artifacts/phase06/fresh-live-lookup/receipt.json -Raw | ConvertFrom-Json
.venv/Scripts/python.exe artifacts/phase06/fetch_fresh_live_lookup.py $downloads --user-agent $env:FRAG_SEC_USER_AGENT --include-reserves
if ($LASTEXITCODE -ne 0) { throw 'SEC collection failed.' }
.venv/Scripts/python.exe artifacts/phase06/prepare_fresh_live_lookup.py seal $downloads $selection $rebuilt --selection-revision $receipt.selection_revision
if ($LASTEXITCODE -ne 0) { throw 'Cohort sealing failed.' }
.venv/Scripts/python.exe artifacts/phase06/prepare_fresh_live_lookup.py verify $rebuilt
if ($LASTEXITCODE -ne 0) { throw 'The rebuilt cohort differs from the published seals.' }
```

Use the preserved downloads for a byte-for-byte rebuild. SEC
submissions and Company Facts are live records and may gain new entries.
