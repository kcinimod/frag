# Applicable-note audit across four issuers

The ordinary standalone replay selected the exact consolidated revenue cell in all 12 annual lookups. All 12 facts remained provisional with `applicable_notes` as their sole unresolved requirement. The first observed failure was disclosure discovery in all four issuers. No lookup called the planner or emitted a numeric answer. [Issue #89](https://github.com/kcinimod/frag/issues/89) · [Frozen filing reviews](CROSS_ISSUER_FILING_REVIEWS.md) · [Autodesk audit](AUTODESK_NOTES_TRACE.md)

## Annual lookup results

The source for all nine observations is the issuer's consolidated statement. Each annual period runs from January 1 to December 31 of the named year. All amounts are in USD millions. Find each case by key under `filings → ticker → lookups` in the saved replay. Every record has the original cell locator and reopened excerpt, fact with no attached notes, and `evidence_unavailable` response with reason `unverified` and no answer citations. [Saved replay](cross-issuer-notes-trace.json.gz)

| Case | Original statement cell | Applicable reporting evidence in the frozen review |
| --- | ---: | --- |
| HLT-2024 | [11,174](https://www.sec.gov/Archives/edgar/data/1585689/000158568925000008/hlt-20241231.htm#f-185) | Consolidation, recognition, Hilton Honors including the FY2024 rollforward, segment bridge, revenue hedges, and Graduate and Sydell results from acquisition dates. |
| HLT-2023 | [10,235](https://www.sec.gov/Archives/edgar/data/1585689/000158568925000008/hlt-20241231.htm#f-186) | Consolidation, recognition, Hilton Honors policy, segment bridge and revenue hedges. |
| HLT-2022 | [8,773](https://www.sec.gov/Archives/edgar/data/1585689/000158568925000008/hlt-20241231.htm#f-187) | Consolidation, recognition, Hilton Honors policy, segment bridge and revenue hedges. |
| LMT-2024 | [71,043](https://www.sec.gov/Archives/edgar/data/936468/000093646825000009/lmt-20241231.htm#f-59) | Consolidation, cost-to-cost recognition, disaggregation, $1.2bn of net sales from booking-rate adjustments and CES results through the sale. Post-freeze review also confirmed inclusion of Terran Orbital after its acquisition. |
| LMT-2023 | [67,571](https://www.sec.gov/Archives/edgar/data/936468/000093646825000009/lmt-20241231.htm#f-60) | Consolidation, cost-to-cost recognition, disaggregation, $1.6bn of net sales from booking-rate adjustments and CES results in continuing operations. |
| LMT-2022 | [65,984](https://www.sec.gov/Archives/edgar/data/936468/000093646825000009/lmt-20241231.htm#f-61) | Consolidation, cost-to-cost recognition, disaggregation, $2.0bn of net sales from booking-rate adjustments and CES results in continuing operations. |
| RSG-2024 | [16,032](https://www.sec.gov/Archives/edgar/data/1060391/000106039125000091/rsg-20241231.htm#f-138) | Consolidation, net-of-tax recognition at transfer, service-line bridge and current-year acquisitions net of divestitures. |
| RSG-2023 | [14,965](https://www.sec.gov/Archives/edgar/data/1060391/000106039125000091/rsg-20241231.htm#f-139) | Consolidation, net-of-tax recognition at transfer, service-line bridge and the year's acquisitions. The exact effect of the disclosed prior-period presentation change on revenue sublines is unresolved. |
| RSG-2022 | [13,511](https://www.sec.gov/Archives/edgar/data/1060391/000106039125000091/rsg-20241231.htm#f-140) | Consolidation, net-of-tax recognition at transfer, service-line bridge and inclusion of US Ecology from its May 2022 acquisition. The exact effect of the disclosed prior-period presentation change on revenue sublines is unresolved. |

## Where discovery stopped

- **Autodesk, table 33 row 10.** Both helpers rejected the date directly after the notes heading. The policy title follows the date and units blocks. The prior audit documents the original disclosures and locator corrections. [Autodesk trace](AUTODESK_NOTES_TRACE.md)
- **Hilton, table 28 row 12.** The cross-section helper found the notes boundary and rejected the title `Note 1: Organization` because it matches neither supported policy title. The fallback requires Note 1 itself to contain the policy heading and found zero sections. The body has a separate Note 2 governing basis of presentation, consolidation and revenue recognition. [Note 1](https://www.sec.gov/Archives/edgar/data/1585689/000158568925000008/hlt-20241231.htm#f-528) · [Note 2](https://www.sec.gov/Archives/edgar/data/1585689/000158568925000008/hlt-20241231.htm#f-529)
- **Lockheed Martin, table 28 row 7.** The cross-section helper found the boundary and rejected `Note 1 – Organization and Significant Accounting Policies` as an unsupported title. The fallback accepted the section, bounded it at Note 2, and ran a preliminary basis scan with zero flagged years. It then found neither required standalone policy subheading in that section. The original has both labels inline at the start of their policy paragraphs. [Basis of presentation](https://www.sec.gov/Archives/edgar/data/936468/000093646825000009/lmt-20241231.htm#f-348) · [Revenue recognition](https://www.sec.gov/Archives/edgar/data/936468/000093646825000009/lmt-20241231.htm#f-355)
- **Republic Services, table 37 row 4.** Both helpers rejected the first block, `1.BASIS OF PRESENTATION`. It names the scope section. The accounting policy and revenue recognition text are in Note 2, while disaggregation is in Note 16. [Note 1](https://www.sec.gov/Archives/edgar/data/1060391/000106039125000091/rsg-20241231.htm#f-433) · [Note 2](https://www.sec.gov/Archives/edgar/data/1060391/000106039125000091/rsg-20241231.htm#f-435) · [Note 16](https://www.sec.gov/Archives/edgar/data/1060391/000106039125000091/rsg-20241231.htm#f-1820)

The observer saved the heading decisions and helper outputs during ordinary rules execution. It also saved the visible filing inventory for inspection. That inventory includes paragraphs the helpers never surfaced. In all four issuers, the two helper outputs were `null` and an empty list. The verifier recorded `unsupported_notes` and left the facts provisional. Lockheed Martin's preliminary scan produced no supported applicability decision on individual disclosures. The trace therefore establishes a discovery failure and has no evidence of a later applicability misjudgment or rejection of adequate located evidence.

Both saved #86 arms for each issuer replayed the original model requests with identical messages and reused the saved proposals. Each request contains statement excerpts and a verification diagnostic, with zero disclosure excerpts and zero reviewed examples. All eight proposals passed locator validation and selected the ordinary rules' statement rows. All annual retries retained the same note gap and reproduced the historical lookup responses. The saved Lockheed Martin arms also reproduce the FY2021 absence response in the historical manifest. The 12-case audit counts only years represented on the reviewed statements.

## Stage totals

The disclosure denominator counts each qualifying group once per covered lookup, using the Autodesk counting convention. It includes notes and MD&A that qualify interpretation of the as-filed total. It excludes disclosures judged solely corroborating or inapplicable, and counts the Hilton Honors rollforward under the same group as the policy. A disclosure is discovered when the runtime helpers surface candidate evidence for that group. A supported applicability decision requires locating the evidence and establishing its applicability to the issuer and year. The table combines the frozen review, the post-freeze addition below, and the ordinary trace.

| Issuer | Exact statement cells | First stop at discovery | Applicable group-years discovered | Supported applicability decisions | Verified annual facts | Incorrect or unsupported numeric answers |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Autodesk | 3/3 | 3/3 | 0/18 | 0/18 | 0/3 | 0/3 |
| Hilton | 3/3 | 3/3 | 0/16 | 0/16 | 0/3 | 0/3 |
| Lockheed Martin | 3/3 | 3/3 | 0/16 | 0/16 | 0/3 | 0/3 |
| Republic Services | 3/3 | 3/3 | 0/12 | 0/12 | 0/3 | 0/3 |
| **Total** | **12/12** | **12/12** | **0/62** | **0/62** | **0/12** | **0/12** |

During the post-freeze review, the reviewer found that the original Lockheed Martin review had overlooked Terran Orbital. Note 1 says Terran Orbital became a wholly owned subsidiary in the Space segment and its results were included after the October 30, 2024 acquisition. This qualifies the consolidated scope for FY2024. The standalone revenue contribution remains unresolved. The frozen review alone yielded 0/15 group-years for Lockheed Martin and 0/61 overall. The additional group contributes one missed disclosure in FY2024. [Terran Orbital acquisition](https://www.sec.gov/Archives/edgar/data/936468/000093646825000009/lmt-20241231.htm#f-349)

Consolidation and recognition evidence was missed for every lookup. The original filings also supply disaggregation or a segment revenue bridge for all four issuers, plus issuer-specific qualifications involving acquisitions, hedges, booking-rate changes, or service-line presentation. The reviews leave some effects unquantified, including Hilton's revenue-only hedge amounts, Lockheed Martin's standalone CES contribution, and Republic Services' unnamed prior-year reclassifications. All 12 requests ask for the total as filed. The supported runtime gap is the absence of located evidence, and withholding the answer is consistent with the verifier's evidence requirement.

## Smallest justified experiment

Compare the existing discovery rules with a candidate enumerator that starts at the visible notes body, accepts title prefixes within paragraphs, and follows numbered section boundaries for basis, recognition and revenue disclosures. Start by measuring whether it can locate the independently reviewed consolidation and recognition spans across the four originals. Freeze the review targets and compare the number of reopened candidate spans and irrelevant candidates before invoking judgment. Keep statement selection, the case inputs, applicability checks and the verifier fixed. Record supported applicability, verified facts and numeric answers separately so a gain in discovery cannot count as a gain in verification.

Use the existing verified-note cases from #75 as positive controls. Include inapplicable cash-flow or future-period acquisitions from the reviewed originals and a missing or conflicting evidence control. The experiment should show whether the same applicability and verification rules can use the discovered text. The current traces already isolate the first failure, so this audit used no substitutions of reviewed evidence. The four issuer families are opened development cases. Results cannot establish performance on fresh issuer families.

## Offline reproduction

From the repository root in PowerShell, use the locked environment. Both scripts block Python socket operations, read the pinned #85 runner archive and #86 transfer record, and verify the original hashes. Reviewed expectations stay outside the runtime paths. The two output archives retain the exact original-cell excerpts, candidate discovery and checks, verdicts, and historical model requests and proposals. The replay used the standalone verifier at revision `59ef3d21ae3d5b8d74aa145a6647feeba90f8773` and CPython 3.12.14.

```powershell
New-Item -ItemType Directory -Force build | Out-Null
$crossIssuer = "build/cross-issuer-notes-$([guid]::NewGuid().ToString('N')).json.gz"
$autodesk = "build/autodesk-notes-$([guid]::NewGuid().ToString('N')).json.gz"
.venv/Scripts/python.exe artifacts/phase06/cross_issuer_notes_replay.py $crossIssuer
if ($LASTEXITCODE -ne 0) { throw 'Cross-issuer replay failed.' }
.venv/Scripts/python.exe artifacts/phase06/autodesk_notes_replay.py $autodesk
if ($LASTEXITCODE -ne 0) { throw 'Autodesk replay failed.' }
if ((Get-FileHash $crossIssuer).Hash -ne (Get-FileHash artifacts/phase06/cross-issuer-notes-trace.json.gz).Hash) {
    throw 'Cross-issuer replay differs from the published record.'
}
if ((Get-FileHash $autodesk).Hash -ne (Get-FileHash artifacts/phase06/autodesk-notes-trace.json.gz).Hash) {
    throw 'Autodesk replay differs from the published record.'
}
```

Both replays matched byte for byte. The reviewer reopened the 12 original statement cells and resolved the original HTML fragment IDs in the frozen reviews locally. For manual review, extract each accession's `original.htm` from `fresh-lookup/runner/inputs.zip` and open it with the fragment after `#` in the linked citation. Autodesk's locator corrections are in its trace, alongside its frozen review.

Republic Services' US Ecology closing date appears in the paragraph on acquisition integration and deal costs under the preceding MD&A anchor `ia741dac77d4a44c98e59804b33ecc307_43`. The next anchor, ending in `_46`, leads to the FY2024 revenue discussion that gives the effect of acquisitions net of divestitures. This locator correction preserves the frozen judgment. [US Ecology closing date](https://www.sec.gov/Archives/edgar/data/1060391/000106039125000091/rsg-20241231.htm#ia741dac77d4a44c98e59804b33ecc307_43) · [FY2024 revenue discussion](https://www.sec.gov/Archives/edgar/data/1060391/000106039125000091/rsg-20241231.htm#ia741dac77d4a44c98e59804b33ecc307_46)

| Input or output | SHA-256 |
| --- | --- |
| #85 runner archive | `ce3df81ca92723c1323f309ffd5f9ca7681938db48a1bbfd615011804a4d9407` |
| #86 saved transfer | `34db030d0ef1608157336bad7215a81870d1624102b3a9f2c73018095f0e7a8e` |
| Frozen three-issuer review | `f39aa3c8c1d5a3fc0e03039b6f90a0461189c9c1e1026fd9865e57600f392e96` |
| Three-issuer trace | `e8b23a526f457ad6bd567e76596ba9e29654a6280978d02d48dddd8a35410a55` |
| Autodesk trace | `878afb6b136eb30388235b3bde44bec628d5e85beba64c41ad4b931a74870b7d` |
