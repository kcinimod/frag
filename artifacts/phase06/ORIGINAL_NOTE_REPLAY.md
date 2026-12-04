# Applicable notes discovered during offline replay

Issue #100 connects disclosure discovery in the original 10-K to the existing
applicability checks and standalone annual revenue lookup. The replay takes
the first row choice from the saved Qwen3 4B Q4_K_M trace, checks that its
table was opened and its source hash matches, and extracts the requested
periods from that physical row. The model trace supplies the row choice
without a model call. The runner rediscovers policy and ancillary passages
from the pinned original and reopens their spans for the applicability checks.
Those checks also receive the ancillary locations identified in the filing
inventory, so a nominated passage that fails to reach verification leaves an
evidence gap.
Those checks retain the issuer, consolidated scope, reporting period, reasons,
and original context locators. The frozen reviews and saved-shortlist replay
are read after the candidate lookups finish.
[Search trace and row review](UNFAMILIAR_FILING_SEARCH.md) ·
[Saved-shortlist baseline](OPENED_NOTE_APPLICABILITY.md)

The Autodesk slice ran first and verified all three lookups. Each of the
12 candidate results, including its decisions and citations, matched the
saved-shortlist replay. The ordinary baseline found the same physical
revenue cells and withheld all 12 amounts at the applicable-notes check.

| Issuer | Fixed row | Reviewed group-years discovered | Reviewed group-years supported | Verified answers |
| --- | --- | ---: | ---: | ---: |
| Autodesk | `T33R10` | 18/18 | 18/18 | 3/3 |
| Hilton | `T28R12` | 16/16 | 16/16 | 3/3 |
| Lockheed Martin | `T28R7` | 16/16 | 16/16 | 3/3 |
| Republic Services | `T37R4` | 12/12 | 12/12 | 3/3 |
| **Total** | | **62/62** | **62/62** | **12/12** |

All required citations reopened against the original bytes. The replay
returned zero incorrect or unsupported numeric answers. The case records
contain discovery coverage, applicability decisions and gaps, the lookup
result, and the reopened excerpts. In `cases.ADSK-2025.candidate`, for example,
`citation_excerpts.revenue` shows the original `6,131` cell and the disclosure
excerpts document its as-filed basis.
[Case-level results](original-note-replay.json.gz)

Adding the Autodesk cash-flow reclassification or Republic Services' 2025
acquisition left the affected lookups and citations identical. Withholding
the discovered Autodesk recognition or hedge passage before verification left
FY2025 provisional. Suppressing the acquisition and transaction-model spans
also left FY2025 provisional. When hedge discovery missed the table entirely, the
original Inline XBRL reclassification in its net revenue row still raised
an evidence gap. The synthetic FY2025 misstatement triggered a basis
qualification after discovery ran on the altered document. The synthetic
source also failed the original-filing requirement. TJX FY2025, Ross Stores
FY2024, and Alphabet FY2023 retained their original amounts, cells, and
citations after discovery ran. The Alphabet control also verified the
revenue breakdown by geography using the dollar amounts alongside the
percentage columns, and retained the newly supported disclosure citations.
The 62 scored group-years cover the four opened filings in #100.

## Offline replay in PowerShell

From the repository root, use the locked environment and CPython 3.12.14.
The runner blocks Python socket operations and records the input SHA-256
hashes. The original HTML is already in the pinned archives.

```powershell
New-Item -ItemType Directory -Force build | Out-Null
$script = 'artifacts/phase06/original_note_replay.py'
$autodesk = "build/issue100-autodesk-$([guid]::NewGuid()).json.gz"
$cohort = "build/issue100-cohort-$([guid]::NewGuid()).json.gz"
.venv/Scripts/python.exe $script $autodesk --autodesk
if ($LASTEXITCODE -ne 0) { throw 'Autodesk original-note replay failed.' }
.venv/Scripts/python.exe $script $cohort
if ($LASTEXITCODE -ne 0) { throw 'Opened cohort original-note replay failed.' }
$retained = 'artifacts/phase06/original-note-replay.json.gz'
if ((Get-FileHash $cohort).Hash -ne (Get-FileHash $retained).Hash) {
    throw 'Original-note replay differs from the retained record.'
}
```

The retained cohort SHA-256 is
`0b249a93fe1bd700fe51f5502aae1bd661cab160673082710d141112ddd5596c`.
