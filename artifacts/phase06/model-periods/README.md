# Annual fiscal-year naming replay

The candidate in [issue #120](https://github.com/kcinimod/frag/issues/120)
runs the question-driven table and row search, interprets annual period headers
and fiscal-year names, and passes the original observations through disclosure
assessment and the annual revenue answer gate.

| Original filing | Tagged interval | Issuer name | Original revenue cell | Cover fiscal focus |
| --- | --- | --- | --- | --- |
| [CrowdStrike](https://www.sec.gov/Archives/edgar/data/1535527/000153552725000009/crwd-20250131.htm) | 2024-02-01 through 2025-01-31 | FY2025 | Table 28, row 7, cell 2 | 2024, discrepancy recorded |
| [Dollar Tree](https://www.sec.gov/Archives/edgar/data/935703/000093570325000015/dltr-20250201.htm) | 2024-02-04 through 2025-02-01 | FY2024 | Table 31, row 6, cell 3 | 2024 |

The live Qwen3-4B-Instruct-2507 Q4_K_M run linked both current periods and
all four comparative periods. Each filing used six table and row requests and
two period claim requests. Both lookups returned an applicable-notes evidence
gap with the original naming and amount citations. The numeric answer gate
still requires verified applicable notes.

Python binds model-approved naming passages to the selected row with original
date tokens and tagged intervals. A passage can pair one year and date or
list names and dates in corresponding order. The model decides whether the
passage explicitly defines those pairs. The candidate also accepts an explicit
fiscal-year name in its own column. It requires enough original evidence to
establish the annual date, and withholds a name if admissible sources disagree
or the interval is unresolved. Date-free naming conventions and proof of
absence remain outside this candidate's evidence coverage.

The [original inputs](inputs.zip) include the two unmodified SEC HTML files
and a manifest with individually pinned source hashes. The
[live record](live-run.json.gz) contains the model fingerprint, requests,
replies, validation outcomes, original locators, and reopened excerpts.
Its SHA-256 is
`9fb7c64c597267ada9bdc81f409cc4a1090ca14b3ec041bac8664effbd1f9281`.

## Reproduce offline

Run from the repository root with the locked environment. The replay blocks
Python sockets and checks the result byte for byte. The recorded runtime uses
Python 3.12.14 and zlib 1.3.2.

```powershell
$output = 'build/issue120-replay-' + [guid]::NewGuid()
.venv/Scripts/python.exe scripts/lookup_model_periods.py $output `
    --inputs artifacts/phase06/model-periods/inputs.zip `
    --inputs-sha256 97857029f28dfb02c95d55c1c5bbe09064575ed7e61f8e3043a2db326d99996d `
    --replay artifacts/phase06/model-periods/live-run.json.gz
```

The regression tests also exercise missing names, an inserted synthetic
conflicting definition, unknown references, and a header from the wrong
column.

```powershell
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_model_periods.py
```
