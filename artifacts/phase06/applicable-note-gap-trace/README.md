# Applicable-note gaps in the #110 baseline

Issue [#113](https://github.com/kcinimod/frag/issues/113) traced all 48
independently required disclosure group-years across the 12 exact annual
lookups blocked at applicable notes. The first gap was discovery for 36
group-years, applicability for three, and verification for nine. Each of the
12 lookups had at least one discovery gap. The four issuers are opened
development cases. [Case and evidence trace](trace.json.gz)

| Issuer and lookups | Required group-years | Earliest gap and downstream evidence |
| --- | ---: | --- |
| Gilead FY2022–FY2024 | 13 | The geography table was partly discovered and reopened. Its verdict remained unresolved because the baseline could not establish a unique annual column. The hedge evidence was missing in all three years, and the CymaBay evidence was missing for FY2024. Reopened consolidation evidence remained unresolved on scope and interval. Recognition had support in all three years but did not reach a verified fact. |
| Hershey FY2022–FY2024 | 10 | The segment and geographic net-sales passages were missing in all three years. The Sour Strips acquisition was also missing for FY2024. Consolidation and recognition had support in all three years but did not reach a verified fact. |
| Intuitive Surgical FY2022–FY2024 | 12 | The geography and product/service table was partly discovered and reopened. Its verdict remained unresolved because the baseline could not establish a unique annual column. Consolidation, recognition and forecast-revenue hedging passages were missing in all three years. |
| KLA FY2023–FY2025 | 13 | The baseline discovered none of the required passages. Missing groups were consolidation, recognition, the segment reconciliation and revenue hedge reclassifications in all three years, plus the business-combination disclosure for FY2023. |

The trace records 30 wholly missing group-years and six partially discovered
group-years. It preserves the later unresolved applicability decisions for
both partial tables. Each group's support requires original-span coverage
from a verdict for the same topic, issuer, interval, and consolidated scope.
An overlapping verdict about another topic has its own trace field and earns
no credit for the required group. This slice had no verified facts and no
disclosure citations. The nine supported group-years stalled before
verification, so their citation stage was blocked.

Each case links through its accession to the original filing URL, SHA-256,
and independently reviewed group. The case records the requested reporting
interval and consolidated scope. Each reviewed group records material
relevance, applicable years, and reopened heading and passage excerpts with
zero-based original byte bounds and span hashes. The KLA hedge and segment
groups also reopen their governing Note 4 and Note 18 headings alongside the
reviewed table lead-ins. The discovery and decision
indices refer to the corresponding arrays in the same case. Candidate
indices refer to the filing's baseline ancillary-site inventory. Passage
indices refer to the group's reviewed `spans` array.

## Hershey FY2022 and FY2023 recovery hypothesis

The first change to test is targeted discovery of net-sales reconciliations
under the **Segment Information** note. This is the sole missing required
group in FY2022 and FY2023. The note heading starts at original byte
2,464,021. The annual segment tables start at 2,522,543 for FY2022 and
2,498,722 for FY2023. Each table carries a single year-end heading and a
`Net sales` row with a `Total` column. The geography table at 2,575,726
uses a `Net sales:` section and a `Total` row. Both layouts reconcile to
10,419,294 for FY2022 and 11,164,992 for FY2023 in USD thousands. The
baseline ancillary recognizer emitted no Hershey candidates. Its table
shapes include explicitly labeled total revenue rows and other segment
patterns that do not match these originals.

A discovery variant could nominate the segment tables together with their
heading, period context and geographic reconciliation from original filing
structure. Applicability would still need to connect the reopened evidence
to the requested interval and consolidated statement. The current table
verifier expects a total-revenue label for this branch, so opening these
tables may expose a separate applicability gap. This trace tests no recovery
variant and makes no claim of a recovered answer. The Sour Strips disclosure
starts at byte 1,470,119 under **Business Acquisitions** and independently
qualifies FY2024. It is outside the two-year recovery slice.

## Offline replay on Windows

Use Python 3.12.14 from the locked environment and the local
[#109 custody archives](../whole-filing-cohort/README.md), with the
historical Git revisions available. From the repository root:

```powershell
$trace = 'artifacts/phase06/applicable-note-gap-trace/trace.json.gz'
$out = Join-Path build ('applicable-note-gap-trace-' + [guid]::NewGuid())
.venv/Scripts/python.exe scripts/trace_applicable_notes.py $out --compare $trace
if ($LASTEXITCODE -ne 0) { throw 'Applicable-note trace replay failed' }
```

The replay audits custody and runs the pinned standalone lookup from preserved
originals, questions, requests, and replies. The lookup worker receives only
runner inputs and the retained baseline ledgers. A separate scoring worker
uses the independent review after the replay. Both workers block Python
sockets. The comparison verifies all 12 question-driven ledgers and the trace
byte for byte. The historical #110 score remains at 24 of 36 exact annual
mappings, one grounded Lam Research FY2022 absence, zero verified facts,
and zero incorrect or unsupported numeric answers across all 40 questions.
[Historical score and paired replay](../whole-filing-measurement/README.md)
