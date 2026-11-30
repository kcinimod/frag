# TJX and Ross Stores statement issuer evidence

The standalone rules extractor resolved all six statement issuer requirements
on the hash-pinned #66 originals with sockets blocked. The independent #66
review supplies the expected revenue cells and values. The #71 fiscal periods
and original fiscal-calendar locators still reproduce for all six observations.

| Filing | Fiscal years | Exact revenue mappings | Issuer requirements resolved | Verified facts | Remaining gaps |
| --- | --- | ---: | ---: | ---: | --- |
| TJX | 2023–2025 | 3/3 | 3/3 | 0/3 | Applicable notes, comparison compatibility |
| Ross Stores | 2022–2024 | 3/3 | 3/3 | 0/3 | Applicable notes, comparison compatibility |

| Filing | Cover registrant | Statement issuer evidence |
| --- | --- | --- |
| TJX | Line 8, character 204108 | Line 8, character 999673. The company caption above the consolidated statements of income. |
| Ross Stores | Line 8, character 67859 | Line 8, character 1280119. The audit opinion names Ross Stores and identifies the consolidated statements of earnings by all three displayed fiscal year ends. |

The one-based coordinates index the decoded originals. Revenue citations reopen
the cover and the associated statement issuer evidence. The observation retains
its revenue cell locator, raw and normalized amounts, currency, scale, scope,
and annual interval. The pinned TJX spelling `TJX COMPANIES INC /DE/` agrees
with the names on the cover and statement caption and with the cover's
Delaware incorporation disclosure. The same citation opens that disclosure
at line 8, character 205045.

Run the offline review from the repository root in Windows PowerShell.

~~~powershell
.venv/Scripts/python.exe -m pytest -q tests/test_fiscal_calendar_revenue.py tests/test_verification_workflow.py tests/test_filing_repair.py tests/test_revenue_selection.py tests/test_target_revenue.py
~~~

The tests reopen both original issuer locators for each observation.
Labeled synthetic controls exercise missing, ambiguous, detached, and
contradictory issuer evidence, mismatched audit periods, audit wording
outside the independent auditor's report, a conflicting inline SEC entity,
and supplied company conflicts. The Home Depot control still yields three
verified observations through the same standalone extractor.

All four #70 repair records replayed exactly with sockets blocked after
refreshing the standalone baselines. The saved local model inputs, proposals,
retry outputs, and timings are the original #70 measurements.

[Issue #73](https://github.com/kcinimod/frag/issues/73) ·
[Reviewed extraction baseline](EXPANDED_EXTRACTION_BASELINE.md) ·
[Fiscal-calendar evidence](FISCAL_CALENDAR_REVENUE.md) ·
[Filing repair replay](FILING_REPAIR.md)
