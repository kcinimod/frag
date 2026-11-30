# TJX and Ross Stores reported revenue growth

The two pinned 10-Ks support all four adjacent comparisons of reported
consolidated revenue. Each pair uses cells in the same consolidated statement
under the same Note A consolidation and sales recognition policies. The
comparisons use the complete fiscal years as filed. Each pair has one
additional week on one side, so an explicit equal-length request withholds
the calculation and returns both verified revenue observations.

| Filing | Fiscal years | Weeks | Prior revenue (USD) | Current revenue (USD) | Change (USD) | Reported growth |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| TJX | FY2023 to FY2024 | 52 to 53 | 49,936,000,000 | 54,217,000,000 | 4,281,000,000 | 8.57% |
| TJX | FY2024 to FY2025 | 53 to 52 | 54,217,000,000 | 56,360,000,000 | 2,143,000,000 | 3.95% |
| Ross Stores | FY2022 to FY2023 | 52 to 53 | 18,695,829,000 | 20,376,941,000 | 1,681,112,000 | 8.99% |
| Ross Stores | FY2023 to FY2024 | 53 to 52 | 20,376,941,000 | 21,129,219,000 | 752,278,000 | 3.69% |

The expected operands come from the independent #66 value-cell review.
The expected percentages divide the independently calculated dollar change
by the prior-period amount and round the percentage to two decimal places.
[Pinned baseline review](EXPANDED_EXTRACTION_BASELINE.md)

## Original disclosure review

Both issuers end their fiscal years on the Saturday nearest January 31.
Their Note A calendars establish the same three intervals under different
fiscal-year labels. The middle period starts January 29, 2023 and ends
February 3, 2024, enclosing 53 weeks. The surrounding periods enclose 52
weeks each. The equal-length abstentions cite both original inline reporting
intervals and the bounded Note A calendar text. The reported-growth answers
cite both original value cells, the applicable notes, and the calendar.
[Fiscal-calendar evidence](FISCAL_CALENDAR_REVENUE.md) ·
[Applicable notes](APPLICABLE_REVENUE_NOTES.md)

| Pair | Review of the filing's comparison disclosures |
| --- | --- |
| TJX FY2023 to FY2024 | Note A confirms the extra week in FY2024. Item 7 directs readers to the prior 10-K for omitted comparisons. The pinned consolidated income statement and its shared Note A basis support the comparison. |
| TJX FY2024 to FY2025 | Item 7 reports rounded net sales growth of 4% and estimates that the prior year's 53rd week reduced the year-over-year comparison by 2%. The exact statement cells give 3.95%. |
| Ross Stores FY2022 to FY2023 | Note A confirms the extra week in FY2023. Item 7 directs readers to the prior 10-K for omitted comparisons. The pinned consolidated earnings statement and its shared Note A basis support the comparison. |
| Ross Stores FY2023 to FY2024 | Item 7 reports rounded sales growth of 3.7% and attributes approximately $308 million of FY2023 sales to the additional week. The exact statement cells give 3.69%. |

The Item 7 excerpts reopen at decoded HTML line 8, characters 619240 and
643167 for TJX, and characters 380805 and 425720 for Ross Stores. These
excerpts corroborate the review. The answer calculator uses the original
statement cells and Note A, with no adjustment for the extra week.

## Offline replay

Run from the repository root in Windows PowerShell.

```powershell
.venv/Scripts/python.exe -m pytest -p no:cacheprovider -q tests/test_standalone_revenue_growth.py
```

The tests block sockets, rebuild the evidence from the preserved bytes,
and replay the full lookup, growth, and abstention results and their reopened
citations. Two labeled synthetic mutations cover a missing common XBRL
revenue concept and an explicit conflict in the comparison disclosures.
The first reopens both original inline tag names. The second reopens the
contradictory disclosure. Both withhold growth, preserve the two verified
lookups, and leave the neighboring supported pair calculable. The planner
responses in these checks are deterministic test inputs.

[Issue #76](https://github.com/kcinimod/frag/issues/76)
