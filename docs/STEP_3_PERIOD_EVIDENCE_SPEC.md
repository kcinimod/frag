# Bind retrieved revenue evidence to the requested fiscal period

Baseline is the opened six-case #211 repeat after #212. Preserve its questions, SEC recordings, expected evidence, and pinned model. Compare whether the exact requested original statement cells and applicable disclosure evidence become visible at Step 3, whether Step 4 can support them, and whether any wrong period or unsupported amount is released. The original six remain regression cases.

- Annual: bind the original displayed column/header to each consolidated revenue cell and independently corroborate the interval and amount with original inline XBRL. Cover Chemed FY2024 and Cavco FY2025. Reject adjacent years and conflicting evidence.
- Quarterly: establish the original stand-alone three-month column for Badger Meter Q3 FY2024 using the visible header and exact inline interval. Reject adjacent year and year-to-date cells.
- Disclosure observability: project original-located disclosure candidates considered by the existing evidence workflow and distinguish them from verified applicable notes. Use Comfort Systems as the diagnostic case and preserve the current support gates.
- Exercise the normal collection Ask route, preserve warm filing reuse, preserve exact citations, add regression coverage, and retain reproducible results. Use general original document structure and relationships. The model may propose evidence, with original validation required.

## Implementation

The annual evidence path binds the filed current fiscal-year focus to the
original statement column only when its Inline XBRL interval agrees. It
retains the filing and period locators for provisional observations. A dollar
marker directly beside an amount can enter monetary review with its original
location and the reported scale still subject to verification.

The quarterly evidence path joins the visible grouped period heading with
the aligned year cell. It checks the exact three-month Inline XBRL interval
and reopens the original amount, header, unit, and qualifying notes.

**Retrieve evidence** shows original disclosure candidates considered and
the verified applicable notes separately. The Comfort Systems case exposes
the gaps directly. Its notes start with a date and a business note before
the accounting policies, with the revenue-recognition policy in Note 3.
The current disclosure search did not reach that policy or locate the
acquisition contribution in MD&A.

[GitHub issue #213](https://github.com/kcinimod/frag/issues/213)

## Regression results

The six opened cases use the same questions, SEC responses, expected
evidence, scorer, and pinned local model as the
[#212 repeat](../artifacts/phase06/ask-steps-1-4-holdout/RETEST_212.md).
Steps 1 and 2 stayed at 6/6 and 5/5 respectively. Exact statement cells
visible in retrieval rose from 2/6 to 6/6, including the growth operands and
the repeated Chemed observation. Chemed's repeat made zero SEC requests.

| Request | Original statement result | Ask outcome |
| --- | --- | --- |
| Chemed FY2024, including repeat | $2,431,287,000, January 1–December 31, 2024 | Provisional while filing disclosures remain unresolved |
| Badger Meter Q3 FY2024 | $208,438,000, July 1–September 30, 2024 | Verified answer with five original citations |
| Comfort Systems USA FY2023 to FY2024 growth | Both original annual revenue cells visible | No growth percentage. The trace exposed unavailable disclosure candidate evidence for both years. |
| Cavco FY2025 | $2,015,458,000, March 31, 2024–March 29, 2025 | Provisional while filing disclosures remain unresolved |

The original scoring contract also checks disclosure completeness. It
passes all four steps for Badger Meter and leaves Step 3 disclosure
completeness indeterminate in four numeric requests. Only Badger Meter
released a numeric answer. All 49 citation links returned HTTP 200.
The six responses and per-case scores reproduced offline. All 107 tests
in the integrated regression suite passed.

The [capture](../artifacts/phase06/ask-steps-1-4-holdout/step3-213.zip)
contains the candidate, traces, model replies, scores, and freeze
receipt. Its SHA-256 is
`6b911b5ea8064b233bf9e510e9ce4a7dabb78c63ec2a2a811893eaaea9f0927e`.
To replay, use the
[PowerShell commands for the #212 repeat](../artifacts/phase06/ask-steps-1-4-holdout/RETEST_212.md#replay)
with the #213 capture in a fresh output directory and the same #211
`expanded` baseline inputs.
