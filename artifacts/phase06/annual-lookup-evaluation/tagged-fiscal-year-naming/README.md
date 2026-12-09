# Issuer fiscal-year naming from tagged prose (#138)

HEICO's filing establishes all three exact names. CDW's filing supplies a
December 31 closing policy and the dated consolidated revenue cells. The
policy leaves the three issuer fiscal-year names unresolved.

| Filing | Annual reporting interval | Result | Original source |
| --- | --- | --- | --- |
| HEICO | 2022-11-01 to 2023-10-31 | FY2023 | Note 12, 401(k) plan, Inline XBRL context `c-14` |
| HEICO | 2023-11-01 to 2024-10-31 | FY2024 | Note 12, 401(k) plan, Inline XBRL context `c-13` |
| HEICO | 2024-11-01 to 2025-10-31 | FY2025 | Note 12, 401(k) plan, Inline XBRL context `c-1` |
| CDW | 2022-01-01 to 2022-12-31 | Naming evidence gap | Note 1, fiscal-year closing policy |
| CDW | 2023-01-01 to 2023-12-31 | Naming evidence gap | Note 1, fiscal-year closing policy |
| CDW | 2024-01-01 to 2024-12-31 | Naming evidence gap | Note 1, fiscal-year closing policy |

The HEICO 401(k) paragraph reopens at HTML line 8, character 2109852. It
assigns employer contributions of $20.4 million, $17.6 million, and $15.3
million to fiscal 2025, 2024, and 2023, respectively. Each tagged amount
uses the same issuer and exact duration context as the corresponding
revenue cell in table 26. Two corroborating passages in the same filing
reopen at line 8, characters 1529906 and 1531814. CDW's original policy
reopens at line 8, character 1266376. It gives a recurring closing date.

The focused comparison preserved the original revenue cells and accepted
intervals and all 18 exact #134 fiscal-year links, with zero incorrect
links. Conflicting original claims withheld the two disputed synthetic
links and preserved the uncontested FY2023 link. The cover-tag and
repeated-context variants withheld all three names. The resulting named
observations can advance to the combined comparison. The retained HEICO
monetary reply did not verify a currency and scale for the revenue cells,
so the focused run still withholds the numeric answers.

[Approved comparison brief](BRIEF.md) · [Canonical evidence and score](captures.zip)

The archive SHA-256 is
`070dc98d168bf1a6a7bbaff838ad53d73c40801722483c86ea0278e1d08a835b`.

## Capture and replay

Run from the repository root in Windows PowerShell with locked Python
3.12.14 and zlib 1.3.2. The capture reuses exact #134 lookup replies and
independently corroborates the ordered printed names and amounts in the
HEICO 401(k) disclosure using the pinned local runtime. The score retains
historical call timings, focused offline lookup timings, and the live
corroboration timing. The live corroboration ran separately from the model
calls used by #134, and focused lookup wall times measure replay.
The 24 focused lookups reused 420 replies. Their replay median was 0.40 s
and inclusive p95 was 0.53 s. The live corroboration took 9.52 s after
startup with 306 prompt tokens, 91 output tokens, and no truncation or
failure. The full test suite ran during this capture. The current
disclosure review requests for Sprouts FY2024 differed from the retained
#134 requests, so the focused run preserved its naming link and returned
an evidence gap at disclosure review.

```powershell
$python = '.venv/Scripts/python.exe'
$live = Join-Path build ('tagged-fiscal-year-live-' + [guid]::NewGuid())
& $python scripts/compare_tagged_fiscal_year_names.py $live --live
if ($LASTEXITCODE -ne 0) { throw 'Fiscal-year evidence capture failed.' }
```

Replay checks the 24 lookup records, three synthetic control records, live
corroboration record, and focused score byte for byte with sockets blocked.
The CDW bare-close control is included in the 24 lookup records.

```powershell
$python = '.venv/Scripts/python.exe'
$replay = Join-Path build ('tagged-fiscal-year-replay-' + [guid]::NewGuid())
& $python scripts/compare_tagged_fiscal_year_names.py $replay --replay
if ($LASTEXITCODE -ne 0) { throw 'Fiscal-year evidence replay failed.' }
```
