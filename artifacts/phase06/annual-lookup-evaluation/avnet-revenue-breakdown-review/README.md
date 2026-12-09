# Avnet rounded revenue breakdown review (#149)

The Avnet FY2023–FY2025 annual revenue lookups retain the cited consolidated
observation and stop at applicable-note verification. The original disclosures
show operating segment and geographic breakdowns at a presentation precision
of USD 0.1 million. Both breakdowns agree with the consolidated observation
at that precision. A complete breakdown at the exact statement precision
remains an evidence gap for all three years.

## Original cells and tie-outs

Table 43 is the consolidated statement of operations. The displayed
`(Thousands, except per share amounts)` caption at `44:12409` and
the original USD tags (scale `3`, decimals `-3`) establish the precision
of the reported sales cell. The annual caption at `44:8081` governs the
individual close and year headers. Note 16 at `71:2414` presents the segment
and geography disclosures.

| FY | Original annual interval | Table 43 exact sales (USD) | Table 80 segment sales (USD millions) | Rounded total minus exact sales |
| --- | --- | --- | --- | ---: |
| 2023 | 2022-07-03 through 2023-07-01 | 26,536,881,000 at `44:15537` | 24,802.6 + 1,734.3 = 26,536.9 | +19,000 USD |
| 2024 | 2023-07-02 through 2024-06-29 | 23,757,129,000 at `44:14540` | 22,160.0 + 1,597.1 = 23,757.1 | −29,000 USD |
| 2025 | 2024-06-30 through 2025-06-28 | 22,200,754,000 at `44:13541` | 20,755.0 + 1,445.8 = 22,200.8 | +46,000 USD |

The segment rows are Electronic Components and Farnell. Note 16 explains
that both groups operate across the three major geographic regions at
`71:2575`. The segment amount contexts use the same
`srt:ConsolidationItemsAxis` operating-segments member and distinct
`us-gaap:StatementBusinessSegmentsAxis` members. The segment total's
context is undimensioned. Table 80 prints a `(Millions)` caption at
`72:16897`. Its sales cells share the statement's USD unit and issuer,
start, and end context fields. Their scale is `6` and their decimals
attribute is `-5`. The paragraph at `71:9306` describes which metrics
management monitors. The tabular amounts supply the disaggregation.

| FY | Electronic Components | Farnell | Rounded segment total | Rounded regional total | Rounded country total |
| --- | --- | --- | --- | --- | --- |
| 2023 | `72:23533` | `72:28002` | `72:31923` | `72:174869` | `73:50265` |
| 2024 | `72:22391` | `72:26662` | `72:30843` | `72:173731` | `73:49260` |
| 2025 | `72:21248` | `72:25321` | `72:29762` | `72:172592` | `73:48254` |

The Americas, EMEA, and Asia rows (45–47) in Table 80 are on the independent
`srt:StatementGeographicalAxis`. They sum to the same rounded total
each year. Their FY2023 values are 6,807.7, 9,229.4, and 10,499.8. The
FY2024 values are 5,919.2, 8,395.0, and 9,442.9. The FY2025 values are
5,300.0, 6,409.6, and 10,491.2. The amounts are in USD millions.
Table 81 introduces sales by country at `73:4118` and prints millions
at `73:14664`. The foreign subtotal plus United States (rows 13–14) supports a
separate rounded geographic tie-out for each year. Each breakdown
describes the same total along its own axis. Combining region and segment
components would count overlapping revenue.

No reviewed same-scope, same-period source supplies a complete
disaggregation at the statement's precision. The exact gate requires a
same-period consolidated disclosure total equal to the statement amount
after normalization and original components on a single breakdown axis
that reconcile to that total. A separate rounding policy would need
to define rounding bounds for the total and each component, tie-breaking,
and how to verify one complete, non-overlapping axis while retaining the
precise statement total. A single disclosure value printed at USD 0.1
million represents a half-unit of USD 50,000 on either side before any
tie rule. Two independently rounded components can introduce up to
USD 100,000 of aggregate uncertainty. This review leaves the exact
reconciliation rule in effect. [Preserved SEC filing](https://www.sec.gov/Archives/edgar/data/8858/000000885825000028/avt-20250628x10k.htm)

## Offline lookup

The original requests, replies, and per-year records are in the retained
[#141 captures](../interval-and-name-repair/captures.zip). The targeted
replay reproduces all four Avnet outcomes and reopens all nine emitted
citations per FY2023–FY2025 case. Its per-lookup discovery is fresh, so
only the cache reuse flag differs for the original FY2023 and FY2024
records. The frozen recognition, consolidation scope, and gross-versus-net
coverage remains credited in all three cases. FY2022 retains its grounded
absence and reopens the complete statement inventory and three issuer
naming citations.

The [focused negative record](rounded-control.json.gz) uses the same
original FY2025 filing and query and the normal lookup's wide disclosure
scan. Authored model replies support the original accounting policies
and try to credit both Table 80 segment components as an exact breakdown.
The lookup reopens the attempted breakdown and correctly withholds the
numeric answer at the exact total check.

From the dedicated ticket or integration worktree under the project's
`build` directory, run the eight checks with sockets blocked.

```powershell
$env:PYTHONPATH = (Resolve-Path src).Path
../../.venv/Scripts/python.exe -B -c "import sys; sys.path.insert(0, 'artifacts/phase06'); from revenue_extraction_fresh_replay import block_sockets; import pytest; sys.addaudithook(block_sockets); raise SystemExit(pytest.main(['-q', '-p', 'no:cacheprovider', 'tests/test_avnet_revenue_breakdown.py']))"
```
