# Annual interval heading evidence (#126)

Authored interval replies linked all nine reviewed annual observations through
the candidate lookup. The retained `e9f3224` lookups linked zero of these
intervals. The lookup reopened each observation's original revenue cell,
annual heading, and date or year cell.

| Filing and lookup | Pinned intervals | Authored intervals | Exact fiscal-year links |
| --- | ---: | ---: | ---: |
| Sprouts FY2024 | 0/3 | 3/3 | 0/3 |
| Wingstop FY2024 | 0/3 | 3/3 | 0/3 |
| Becton Dickinson FY2025 | 0/3 | 3/3 | 0/3 |

The fiscal-year flow replayed the retained naming replies. All three lookups
withheld the numeric answer. The score records zero incorrect fiscal-year
links and zero incorrect or unsupported numeric answers. It lists each
observation's interval, expected fiscal year, accepted source locations, and
remaining evidence gap. [Offline score](authored/score.json)

The tests exercise neighboring columns, a displayed date that disagrees with
Inline XBRL, a missing governing heading, an unrelated caption substituted for
the shared heading, and reversed citations. Each rejected claim preserves the
dated cell and gives a specific gap.
An Avnet regression control keeps all three original chains when the new
request makes no nomination and the retained chains pass validation.

## Replay

Run from the repository root in PowerShell with locked Python 3.12.14 and
zlib 1.3.2. The replay blocks sockets and compares the three retained cases
and the score byte for byte.

```powershell
$python = '.venv/Scripts/python.exe'
$artifact = 'artifacts/phase06/annual-lookup-evaluation/interval-headings'
$replay = Join-Path build ('interval-heading-replay-' + [guid]::NewGuid())
& $python scripts/compare_interval_headings.py $replay --replay "$artifact/authored"
& $python -m pytest -q tests/test_model_periods.py -k annual_header_chain
```

The authored run preserves new requests and replies alongside the pinned
statement, row, and naming requests. Becton Dickinson reaches the monetary
stage for the first time in this comparison. Its authored reply leaves
currency and scale unresolved.

## Live comparison

The [brief](BRIEF.md) is pending agreement. The authored results verify the
lookup and citation path. Live model recovery remains to be measured with
the pinned weights and runtime.
