# Fresh annual revenue cohort custody

Issue [#180](https://github.com/kcinimod/frag/issues/180) prepared and sealed 12 issuer families, 36 present-period questions, and four absence controls. The [selection receipt](selection-receipt.json) pins the primary and reserve order before any original filing retrieval. The [custody receipt](custody-receipt.json) pins both archive hashes and the aggregate audit. The order, accepted source manifest, excluded registrants with reasons, and individual reference decisions stay in local custody.

The audit found zero issuer-family, CIK, accession, or original-byte digest overlaps across 14 historical and development inventory groups. It includes the opened #124 inputs reused through #169 and the additional preserved #162 original. Six registrants in the pinned order were excluded. One original had a 52-week policy and an Inline XBRL start date one day later than the start implied by the actual consecutive closes. The selection uses the next eligible issuers from the pinned reserves.

Independent desk review used original statement cells, column geometry, inline contexts, USD unit and monetary-caption evidence, issuer metadata, and accession-specific Company Facts. The scorer archive includes the complete original statement period inventories and fiscal-calendar evidence for all four absence controls. The reviewed applicable disclosures cover 115 group-years, including consolidated scope, recognition, disaggregation, acquisition timing, gross presentation and the treatment of disposed operations. Notes evaluated as immaterial or unrelated to the reported consolidated revenue line remain in the independent review.

The preparation and verification commands open the two archives in scorer custody to recheck the original cells, locators, case order, and disjointness audit. The lookup process receives only the runner archive after the evaluation freeze is accepted.

## Verify and rebuild on Windows

Run in the `build/issue-180` worktree with the preserved local preparation inputs and the locked `disclosure-review` environment. Both commands block sockets and print aggregate results. The rebuild reproduced the runner archive, scorer archive, and private custody receipt byte for byte.

```powershell
$env:PYTHONPATH = 'src;artifacts/phase06'
$custody = 'build/holdout-custody/sealed'
$verify = 'build/holdout-custody/scorer/preparation/seal_selected.py'
$revision = '2bdcc903a810e878a91e29ea9b0c28e3a66e11b0'
& .venv/Scripts/python.exe -B $verify verify $custody --selection-revision $revision
if ($LASTEXITCODE -ne 0) { throw 'Custody verification failed.' }

$rebuilt = Join-Path build/holdout-custody ('rebuilt-' + [guid]::NewGuid())
& .venv/Scripts/python.exe -B $verify seal $rebuilt --selection-revision $revision
if ($LASTEXITCODE -ne 0) { throw 'Custody rebuild failed.' }
foreach ($file in 'runner/inputs.zip', 'scorer/expected.zip', 'receipt.json') {
    if ((Get-FileHash "$custody/$file").Hash -ne (Get-FileHash "$rebuilt/$file").Hash) {
        throw 'Rebuilt custody seal differs.'
    }
}
```
