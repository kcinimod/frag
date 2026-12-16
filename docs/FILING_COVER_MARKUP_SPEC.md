# Verify fiscal periods in split and nested filing cover markup

Repair Step 2 for the two structures found by #211. Read a date split across adjacent visible cover elements using original structural context and independent fiscal-period evidence. Capture recognized nested inline facts individually while retaining their text in the outer fact. Preserve the checks for issuer, form, fiscal focus, context, and EDGAR report date. Preserve abstention for conflicting or ambiguous evidence. Apply the rules across issuers.

Add regressions for Chemed FY2024 and Badger Meter Q3 FY2024 using the originals captured in #211. Exercise acquisition and a repeated request for each preserved filing. Report the first remaining downstream evidence gap separately. No change to Steps 1, 3, or 4 is required.

## Implementation

Chemed's date fact explicitly links to the rest of the date through an
Inline XBRL continuation. Ask joins the original text and corroborates it
against the filing's fiscal focus and original XBRL contexts. It rejects
missing, hidden, ambiguous, and conflicting continuation evidence.
Badger Meter's nested year retains its own position and context while
remaining part of the enclosing date text. [Inline XBRL specification](https://www.xbrl.org/specification/inlinexbrl-part1/rec-2013-11-18/inlinexbrl-part1-rec-2013-11-18.html)

## Validation

The pinned local model and captured SEC responses exercised the normal Ask
API. A second run reproduced all four responses with networking disabled.

| Request | Original accession | Cold | Warm | Remaining evidence gap |
| --- | --- | --- | --- | --- |
| Chemed FY2024 revenue | `0001562762-25-000038` | Downloaded, then reached evidence retrieval | Reused, zero SEC requests | Statement periods and revenue observation |
| Badger Meter Q3 FY2024 revenue | `0000950170-24-115576` | Downloaded, then reached evidence retrieval | Reused, zero SEC requests | Stand-alone quarterly revenue cell |

All 332 targeted regression tests passed. The new fixtures preserve the
exact SEC originals and their hashes.
The API records are in `build/filing-cover-212/route-preview` and
`build/filing-cover-212/replay`. [GitHub issue #212](https://github.com/kcinimod/frag/issues/212)
