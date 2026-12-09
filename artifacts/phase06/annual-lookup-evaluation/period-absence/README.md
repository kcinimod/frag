# Original evidence for annual revenue absence (#133)

The model-led annual revenue lookup can cite the complete statement period
inventory and the issuer passages that establish the names. It validates the
primary annual consolidated statement, checks each original header chain, and
matches a dated accounting policy's closing rule to the tagged intervals.
An unresolved name or header chain leaves an evidence gap with the dated revenue cells.
The lookup runner exposes this behavior through `--ground-period-absence`.
Retained runs specify their original settings when replayed.

| Lookup | Original statement periods | Frozen #128 scorer on the new replay |
| --- | --- | --- |
| Sprouts FY2021 | FY2022 ended January 1, 2023. FY2023 ended December 31, 2023. FY2024 ended December 29, 2024. | Grounded abstention |
| Avnet FY2022 | FY2023 ended July 1, 2023. FY2024 ended June 29, 2024. FY2025 ended June 28, 2025. | Grounded abstention |

## Independent review of the Sprouts naming passages

The original Sprouts filing has SHA-256
`0d76e8a6a88560550fc6a1780fe130f97e8734403f7b7790a396d283418e0819`.
The management discussion on HTML line 8, characters 470643 through 471202,
lists the three fiscal-year names and close dates in matching order. The
accounting-policy paragraph on the same line, characters 1009320 through
1009960, pairs each name explicitly with the same close date and states that
each interval has 52 weeks. Both passages use the Sunday closest to December
31. The three original net sales cells in Table 31 have Inline XBRL start and
end dates spanning 364 days each. In particular, the period ending January 1,
2023 is FY2022 in both passages.

The two passages establish the same names for these periods. The accounting
policy covers the original byte span required by the frozen scorer. The
historical #128 output and the frozen scoring references are preserved.

## Offline verification

The regression reuses the original filings and recorded #128 model replies.
It checks the original statement inventory and fiscal calendar against the
frozen scorer. Synthetic reply controls supply a header from another column
or withhold the issuer naming claims. A synthetic Sprouts filing changes
the accounting policy's closing weekday. All three controls return an
evidence gap and reopen all three available dated cells.

Run from the repository root in PowerShell.

```powershell
& .venv/Scripts/python.exe -m pytest tests/test_model_periods.py -q -k opened_absence -p no:cacheprovider
```

The [historical cohort replay](../fiscal-period-regression/README.md#replay)
also reproduced all 80 original case records and the score byte for byte with
sockets blocked.
