# Jacobs issuer fiscal-year naming review (#145)

All three Jacobs Solutions annual revenue lookups recover issuer names from
the original Item 7 fiscal-year comparison headings and their immediately
following annual consolidated revenue comparisons. The row, periods, and
accounting policy match the original cells and citations in the
[#141 capture](../interval-and-name-repair/captures.zip).

| Issuer name | Annual interval | Original revenue in thousands | Table 40, row 3 cell and locator | Statement date header |
| --- | --- | ---: | --- | --- |
| Fiscal 2023 | 2022-10-01 through 2023-09-29 | 10,851,420 | Cell 11, `8:1435493` | `8:1432954` |
| Fiscal 2024 | 2023-09-30 through 2024-09-27 | 11,500,941 | Cell 7, `8:1434588` | `8:1432689` |
| Fiscal 2025 | 2024-09-28 through 2025-09-26 | 12,029,783 | Cell 3, `8:1433683` | `8:1432424` |

The two governing comparison passages are `8:894438` through
`8:895455` exclusive and `8:904280` through `8:905364` exclusive.
The first pairs Fiscal 2025 with the year ended September 26, 2025 and
Fiscal 2024 with the prior year. The second pairs Fiscal 2024 with the
year ended September 27, 2024 and explicitly names the prior period
Fiscal 2023. The preceding comparative cells end one day before the
next period starts. The reported USD amounts round to the exact
`$12.03 billion`, `$11.50 billion`, and `$10.85 billion` printed
in the comparisons. These amounts corroborate the comparison's scope.
The actual amounts and periods come from the revenue row and its
Inline XBRL tags.

The statement duration heading is at `8:1431324`. The workday-based
Friday-closest-to-September-30 policy reopens at `8:1821493` alongside
the original context and printed date for each cell. The preserved
SpinCo passage at `8:901169` dates the divestiture September 27, 2024
and describes the effect on fiscal year 2025. Its date is a transaction
date. The lookup rejects that nominated naming association and makes
zero monetary or applicable-note calls when the comparison passages are
declined.
[Preserved issuer filing](https://www.sec.gov/Archives/edgar/data/52988/000162828025053316/jec-20250926.htm)

Each of the three focused original lookups reaches applicable-note review
after successful currency and scale review. The focused runner uses
authored replies to accept the original comparisons, exact retained
[#140 monetary replies](../post-134-evidence-recovery/captures.zip),
and authored empty applicability decisions. The amounts stay withheld
at that gate, with gaps for applicability, consolidation, recognition,
and revenue breakdown. The focused results measure the naming change and
leave disclosure verification for subsequent work.

The [focused records](focused-lookups.json.gz) contain the three original
lookup cases, the original SpinCo-only control, and three labeled
synthetic controls, including their requests, replies, and citations.
An explicit name for the exact closing date reaches monetary review in the
positive synthetic control. Two different names for that same closing date
produce a conflict and stop before monetary and applicable-note review.
A mismatched amount in the fiscal 2025 comparison leaves the statement
cell dated and blocks review for that year.
All original source bytes and hashes are in [custody.zip](../custody.zip).

Run this PowerShell command from the FRAG repository root.

```powershell
$root = (Get-Location).Path
Push-Location build/issue-145
try {
    $env:PYTHONPATH = (Resolve-Path src).Path
    & "$root/.venv/Scripts/python.exe" -c "import sys; sys.path.insert(0, 'artifacts/phase06'); from revenue_extraction_fresh_replay import block_sockets; import pytest; sys.addaudithook(block_sockets); raise SystemExit(pytest.main(['-q', '-p', 'no:cacheprovider', 'tests/test_jacobs_issuer_naming.py']))"
}
finally {
    Pop-Location
}
```

All seven focused lookup checks passed with sockets blocked.
