# Model-led annual revenue statements

[Issue #121](https://github.com/kcinimod/frag/issues/121) moves statement and
row interpretation into the model-assisted candidate. The candidate gives
the model original table text, captions and neighboring blocks in source order.
Structured Inline XBRL revenue concepts, issuer, dimension and date checks
identify rows to consider. The model identifies the primary consolidated
statement and its total. Python checks that the claimed title belongs to
the supplied statement context, that the label sits on the selected row
before its amounts, and that only one statement claim survives. A second
model request checks whether the cited title governs that table and the
cited row reports its full revenue total.

## Development check

Compare the #120 search and row gate with the new model statement and row
claims on the same preserved CrowdStrike and Dollar Tree 10-Ks, questions,
and Qwen weights. Keep period interpretation, monetary checks, disclosure
assessment, planning, and citation reopening fixed. Compare original table,
row, and cell locators and whether the normal lookup answers or reports an
evidence gap. Use separately labeled synthetic wording and structured-context
controls to check the lookup boundaries. Replay the saved requests and replies
offline. This verifies the #121 slice for the opened filings. The adoption
decision belongs to [#124](https://github.com/kcinimod/frag/issues/124).

| Original 10-K | Source-backed fiscal year | Prior search and candidate cell | Candidate amount |
| --- | --- | --- | --- |
| CrowdStrike | FY2025 | Table 28, row 7, cell 2 | USD 3,953,624,000 |
| Dollar Tree | FY2024 | Table 31, row 6, cell 3 | USD 17,578,500,000 |

The live Qwen3-4B-Instruct-2507 Q4_K_M candidate used two statement requests
per filing, compared with six table and row requests per filing in the
[#120 baseline](../model-periods/README.md). Both candidates linked the two
current observations and four comparative observations. Both current-year
lookups showed an applicable-disclosure gap with original title, label, cell,
and fiscal-year naming evidence.

Authored-reply controls check ServiceNow's original “Consolidated Statements
of Comprehensive Income” (table 39, row 7, cell 2) and The Buckle's original
“SALES, Net of returns and allowances” (table 14, row 6, cell 3). The controls
also exercise a synthetic title and label, a citation to a label on another
row, a navigation block as a title, a revenue component instead of the total,
a mixed quarter/year row, and segment and geography notes. Meta's segment
and geography notes have structurally eligible totals and reach the model's
second check. The verified-answer control uses Autodesk's original
statement and disclosures with a synthetic fiscal-year naming passage. It
returns USD 6,131,000,000 from table 33, row 10, cell 2.

This slice requires supported tagged annual revenue amounts across the row.
It withholds on conflicting claims and on tables whose prompt exceeds the
size limit. Statement eligibility and title placement are model judgments
subject to original text and structured context checks.

## Reproduce offline

Run from the repository root. The candidate and baseline use the same
[original input archive](../model-periods/inputs.zip). The [retained live
record](live-run.json.gz) has SHA-256
`8728636e95575a884c4e73d15e375c8e29381b8cbbc38f4e514dccaade527b5e`.
The replay blocks Python sockets, compares every model request, and checks
the resulting record byte for byte. The recorded runtime uses Python
3.12.14 and zlib 1.3.2.

```powershell
$output = Join-Path build ('issue121-replay-' + [guid]::NewGuid())
.venv/Scripts/python.exe scripts/lookup_model_periods.py $output `
    --inputs artifacts/phase06/model-periods/inputs.zip `
    --inputs-sha256 97857029f28dfb02c95d55c1c5bbe09064575ed7e61f8e3043a2db326d99996d `
    --model-statements --replay artifacts/phase06/model-statements/live-run.json.gz
```
