# Becton Dickinson annual revenue disclosure review (#150)

The three focused original lookups replayed the exact retained #141 model
requests and replies. Each uses Table 39, row 3 of the preserved 10-K and
the original September 30 year-end. The frozen scorer confirmed the original
cell and fiscal-year link, all four required disclosure groups, and all 69
emitted citations for each case.

| Lookup | Original interval | Original revenue cell | First remaining stop |
| --- | --- | --- | --- |
| FY2023 | 2022-10-01 through 2023-09-30 | Cell 11 at `8:1158727`, USD 19,372 million | The retained review leaves the supplemental deductions and obligations unresolved. |
| FY2024 | 2023-10-01 through 2024-09-30 | Cell 7 at `8:1157877`, USD 20,178 million | Verified, with a supported numeric answer of $20,178,000,000. |
| FY2025 | 2024-10-01 through 2025-09-30 | Cell 3 at `8:1157028`, USD 21,840 million | The original component amounts do not reconcile exactly to the consolidated total. |

## Reopened disclosures

- The recognition policies at `8:1378387` and `8:1604126` state that
  recognition generally follows transfer of control at shipment or delivery.
  Complex installations require customer acceptance, and service revenue can
  follow the contract term. These policies govern the consolidated observation.
- The gross revenue deduction passage at `8:1607567` explains how rebates,
  discounts, and returns reduce revenue in the same period. It qualifies the
  reported basis without independently specifying transfer of control. The
  unsatisfied obligations passage at `8:1615791` covers equipment installation
  and service revenue expected after September 2025. It addresses a future
  recognition schedule. The FY2023 retained decision groups these two sources
  and leaves their qualification unresolved despite the separately reopened
  general recognition policy. The authored review control adjudicates the
  passages separately from the general timing rule and produces a supported
  FY2023 answer, with all four groups independently scored.
- The isolated passage at `8:1399177` records a $46 million FY2023 foreign-tax
  expense within loss from discontinued operations, associated with the
  April 1, 2022 Embecta spin-off. It concerns an expense line outside the
  reported consolidated revenue observation. Scope validation now prevents that
  isolated tax charge from blocking any of the three lookups. The disposition
  is independent of the fiscal-year label or the initial review's explanation.
- In FY2025, Table 48's displayed organizational-unit revenue amounts sum
  to USD 21,839 million, while its three printed segment subtotals add to USD
  21,840 million. The exact check uses the tagged components without counting
  the subtotal rows again. Table 53's four geographic components also sum
  to USD 21,839 million. The totals at `8:1740458` and `8:1939331` reopen
  as USD 21,840 million. The stated reconciliation needs a complete
  same-axis exact component tie-out to USD 21,840 million before the
  FY2025 amount can be verified.

The synthetic FY2024 control adds a passage stating that the issuer restated
consolidated revenue and that the restated amount differs from the statement.
An authored boundary decision identifies the conflict. The lookup reopens the
passage and withholds the otherwise verified answer.
The mixed-tax control adds a consolidated revenue conflict within the
tax-expense sentence itself. The lookup reopens that passage and continues
to withhold the amount.

[Preserved issuer filing](https://www.sec.gov/Archives/edgar/data/10795/000001079525000099/bdx-20250930.htm)

## Offline verification

[Focused records](focused-lookups.json.gz) retain the three original replays,
the authored FY2023 deduction review on original evidence, and the labeled
synthetic FY2024 conflicts. They include model calls, decisions, results, and
reopened citations. Originals and scoring references remain in
[custody.zip](../custody.zip). The original model requests and replies come
from the [#141 comparison](../interval-and-name-repair/captures.zip).
No live inference was used.

Run from the checkout containing this change in PowerShell, after the project's locked dependencies are available.

```powershell
.venv/Scripts/python.exe -B -c "import sys; sys.path.insert(0, 'artifacts/phase06'); from revenue_extraction_fresh_replay import block_sockets; import pytest; sys.addaudithook(block_sockets); raise SystemExit(pytest.main(['-q', '-p', 'no:cacheprovider', 'tests/test_bdx_qualification_review.py']))"
```

All six focused checks passed with sockets blocked. Type checking passed for
88 source files.
