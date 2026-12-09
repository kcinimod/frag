# CAVA and Deckers annual revenue qualifications (#151)

The targeted annual lookup resolved three qualification stops using the original
filings and exact replies in the [#141 repeat capture](../interval-and-name-repair/captures.zip).
The original amounts, annual intervals, issuer naming citations, and all four
frozen required disclosure groups for each observation were preserved. All
80 citations in the three recovered answers reopened from the original filings.

| Lookup | Original annual interval | Consolidated revenue | Statement value locator | Final result |
| --- | --- | ---: | --- | --- |
| CAVA FY2024 | 2024-01-01 through 2024-12-29 | $963,713,000 | Table 23, row 7, cell 3, `8:905230` | Supported answer |
| Deckers FY2023 | 2022-04-01 through 2023-03-31 | $3,627,286,000 | Table 77, row 4, cell 11, `8:1147146` | Supported answer |
| Deckers FY2024 | 2023-04-01 through 2024-03-31 | $4,287,763,000 | Table 77, row 4, cell 7, `8:1146145` | Supported answer |

## Original passages and their scope

| Passage | Original evidence | Applicability to the requested observation |
| --- | --- | --- |
| CAVA deferred tax asset valuation allowance, `8:1308571` | Note 7, Income Taxes, evaluates future taxable income and releases an $83.7 million valuation allowance. The neighboring provision table is also scoped to income taxes. | This affects the income tax provision and deferred tax asset valuation. Reported consolidated revenue and its recognition basis have separate evidence. |
| Deckers reportable segment recast, `8:1420616` | The issuer identifies its former operating segments and states that it recast prior-period reportable operating segment results after changing that presentation. | This qualifies comparison of reported segment results across periods. The statement amount remains reported consolidated net sales for the selected annual period. |
| Deckers stock split, `8:1421462` and adjacent adjustment explanation `8:1424867` | The passage describes a six-for-one stock split and a change in authorized shares. The following paragraph specifies that the retroactive presentation adjustment applies to share and per-share data. | This affects shares and per-share presentation, including comparisons across periods. Consolidated net sales do not use a per-share basis. |
| Deckers trade receivables allowance, `8:1453364` | The policy describes expected losses against trade accounts receivable and explicitly places additions to the allowance in SG&A expenses on the consolidated statements. | This establishes the receivable valuation and expense treatment. Sales returns and discounts are separate revenue policies. The cited allowance does not reduce the selected net sales amount. |

The application uses original text to limit these decisions to an isolated
qualification passage whose sentences concern the identified independent measure
or segment presentation. A mixed passage or original wording applicable to
consolidated revenue stays in review. The synthetic mixed-stock-split control
substitutes a sentence about a conflicting FY2024 consolidated net-sales
restatement while preserving the other share disclosures and original value
locator. The normal lookup reaches applicable-note review, cites the synthetic
conflict, and withholds the answer there. The synthetic case retains the
original Deckers naming diagnostics, while the already supported issuer naming
and dated statement cell remain available. A second synthetic control appends
a contradictory amount within the same sentence as an authorized-share
statement. The complete sentence must match the narrow share-only wording
before the passage can be ruled inapplicable. A third synthetic control
adds a contradictory consolidated amount within the reportable segment
recast. Both continue to withhold the amount.

The original cases and three synthetic negatives in [cases.json.gz](cases.json.gz)
retain the requests, replies, decisions, results, and citation excerpts.
Original filing bytes and hashes are in [custody.zip](../custody.zip). The
synthetic cases use authored conflict replies with original replies reused for
the other decisions. CAVA FY2022 and FY2023 and Deckers FY2025 replay from
the #141 capture with the same answers and reopened citations. The one-question
controls use a fresh original note-discovery cache.

## Offline replay

Run from the checkout containing this change in PowerShell, after the project's locked dependencies are available.

```powershell
.venv/Scripts/python.exe -B -c "import sys; sys.path.insert(0, 'artifacts/phase06'); from revenue_extraction_fresh_replay import block_sockets; import pytest; sys.addaudithook(block_sockets); raise SystemExit(pytest.main(['-q', '-p', 'no:cacheprovider', 'tests/test_annual_qualification_scope.py']))"
```

Expect three newly supported answers, three preserved supported answers, and
three withheld synthetic controls. No live model requests are used.
