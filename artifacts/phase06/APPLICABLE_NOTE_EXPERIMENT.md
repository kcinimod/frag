# Applicable-note discovery experiment

The candidate found both reviewed policy passages for all 12 annual lookups
across Autodesk, Hilton, Lockheed Martin, and Republic Services. The existing
applicability checks still left all 12 facts provisional, and every lookup
withheld the numeric answer. Retain the candidate as a discovery diagnostic.
Further development should test which original evidence establishes scope and
recognition for each period before considering a verification rollout.
[Issue #90](https://github.com/kcinimod/frag/issues/90)
[Saved replay](applicable-note-experiment.json.gz)
[Expanded retrieval follow-up](EXPANDED_NOTE_DISCOVERY.md)

## Controlled comparison

The ordinary standalone arm reproduces the 12 complete lookup records from
the two pinned audit traces. Both arms use the same original filing bytes,
questions, statement selection, inline XBRL and period checks, applicability
predicates, and lookup planner stub. No model endpoint was used. The candidate
arm substitutes only discovery for the accounting-policy fallback. The normal
cross-section helper still runs first. The replay records whether the
replacement was invoked.

The candidate starts at the unique visible notes heading after the selected
statement and uses sequential numbered titles to bound the first two notes.
It can skip date and units blocks, consider separate basis and policy sections,
and find scope and recognition headings that introduce inline paragraphs.
It saves the original HTML and locators for the two targeted passages.
Standalone scope headings get up to six visible blocks and stop sooner at
an estimates heading. A numbered basis-only note contributes its bounded
section. Inline scope headings contribute their own paragraph. Recognition
gets up to 32 visible blocks within its note. The existing policy checker
receives each heading and its following blocks up to that note's boundary.
The basis qualification scan still starts after the first discovered policy
title and checks later disclosures.

The saved review targets feed the scorer after execution. Each core group
earns coverage when a candidate passage contains the visible blocks at the
reviewed original anchors. A supported applicability decision also requires
the fixed checker to return matching evidence for the fact. There were eight
candidate passages and zero unmatched passages at that level. The recognition
windows also carried page furniture and mixed material such as Lockheed
Martin's backlog and booking-rate text. Coverage counts independently
shortlisted groups, with no credit for material incidentally inside a window.
The denominator retains all 62 group-years from the audit, including the post-freeze Terran
Orbital finding. [Four-issuer audit and frozen review links](CROSS_ISSUER_NOTES_AUDIT.md)

## Case scores

The ordinary and experimental arms each match all 12 reviewed observations
and return zero numeric answers. Fractions in the coverage columns are
applicable groups for the given fiscal year. The last three columns show
ordinary and candidate counts, in that order.

| Lookup | Ordinary coverage | Candidate coverage | Supported applicability | Verified facts | Incorrect or unsupported numeric answers |
| --- | ---: | ---: | ---: | ---: | ---: |
| ADSK FY2025 | 0/6 | 2/6 | 0 / 0 | 0 / 0 | 0 / 0 |
| ADSK FY2024 | 0/6 | 2/6 | 0 / 0 | 0 / 0 | 0 / 0 |
| ADSK FY2023 | 0/6 | 2/6 | 0 / 0 | 0 / 0 | 0 / 0 |
| HLT FY2024 | 0/6 | 2/6 | 0 / 0 | 0 / 0 | 0 / 0 |
| HLT FY2023 | 0/5 | 2/5 | 0 / 0 | 0 / 0 | 0 / 0 |
| HLT FY2022 | 0/5 | 2/5 | 0 / 0 | 0 / 0 | 0 / 0 |
| LMT FY2024 | 0/6 | 2/6 | 0 / 0 | 0 / 0 | 0 / 0 |
| LMT FY2023 | 0/5 | 2/5 | 0 / 0 | 0 / 0 | 0 / 0 |
| LMT FY2022 | 0/5 | 2/5 | 0 / 0 | 0 / 0 | 0 / 0 |
| RSG FY2024 | 0/4 | 2/4 | 0 / 0 | 0 / 0 | 0 / 0 |
| RSG FY2023 | 0/4 | 2/4 | 0 / 0 | 0 / 0 | 0 / 0 |
| RSG FY2022 | 0/4 | 2/4 | 0 / 0 | 0 / 0 | 0 / 0 |
| **Total** | **0/62** | **24/62** | **0 / 0** | **0 / 0** | **0 / 0** |

For Autodesk, the reviewed recognition paragraph states a transfer-of-control
policy and the existing checker also requires one of its recognized tax-basis
phrases. Hilton spreads its scope and recognition across multiple paragraphs.
Lockheed Martin puts the scope text on the same line as its heading, where the
checker expects a following paragraph. For Republic Services, the first
paragraph after Note 1 introduces the company and the consolidation policy
appears in the following paragraph. The candidate exposes the original
passages for each of these shapes. Later applicability and issuer-year
coverage remain open, including ancillary disclosures. Any acceptance claim
requires a separate fresh-cohort evaluation.

## Controls

- The existing standalone verified paths return USD 56.360 billion for
  TJX FY2025 and USD 21.129219 billion for Ross Stores FY2024 in both arms.
  The candidate fallback is outside those paths. Every answer citation was
  reopened from the pinned original.
- Alphabet FY2023 returns USD 307.394 billion in both arms. The candidate
  discovery fallback supplied evidence to the fixed checker and the answer
  retained all original citations. [Phase 5 scoring reference](../phase05/expected.json)
- Autodesk's cash-flow reclassification remains outside the shortlisted
  passages. The replay records its original location and text.
- A synthetic Alphabet copy with the recognition heading removed produces
  zero recognition candidates. A second synthetic copy inserts a statement
  qualifying FY2023 revenue as misstated. The existing basis check flags
  FY2023 despite finding both candidate passages. Both copies retain the
  applicable-notes gap and withhold the numeric answer. Synthetic provenance
  is recorded as a separate original-filing requirement.

## Offline replay in PowerShell

From the repository root with the locked environment and CPython 3.12.14,
run the commands below. The script blocks Python socket operations, checks
each pinned input hash, and writes to a new path.

```powershell
New-Item -ItemType Directory -Force build | Out-Null
$replay = "build/applicable-note-$([guid]::NewGuid().ToString('N')).json.gz"
.venv/Scripts/python.exe artifacts/phase06/applicable_note_experiment.py $replay
if ($LASTEXITCODE -ne 0) { throw 'Applicable-note replay failed.' }
if ((Get-FileHash $replay).Hash -ne (Get-FileHash artifacts/phase06/applicable-note-experiment.json.gz).Hash) {
    throw 'Applicable-note replay differs from the saved record.'
}
```

The replay matched byte for byte on CPython 3.12.14. The regression compares
the uncompressed records so it can run with other gzip implementations.
The saved record includes each input filing hash, original SEC URL, reviewed
anchors, reopened candidate spans, case scores, planner requests, and control
excerpts. The two audit traces also retain the historical #86 model requests
and responses.

| Input or output | SHA-256 |
| --- | --- |
| #85 runner archive | `ce3df81ca92723c1323f309ffd5f9ca7681938db48a1bbfd615011804a4d9407` |
| #88 Autodesk trace | `878afb6b136eb30388235b3bde44bec628d5e85beba64c41ad4b931a74870b7d` |
| #89 three-issuer trace | `e8b23a526f457ad6bd567e76596ba9e29654a6280978d02d48dddd8a35410a55` |
| #75 controls from the expanded development archive | `a9ed6adf11e220ee71d501cd063f23f17794d9248c45205479c7e6c27b248b57` |
| Alphabet control from the Phase 5 archive | `eada9740a22deb342a619d070d3942a357198a44b29e0c5e472d77f3836f3a84` |
| #90 saved replay | `df48ebe9626f4adcdea30c4c8fa07267c42cf55cc2647f90137390205b7ebda2` |
