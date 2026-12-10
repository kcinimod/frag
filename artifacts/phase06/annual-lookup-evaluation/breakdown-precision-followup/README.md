# Revenue breakdowns at statement precision (#156)

All four original lookups remain withheld at applicable-note verification.
The filing-scoped lookups retain the verified annual observation and reopen
the available disclosures. The original requests, replies and case records
come from the [#152 capture](../remaining-evidence/), with source bytes and
hashes in [custody.zip](../custody.zip). Avnet FY2022 retains its grounded
absence and original statement inventory.

| Lookup | Consolidated USD | Original breakdown at published precision | First stopping point |
| --- | ---: | --- | --- |
| Avnet FY2023 | 26,536,881,000 | USD 26,536.9 million by segment, region, or domestic and foreign geography | No original breakdown at statement precision |
| Avnet FY2024 | 23,757,129,000 | USD 23,757.1 million on each of the same separate presentations | No original breakdown at statement precision |
| Avnet FY2025 | 22,200,754,000 | USD 22,200.8 million on each of the same separate presentations | No original breakdown at statement precision |
| Becton Dickinson FY2025 | 21,840,000,000 | USD 21,839 million by organizational unit or geography | Complete same-period consolidated breakdown still needs an exact tie |

Avnet Table 43 uses USD thousands at caption `44:12409` and the statement
amounts at `44:15537`, `44:14540` and `44:13541`. Note 16 Tables 80 and 81
print tenths of a million. Their tags also state USD 100,000 precision.
The Table 80 segment components reconcile to their disclosed rounded total.
The region rows form a separate breakdown, and the Table 81 domestic and
foreign totals represent another geographic presentation. The original
consolidated amounts differ from the rounded totals by USD 19,000, 29,000
and 46,000. The [#149 review](../avnet-revenue-breakdown-review/) lists the
source locators and each original component. The gross-versus-net citations
and other credited disclosures reproduce for every observation.

Becton Dickinson Table 39 reports FY2025 revenues of USD 21,840 million at
`8:1157028`. The exact reporting interval runs from October 1, 2024 through
September 30, 2025. Original tags in the statement and both Note 8
presentations specify USD millions with decimals `-6`.

- The Table 48 company total in the FY2025 Total column is USD 21,840 million
  at `8:1740458`. The organizational-unit cells in the same column sum to
  USD 21,839 million. The four Medical unit amounts at `8:1643732`,
  `8:1650138`, `8:1655287` and `8:1660410` add to USD 11,455 million.
- The three printed operating segment subtotals at `8:1666374`,
  `8:1694050` and `8:1721936` add to USD 21,840 million. Their contexts
  share the operating-segments consolidation member. The matching total
  at `8:1756874` in Table 49 uses that same operating-segments scope.
  Table 48 separately includes the corporate nonsegment Other row at
  `8:1731145`, printed as a dash for FY2025. Its label and footnote at
  `8:1728989` and `8:1747192` explain which FY2024 amounts were outside
  reportable segments. The subtotals corroborate the FY2025 amount at
  displayed precision. The Medical subtotal exceeds its displayed unit
  details by USD 1 million, and the subtotal contexts establish operating
  segments rather than an independently complete consolidated axis.
- The Table 53 geographic cells at `8:1931379`, `8:1933636`,
  `8:1935514` and `8:1937385` print 12,790, 4,729, 3,093 and 1,227
  million. These sum to USD 21,839 million against the original consolidated
  total of USD 21,840 million at `8:1939331`. This remains a cited gap.

## Offline verification

The [synthetic records](controls.json.gz) retain requests, replies, reopened
citations, and case outcomes for the controls. The exact control changes
one geographic component to USD 4,730 million and reaches a supported
answer. For the same arithmetic result, a coarser tagged component,
a coarser printed component, a coarser tagged total, and a mixed-axis
component each leave an evidence gap. The untouched Becton Dickinson filing
exercises the non-reconciling case. Additional controls keep the sum
of the surviving valid geographic amounts equal to the statement total.
A component from the wrong interval, a wrong concept, or a missing Inline
XBRL tag each withholds the answer with the original rows still cited. The lookup also withholds when the selected component is marked unavailable or its cell is blank while comparative columns establish the component row.

From the repository root, run in PowerShell with the locked environment.

```powershell
.venv/Scripts/python.exe -B -c "import sys; sys.path.insert(0, 'artifacts/phase06'); from revenue_extraction_fresh_replay import block_sockets; import pytest; sys.addaudithook(block_sockets); raise SystemExit(pytest.main(['-q', '-p', 'no:cacheprovider', 'tests/test_breakdown_precision_followup.py', 'tests/test_avnet_revenue_breakdown.py', 'tests/test_bdx_qualification_review.py', 'tests/test_wingstop_revenue_reconciliation.py', 'tests/test_annual_qualification_scope.py']))"
```
