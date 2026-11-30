# TJX and Ross Stores fiscal-calendar evidence

The standalone rules extractor reproduced the six reviewed #66 revenue
cells, including their fiscal labels, reporting intervals, amounts,
currency, scale, scope, and original value locators. It reconciled each
period with the original accounting-policy paragraph and the revenue
cell's inline XBRL context.

| Filing | Exact revenue mappings | Calendar requirements resolved | Verified facts | Remaining evidence gaps |
| --- | ---: | ---: | ---: | --- |
| TJX | 3/3 | 3/3 | 0/3 | Statement issuer, applicable notes, supplied company conflict, comparison compatibility |
| Ross Stores | 3/3 | 3/3 | 0/3 | Statement issuer, applicable notes, comparison compatibility |

Both standalone results stop at `verification_gap`. The supplied company
conflict for TJX reflects the #66 manifest metadata used in the replay.
The comparison compatibility gap applies to the result as a whole.

| TJX fiscal year | Ross fiscal year | Start | End | Weeks |
| --- | --- | --- | --- | ---: |
| 2023 | 2022 | 2022-01-30 | 2023-01-28 | 52 |
| 2024 | 2023 | 2023-01-29 | 2024-02-03 | 53 |
| 2025 | 2024 | 2024-02-04 | 2025-02-01 | 52 |

Each supported observation carries the half-open original span under
`locators.fiscal_calendar`. The TJX span opens at line 8, character 1259802.
The Ross Stores span opens at line 8, character 824765. Both positions are
one-based in the decoded original HTML.

The #70 repair records now include the updated standalone baseline so the
current offline replay can compare the complete output. All four records
replayed exactly. The saved model inputs, proposals, retry outputs, and
timings retain the original #70 measurements. The original records are
available at `2a65430`.

Run from the repository root with the project Python environment in
Windows PowerShell.

~~~powershell
.venv/Scripts/python.exe -m pytest -q tests/test_fiscal_calendar_revenue.py
~~~

The tests block sockets, check both original hashes, and compare each
observation with the pinned #66 review after extraction. Synthetic mutations
cover missing and ambiguous disclosures, conflicting labels and week
counts, and an inconsistent inline XBRL start. Home Depot still yields
three verified observations through the same standalone entry point.

[Issue #71](https://github.com/kcinimod/frag/issues/71) ·
[Reviewed extraction baseline](EXPANDED_EXTRACTION_BASELINE.md)
