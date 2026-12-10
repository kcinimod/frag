# Jacobs consolidated revenue disclosure scope (#159)

All three original annual revenue lookups preserve their selected cell,
reporting interval, issuer fiscal-year name, currency, and scale from #152.
They passed the frozen scorer using reviewed disclosure replies. The
normal lookup verified each amount and reopened all 121 emitted citations.
These focused results use the #152 statement, period, and monetary replies
and reviewed disclosure replies. [#152 capture](../remaining-evidence/captures.zip)

| Year | Consolidated interval | Table 40 cell | Verified revenue (USD) | Discontinued revenue (USD thousands) | Reopened citations |
| --- | --- | --- | ---: | ---: | ---: |
| FY2023 | 2022-10-01 through 2023-09-29 | Row 3, cell 11, `8:1435493` | 10,851,420,000 | 5,500,994 | 40/40 |
| FY2024 | 2023-09-30 through 2024-09-27 | Row 3, cell 7, `8:1434588` | 11,500,941,000 | 5,472,979 | 41/41 |
| FY2025 | 2024-09-28 through 2025-09-26 | Row 3, cell 3, `8:1433683` | 12,029,783,000 | (3,200) | 40/40 |

Each #152 lookup first stopped at applicable disclosure verification.
The focused cases clear that gate and the checked monetary reconciliation
with the following original evidence. The exact issuer assignments from
the Item 7 comparisons and the original SpinCo transaction-date naming
control remain covered by the #145 checks. [#145 naming review](../jacobs-issuer-naming-review/README.md)

## Original evidence and decisions

- The basis of presentation heading at `8:1820681` governs the policy at
  `8:1820967`. The accompanying statements include Jacobs Solutions Inc.
  and the subsidiaries and affiliates it controls. Consolidation eliminates
  intercompany accounts and transactions. This policy governs the three
  periods presented.
- The original policy at `8:1824186` states that SpinCo is presented in
  discontinued operations for all periods. Note 14's heading at `8:3081765`,
  summary heading at `8:3086538`, and table introduction at `8:3086815`
  identify the separate results. Table 110 shows separately reported
  revenue at `8:3091500` for FY2023, `8:3090594` for FY2024, and
  `8:3089687` for FY2025. The footnote at `8:3117069` explains why
  discontinued earnings fell after the divestiture. The summary and
  footnote support the scope qualification on the original statement.
- The FY2025 exchange at `8:2426759` extinguishes debt with shares and
  records a financing loss. The FY2024 observation concerns a prior
  period. The FY2025 observation excludes the separately reported financing
  loss. Table 40, row 11 identifies that loss at `8:1448760` and
  reports USD 20,510 thousand at `8:1449032`. The focused test reopens
  the original exchange paragraph and preserves a synthetic conflict
  when the same paragraph explicitly contradicts consolidated revenue.
- The FY2024 reply left `8:3251438` undecided. The original segment
  note confirms the all-period SpinCo exclusion and directs the reader
  to Note 14. The FY2025 reply omitted `8:1937963`. That passage
  addresses factors that change remaining performance obligations and
  timing of future work, so it is inapplicable to the reported revenue
  recognition policy for FY2025.
- The contract accounting heading at `8:1827450`, original recognition
  discussion beginning at `8:1827996` and continuing at `8:1829137`,
  disaggregation heading at `8:1908735` and table introduction at
  `8:1910354` support recognition and a complete geographic tie-out.
  The separate fiscal calendar at `8:1821493` corroborates all three
  intervals after their names have already been established.

## Offline replay

The [focused cases](focused-lookups.json.gz) retain original decisions,
requests, replies, citations and the synthetic mixed financing/revenue
conflict. The fixture uses exact historical upstream requests and replies.
For disclosure batches it applies the reviewed decisions above and carries
forward other #152 judgments when the source passages still agree. These are
focused offline checks. Live model performance and the integrated comparison
are tracked separately in #161. [Original filing custody](../custody.zip)

Run from the checkout with locked dependencies available.

```powershell
$python = if (Test-Path .venv/Scripts/python.exe) { '.venv/Scripts/python.exe' } else { '../../.venv/Scripts/python.exe' }
$env:PYTHONPATH = 'src;artifacts/phase06'
& $python -B -c "import sys; from revenue_extraction_fresh_replay import block_sockets; import pytest; sys.addaudithook(block_sockets); raise SystemExit(pytest.main(['-q', '-p', 'no:cacheprovider', 'tests/test_jacobs_revenue_scope.py', 'tests/test_jacobs_issuer_naming.py']))"
```

Expect 11 passing checks. There is no UI change to review.
