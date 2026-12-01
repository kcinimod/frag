# Autodesk applicable-note verification trace

All three annual lookups reached the correct original statement cells and
stopped at applicable-note discovery. FRAG kept each fact provisional and
withheld the numeric answers. The original contains disclosures that support
interpreting each reported total. The replay observed no applicability
judgment on those disclosures and provides no evidence of a downstream
rejection of adequately located notes.
[Issue #88](https://github.com/kcinimod/frag/issues/88) ·
[Frozen filing review](AUTODESK_FILING_REVIEW.md) ·
[Saved replay](autodesk-notes-trace.json.gz)

| Lookup | Original annual interval | Amount (USD millions) | Reviewed evidence and verifier outcome |
| --- | --- | ---: | --- |
| FY2025 | Feb 1, 2024 to Jan 31, 2025 | [6,131](https://www.sec.gov/Archives/edgar/data/769397/000076939725000019/adsk-20250131.htm#f-63) | Note 6 includes the year's acquisitions from their acquisition dates. Note 10 records $19m of hedge gains in net revenue. The transaction-model rollout broadened in major markets. No notes attached. Provisional, with `applicable_notes` unresolved. |
| FY2024 | Feb 1, 2023 to Jan 31, 2024 | [5,497](https://www.sec.gov/Archives/edgar/data/769397/000076939725000019/adsk-20250131.htm#f-64) | Note 6 includes the year's acquisitions from their acquisition dates. Note 10 records $57m of hedge gains in net revenue. The transaction model included Flex and most Australian subscription offerings. The cash-flow reclassification concerns contract-cost amortization. No notes attached. Provisional, with `applicable_notes` unresolved. |
| FY2023 | Feb 1, 2022 to Jan 31, 2023 | [5,005](https://www.sec.gov/Archives/edgar/data/769397/000076939725000019/adsk-20250131.htm#f-65) | Note 6 includes the year's acquisitions from their acquisition dates. Note 10 records $60m of hedge gains in net revenue. The filing describes the Flex rollout beginning across FY2023 and FY2024. The cash-flow reclassification concerns contract-cost amortization. No notes attached. Provisional, with `applicable_notes` unresolved. |

For all three years, Note 1 establishes consolidated scope and revenue
recognition timing. Note 2 connects the revenue categories to the consolidated
statement and repeats the totals. The one-segment disclosure corroborates the
issuer scope and amounts. The review leaves the standalone revenue impact of
acquisitions and the transaction-model rollout unresolved. Those effects are
outside the three as-reported lookups. Two locator corrections to the frozen
review place both prior-year acquisitions under `f-1317-2` and the investigation
paragraph under `f-1552-2`. The review judgments stand.
[Consolidation](https://www.sec.gov/Archives/edgar/data/769397/000076939725000019/adsk-20250131.htm#f-419) ·
[Recognition](https://www.sec.gov/Archives/edgar/data/769397/000076939725000019/adsk-20250131.htm#f-495) ·
[Disaggregation](https://www.sec.gov/Archives/edgar/data/769397/000076939725000019/adsk-20250131.htm#f-721) ·
[Cash-flow presentation](https://www.sec.gov/Archives/edgar/data/769397/000076939725000019/adsk-20250131.htm#f-421) ·
[FY2025 acquisitions](https://www.sec.gov/Archives/edgar/data/769397/000076939725000019/adsk-20250131.htm#f-1317-1) ·
[FY2024 and FY2023 acquisitions](https://www.sec.gov/Archives/edgar/data/769397/000076939725000019/adsk-20250131.htm#f-1317-2) ·
[Hedges](https://www.sec.gov/Archives/edgar/data/769397/000076939725000019/adsk-20250131.htm#f-1525) ·
[Transaction model](https://www.sec.gov/Archives/edgar/data/769397/000076939725000019/adsk-20250131.htm#i269c019f9c744bb896c06eb284701691_55) ·
[Investigation](https://www.sec.gov/Archives/edgar/data/769397/000076939725000019/adsk-20250131.htm#f-1552-2)

The frozen review records the original locators and summarizes the relevant
passages. These short excerpts were transcribed afterward for comparison.

| Disclosure | Original excerpt |
| --- | --- |
| Consolidation | “All intercompany accounts and transactions have been eliminated.” |
| Revenue recognition | “Revenue is recognized when control for these offerings is transferred to our customers” |
| Disaggregation | “The three categories are presented as line items on Autodesk’s Consolidated Statements of Operations.” |
| Acquisitions | “since their respective acquisition dates” (FY2025) and “from the dates of the respective acquisitions” (FY2024 and FY2023) |
| Hedges | “Amount and location of gain (loss) reclassified from accumulated other comprehensive loss into income (effective portion)” followed by the Net revenue row |
| Transaction model | “the actual transaction occurs directly between Autodesk and the customer” |
| Cash-flow change | “These reclassifications did not impact total net cash provided by operating activities.” |

## Where the evidence stopped

1. The standalone rules selected table 33, row 10. The verifier corroborated
   the annual intervals, USD millions, and consolidated amounts in the
   original inline facts. The trace reopens each statement cell and saves the
   fact's verification requirements. These diagnostic excerpts were opened
   from the provisional facts, and the actual lookup responses have empty
   citation lists.
2. Both note helpers tested the block immediately after the notes heading.
   The visible sequence starts with the notes heading, then **January 31,
   2025**, then the table units caption, then **1. Business and Summary of
   Significant Accounting Policies**. The immediate block therefore fails both
   helpers' section tests. The numbered title also differs from the headings
   those tests accept. Both helpers recorded zero matching sections. They
   returned before checking disclosure text, applicability, or year coverage.
   The saved heading checks include the original locators for the notes
   heading and the rejected date block.
   The archived inventory contains the visible disclosures and locators for
   inspection. It was collected separately from the evidence used by the
   verifier.
3. The verifier added `unsupported_notes` because neither helper supplied
   the required note evidence. Each annual fact had only `applicable_notes`
   unresolved. Each question returned `evidence_unavailable` with reason
   `unverified` before the lookup planner was called.
4. The two saved #86 repair requests contain the statement excerpt and
   verification diagnostic. The model saw zero disclosure excerpts and
   received zero reviewed examples for Autodesk in both arms. Each saved
   proposal pointed to the already selected table and row. Both locator
   validations succeeded, then the retry retained the same note gap for
   each year. The replay checks both exact requests and reuses the saved
   proposals offline.

The result is **3/3 exact original cells**, **0/18 applicable disclosure
group and year pairs discovered by the verifier**, **0/18 with a supported
runtime applicability decision**, **0/3 verified facts**, and **0/3 incorrect
or unsupported numeric answers**. The coverage denominator counts the six
reviewed groups that qualify interpretation across the three years
(consolidation, recognition, disaggregation, acquisitions, hedges, and the
transaction model). It excludes corroborating and inapplicable disclosures.
The first observed failure is discovery. A change to discovery would be
needed to measure whether later applicability and evidence checks can
handle these disclosures.

## Offline replay

Run from the repository root using the locked Python environment. The
runner reads the pinned #85 original and question manifest plus the #86
repair record. It blocks Python socket operations and does not read the
frozen review. The diagnostic observer records the current note helpers'
results and match counts during the ordinary standalone run. The trace
uses the standalone verifier from revision `eea1613c3a116ec751795a09f1b77a16c0ef2758`.

```powershell
New-Item -ItemType Directory -Force build | Out-Null
$replay = "build/autodesk-notes-$([guid]::NewGuid().ToString('N')).json.gz"
.venv/Scripts/python.exe artifacts/phase06/autodesk_notes_replay.py $replay
if ($LASTEXITCODE -ne 0) { throw 'Autodesk replay failed.' }
if ((Get-FileHash $replay).Hash -ne (Get-FileHash artifacts/phase06/autodesk-notes-trace.json.gz).Hash) {
    throw 'Autodesk replay differs from the published record.'
}
```

| Input or output | SHA-256 |
| --- | --- |
| Autodesk original, accession 0000769397-25-000019 | `8f8296f88b288b775baf5f8b312d44201ad339f401493eba726e9d5430e98de1` |
| #85 runner archive | `ce3df81ca92723c1323f309ffd5f9ca7681938db48a1bbfd615011804a4d9407` |
| #86 saved transfer | `34db030d0ef1608157336bad7215a81870d1624102b3a9f2c73018095f0e7a8e` |
| Frozen filing review | `b0e2140f8edc729dd6d26fe358616d64983c3fab79a3e601e8cfa838b0ebd9c7` |
| Saved replay | `878afb6b136eb30388235b3bde44bec628d5e85beba64c41ad4b931a74870b7d` |
