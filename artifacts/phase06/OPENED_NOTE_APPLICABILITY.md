# Applicable disclosures for the opened revenue lookups

The offline candidate verified all 12 as-filed observations and answered each
standalone lookup with citations. The ordinary standalone replay found the same
12 statement cells but left all 12 facts provisional with an applicable-notes
gap. The Autodesk slice ran first and verified all three years before the
replay expanded to the remaining issuers.

| Case | Ordinary discovery | Expanded discovery | Supported applicability | Verified facts | Answer, USD millions | Incorrect or unsupported |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| ADSK FY2023 | 0/6 | 6/6 | 6/6 | 1 | 5,005 | 0 |
| ADSK FY2024 | 0/6 | 6/6 | 6/6 | 1 | 5,497 | 0 |
| ADSK FY2025 | 0/6 | 6/6 | 6/6 | 1 | 6,131 | 0 |
| HLT FY2022 | 0/5 | 5/5 | 5/5 | 1 | 8,773 | 0 |
| HLT FY2023 | 0/5 | 5/5 | 5/5 | 1 | 10,235 | 0 |
| HLT FY2024 | 0/6 | 6/6 | 6/6 | 1 | 11,174 | 0 |
| LMT FY2022 | 0/5 | 5/5 | 5/5 | 1 | 65,984 | 0 |
| LMT FY2023 | 0/5 | 5/5 | 5/5 | 1 | 67,571 | 0 |
| LMT FY2024 | 0/6 | 6/6 | 6/6 | 1 | 71,043 | 0 |
| RSG FY2022 | 0/4 | 4/4 | 4/4 | 1 | 13,511 | 0 |
| RSG FY2023 | 0/4 | 4/4 | 4/4 | 1 | 14,965 | 0 |
| RSG FY2024 | 0/4 | 4/4 | 4/4 | 1 | 16,032 | 0 |
| Total | 0/62 | 62/62 | 62/62 | 12 | 12 answers | 0 |

The candidate reopens the exact #90 shortlist on the pinned filing and uses
the selected observation's reporting interval and consolidated scope. Its
decisions retain the original passage, any context used for the judgment,
and the reason for supporting, excluding, or deferring the passage. It checks
the consolidation and recognition policies, ties the disclosure years to the
statement intervals, compares the annual revenue breakdown to the statement
using the original tags, units, and scope, and checks for unresolved qualifications
across the visible report. Existing statement, source identity,
amount, period, currency, scale, and scope requirements still gate the lookup.
Rules and the standalone lookup plan run locally without model inference.

The scorer uses the frozen reviews to check that each applicable group has
supported decisions at every reviewed passage, that the cited amount agrees
with the original cell and observation, and that every required citation
reopens against the pinned HTML. The shortlist adapter passes only the topic,
original locator, and exact original HTML span to the candidate. The scored
record contains the ready-to-read citation excerpts, gap reasons, planner
requests, and both lookup results. The rules were developed on these four
opened filings. A future held-out SEC evaluation would measure transfer.
[Autodesk review](AUTODESK_FILING_REVIEW.md) ·
[Cross-issuer review](CROSS_ISSUER_NOTES_AUDIT.md) ·
[Saved case-level results](opened-note-applicability.json.gz)

Quantities such as acquisition-only or constant-basis revenue, Hilton's
standalone revenue hedge amounts, and the contribution of Lockheed Martin's
disposed CES business remain unspecified by the reviewed evidence. The checks
support the reported totals as filed. No required evidence gap remains for
those 12 totals.

## Controls

- Autodesk's contract-cost amortization reclassification affects operating
  cash flow presentation. Republic Services' February 2025 acquisition occurred
  after the requested fiscal intervals. Adding each original passage leaves all
  three affected lookup answers and citations identical.
- Removing Autodesk's recognition passage from the FY2025 shortlist leaves the
  observed amount provisional. The answer withholds the number and asks for
  original recognition evidence. Restoring that passage resolves this gap.
- Separately withholding the shortlisted hedge table leaves the FY2025 amount
  provisional and asks for the original hedge evidence.
- A synthetic test document places an explicit FY2025 revenue misstatement
  before the shortlisted passages. The check flags a basis qualification and
  adds an applicable-notes gap. Its lookup withholds the number. A filing
  disclosure reconciling the reported amount would be required
  to resolve the qualification, and the synthetic source independently fails
  the original-filing requirement.
- The supported TJX FY2025, Ross Stores FY2024, and Alphabet FY2023 controls
  retain their cited USD 56,360 million, 21,129.219 million, and 307,394 million
  answers. All their citations reopen. The eight controls produce zero
  incorrect or unsupported answers.

## Offline replay in PowerShell

Use the locked environment and CPython 3.12.14 from the repository root.
The runner blocks Python socket operations. The saved record lists the hashes
of the #85 runner archive, both #90 shortlist records, the #88 and #89 baseline
traces, the supported-control archives, and the original filings. The original
HTML is already in the pinned runner and control archives.

```powershell
New-Item -ItemType Directory -Force build | Out-Null
$autodesk = "build/issue91-autodesk-$([guid]::NewGuid()).json.gz"
$cohort = "build/issue91-cohort-$([guid]::NewGuid()).json.gz"
.venv/Scripts/python.exe artifacts/phase06/opened_note_replay.py $autodesk --autodesk
if ($LASTEXITCODE -ne 0) { throw 'Autodesk applicability replay failed.' }
.venv/Scripts/python.exe artifacts/phase06/opened_note_replay.py $cohort
if ($LASTEXITCODE -ne 0) { throw 'Opened cohort applicability replay failed.' }
if ((Get-FileHash $cohort).Hash -ne (Get-FileHash artifacts/phase06/opened-note-applicability.json.gz).Hash) {
    throw 'Applicability replay differs from the saved record.'
}
```

The retained output SHA-256 is
`712d4c366465df914c4fdbe2b0b69e8952ff1ec687b5d34b52f49339fcf12e86`.
For a case such as `ADSK-2025`, inspect
`cases.ADSK-2025.candidate.citation_excerpts` for the reopened original
revenue cell and applicable-note spans.
