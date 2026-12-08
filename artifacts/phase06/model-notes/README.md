# Model-led applicable notes

[Issue #123](https://github.com/kcinimod/frag/issues/123) adds disclosure
discovery and applicability to the annual revenue candidate.

## Development check

Check whether the candidate retains the established annual statement cells
and produces supported answers or specific evidence gaps on the same
CrowdStrike and Dollar Tree 10-Ks used in #122. Use the #122 result as
the baseline. Keep the archive, lookup questions, runtime, weights,
and statement, period, and monetary interpretation fixed. Change the
disclosure path to original-span discovery and observation-specific review
with the local model. Record changes in status, cited passages, discovery
and review requests, and unresolved requirements. Use labeled offline controls
to check missing, conflicting, wrong-period, wrong-scope, and conflicting
amount evidence. This development check verifies the candidate and informs
the #124 inventory audit.

The candidate scans visible text and table cells in original order. Each
review receives the requested observation and reopens its nominated source
passages in bounded batches. Other periods in the statement retain their
provisional facts. A supported breakdown requires a cited component amount,
the governing annual header, and a tagged total matching the observation's
original period, issuer, scope, currency, and amount.

## Live comparison with #122

The candidate reused the live Qwen3-4B-Instruct-2507 Q4_K_M statement,
period, and monetary replies and preserved all six original annual
observation links. Discovery processed 60 batches for CrowdStrike and
43 for Dollar Tree. The model finished 37 and 22 of those requests,
respectively. The runner retained the completed replies and recorded
incomplete requests as disclosure evidence gaps. Review processed the
519 and 278 nominated sources in original order for the requested fiscal
years.

| Lookup | #122 baseline | Candidate | Completed review batches | Original disclosure citations reopened on the evidence gap |
| --- | --- | --- | ---: | ---: |
| CrowdStrike FY2025 | Evidence unavailable | Evidence unavailable | 9/15 | 109 |
| Dollar Tree FY2024 | Evidence unavailable | Evidence unavailable | 6/8 | 84 |

Neither run returned a numeric answer for these originals. Incomplete
discovery and review calls left evidence gaps in both cases. Neither case
established the required consolidated breakdown. The reopened passages
show the evidence the candidate considered, including passages tied to
unresolved or conflicting claims.

The [retained run](live-run.json.gz) combines the saved upstream and
discovery replies with the live bounded-review replies. The
[PowerShell replay](../../../README.md#phase-6-applicable-note-replay)
blocked sockets and reproduced it byte for byte. Its SHA-256 is
`7bdbf9530baa31588b9ba44aad6f469f648338c14dd90aab35ced740e59ad666`.

## Disclosure controls

The normal candidate lookup exercises a labeled synthetic derivative of the
preserved Autodesk 10-K with authored model replies. The prior disclosure
path and the candidate both return USD 6,131,000,000 on the positive control
and open the same statement cell. The candidate opens its own nominated
policy passages, reconciliation heading, annual header and total cell.
The candidate also withholds the amount after a failed discovery batch or
an invalid reference.

| Control | Earlier recovery and fixed-evidence results | Candidate lookup with authored replies |
| --- | --- | --- |
| Missing required evidence | #115 withheld its missing-disclosure controls | Withheld when the consolidation policy has no support |
| Conflicting basis | #115 withheld its conflicting disclosure control | Withheld on the cited revenue basis conflict |
| Wrong year in the reconciliation | Fixed-evidence Python and Qwen withheld | Withheld even when the model claims support and the tagged total matches |
| Regional Inline XBRL context | Fixed-evidence Python withheld and Qwen claimed support | Withheld even when the model claims support and the displayed amount matches |
| Conflicting reconciliation amount | Fixed-evidence Python withheld and Qwen claimed support | Withheld even when the model claims support for the selected cell |

The #115 replay reproduced all four saved gzip files from its historical
checkout. Applicability recovered six of the ten target lookups. The
fixed-evidence replay reproduced 25 of 25 required disclosure group-years
for Python and 13 of 25 for Qwen. The earlier controls use Gilead, Hershey
and KLA filing evidence. The Autodesk derivatives test the corresponding
failure modes with the same statement observation held fixed.
[Prior disclosure recovery](../disclosure-recovery/README.md)
[Fixed-evidence comparison](../disclosure-verifier-comparison/README.md)

Run the candidate controls from the repository root in PowerShell.

```powershell
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_model_periods.py -k 'citations and notes'
```
