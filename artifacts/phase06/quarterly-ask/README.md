# Original quarterly revenue verification inputs

These files preserve the original SEC HTML bytes compressed with gzip. The expected amounts were checked against the displayed revenue cell, the original headings, and the dimensionless Inline XBRL reporting interval. The six-month NVIDIA figure and Graybar's prior-year fourth quarter provide adjacent-period controls.

| Issuer and requested period | Original | Reporting interval | Expected reported consolidated revenue | Adjacent control |
| --- | --- | --- | --- | --- |
| NVIDIA, Q2 FY2024 | [10-Q filed August 28, 2023](https://www.sec.gov/Archives/edgar/data/1045810/000104581023000175/nvda-20230730.htm) | 2023-05-01 through 2023-07-30 | USD 13,507 million, original table 8 revenue row | USD 20,699 million covers six months |
| Graybar Electric, Q4 FY2020 | [FY2020 10-K](https://www.sec.gov/Archives/edgar/data/205402/000020540221000006/c402-20201231x10k.htm) | 2020-10-01 through 2020-12-31 | USD 1,851.6 million, original table 75 net sales row | USD 1,816.7 million is the prior-year quarter in table 76 |

Original SHA-256 hashes:

- `nvda-20230730.htm` — `758308f64946008b2e4e0fc8bec25d1bcd31cd4f85fc08b3597aa42a3d2a73fa`
- `c402-20201231x10k.htm` — `0f956165ee5a5f0a445150cbbb47a0af47e70d490550d138aa7d49fb1b8509ed`

## Replay and check in Ask

The offline tests use preserved HTML and mock SEC transport for cold and saved filing lookups. They reopen the citations from the browser API and replay the CLI record against the original. Run from the Ask worktree in PowerShell with the repository virtual environment installed.

```powershell
$env:PYTHONPATH = (Resolve-Path src).Path
$python = (Resolve-Path ../../.venv/Scripts/python.exe).Path
& $python -B -m pytest -q -p no:cacheprovider tests/test_quarterly_intent.py tests/test_quarterly_acquisition.py tests/test_quarterly_revenue.py tests/test_quarterly_ask.py
```

In Ask, enter `NVIDIA Q2 FY2024 revenue` or `NVIDIA revenue in the second fiscal quarter of FY2024`. The verified answer should show Q2, the May 1 through July 30 interval, and a link to the original statement cell. Repeat the lookup to check the saved-filing trace. Enter `nvidia and amd fy2024 revenue` to check issuer clarification. Reply `AMD` and inspect the resolve stage to verify that the new request retained FY2024. [Approved spec and tickets](https://github.com/kcinimod/frag/issues/202)
