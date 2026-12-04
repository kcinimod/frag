# Annual revenue mapping with share exceptions

Issue #106 recovered all nine independently reviewed annual mappings in both
the rules-only arm and the candidate arm using the saved #104 search replies.
Each mapping matches the original physical cell, displayed amount, normalized
amount, fiscal year and interval, currency, scale, and consolidated scope.
The case records include the reopened amount, fiscal header, monetary caption,
visible currency evidence, and Inline XBRL currency measure and fact.

| Filing | Recovered fiscal years | Governing monetary unit | Exact in each arm |
| --- | --- | --- | ---: |
| Lyft | FY2022–FY2024 | USD thousands | 3/3 |
| Uber | FY2022–FY2024 | USD millions | 3/3 |
| Workday | FY2023–FY2025 | USD millions | 3/3 |

| Measure | #104 rules | #106 rules | #104 candidate | #106 saved-reply candidate |
| --- | ---: | ---: | ---: | ---: |
| Exact annual mappings | 21/36 | 30/36 | 18/36 | 27/36 |
| Issuers with all three years mapped | 7/12 | 10/12 | 6/12 | 9/12 |
| Supported numeric answers | 0/36 | 0/36 | 0/36 | 0/36 |
| Grounded absences | 1/4 | 1/4 | 1/4 | 1/4 |
| Incorrect or unsupported numeric answers | 0/40 | 0/40 | 0/40 | 0/40 |

The recovered facts remain provisional pending fiscal-calendar or applicable
disclosure verification. Both arms grounded the Nike FY2022 absence. This is
a replay on the opened cohort using recorded model replies. The sealed #104
measurement remains the historical result.

[Before-and-after case records](results.json.gz) ·
[Historical #104 measurement](../fresh-live-lookup/measurement/README.md)

## Offline replay

From the repository root in Windows PowerShell, use the locked Python
environment and the preserved archives at their
[custody paths](../fresh-live-lookup/README.md). The runner verifies the
archives and #104 run hashes, blocks sockets, checks every recorded candidate
request against the current request, and scores both arms against the
independent reference.

```powershell
$out = Join-Path build ('monetary-caption-mapping-' + [guid]::NewGuid())
$retained = 'artifacts/phase06/monetary-caption-mapping/results.json.gz'
.venv/Scripts/python.exe artifacts/phase06/monetary_caption_replay.py $out
if ($LASTEXITCODE -ne 0) { throw 'Annual revenue mapping replay failed' }
if ((Get-FileHash "$out/results.json.gz").Hash -ne (Get-FileHash $retained).Hash) {
    throw 'Annual revenue mapping results differ'
}
```

Two offline runs produced the same SHA-256,
`2c4b62634031c3e83b77911ca4a217758c23d664500e4449ae43784693993f6d`.
The five retained #98 and #99 caption regression reports also reproduced
byte for byte with the [caption replay](../ORIGINAL_CELL_CAPTION_SCOPE.md).
