# Whole-filing annual revenue lookup on opened filings

[#108](https://github.com/kcinimod/frag/issues/108) qualifies the opened portion
of the [#107 experiment](https://github.com/kcinimod/frag/issues/107).
The baseline is the #106 verifier and its saved question-driven search replay.
The candidate changes evidence discovery to a single, document-order model
scan per filing. It uses the same originals, standalone lookup, original
evidence checks, model weights, and independent references. The comparison
checks exact physical cells, annual labels and intervals, displayed and
normalized values, scope, currency, scale, supported disclosures, grounded
absences, incorrect or unsupported answers, and reuse. Results inform whether
the candidate is ready to freeze for a separate issuer-disjoint measurement.

## Opened results

The local model completed all 383 chunks across the five original filings.
The ledger covered 12,437 primary source entries. It records 159 completed
chunks with empty nominations and zero failed or skipped chunks in the final
capture. The largest rendered chat prompt used 3,426 tokens. With 320 tokens
reserved for generation, it fit the 8,192-token context.

| Filing | Fiscal years asked | Completed chunks | Exact mappings | Standalone outcome |
| --- | --- | ---: | ---: | --- |
| [Lyft](LYFT.json.gz) | 2022?2024 | 95 | 3/3 | Provisional, fiscal calendar verification |
| [Uber](UBER.json.gz) | 2022?2024 | 102 | 3/3 | Provisional, fiscal calendar verification |
| [Workday](WDAY.json.gz) | 2023?2025 | 56 | 3/3 | Provisional, fiscal calendar verification |
| [Nike](NKE.json.gz) | 2022 | 60 | | Grounded absence |
| [Autodesk](ADSK.json.gz) | 2025 | 70 | 1/1 | Provisional, applicable disclosure evidence |

The original-citation audit matched all nine #106 physical cells and fiscal
headers and reopened the governing captions and USD currency evidence.
Lyft, Uber, and Workday each reused one filing scan for three separate annual
questions. Nike's original consolidated statement inventory supported the
FY2022 absence. The revised chunk containing its revenue disclosure table
retained the original Note 14 heading from an earlier table.

The previously verified Autodesk FY2025 lookup mapped the original cell but
lost its supported answer. The scan located and supported consolidation and
recognition. It left gaps for the sales model, acquisition, disaggregation,
and hedge disclosures. Overall, the candidate emitted zero incorrect or
unsupported numeric answers. Autodesk's regression means this candidate
does not meet the parent experiment's preservation criterion for freezing.

The [per-case score](score.json.gz) retains each outcome, first gap, and
reopened evidence. The five ledgers and score replayed byte for byte with
sockets blocked. The score's SHA-256 is
`1a0c6974e1b2114e0eba48c634f038de3a7ff6b139de7540ff11a88bb3f8e787`.

### Capture and review

The [initial Nike prompt check](pilot.json.gz) retained the first response
that hit the generation limit and the coverage totals from that attempt.
The bounded response grammar resolved the truncation in the full capture.
Independent review identified a note heading that was stored in a table row.
An intermediate revision carried that heading forward but also misclassified
a contents row as a notes section, which led Workday to nominate the wrong
revenue row. The final plan distinguishes an actual note heading from a
contents entry with a page number. Workday again nominated the reviewed row.
Tests exercise both layouts, split statement context, original citation
reopening, a foreign caption, failed and oversized chunks, and missing or
conflicting disclosures.

The [initial full capture timings](initial-wall-seconds.json),
[review recapture timings](review-wall-seconds.json), and
[final recapture timings](wall-seconds.json) record measured wall seconds
per filing. The recaptures reused completed replies only when the original
hash, model settings, and full request matched. The
[review reuse record](review-reused-requests.json) and
[final reuse record](reused-requests.json) give counts and prior ledger hashes.
The final plan used 330 earlier replies and made 53 new model requests.
The score records token usage for every response in the final plan.

## What the scan records

The runner inventories visible paragraphs, original table rows, and wrapped
and unwrapped text from the preserved HTML. It packs complete rows and
paragraphs into a UTF-8 budget of 7,000 bytes within the 8,192-token runtime
context. Repeated text retains the identifier of its original location.
Statement splits carry the heading, monetary declarations, and fiscal headers.
Note splits carry the section heading and any associated table continues
between rows. Original Inline XBRL definitions are indexed once per inventory
and identified by a digest. Their physical cell references are resolved by the
original verifier.

Every primary inventory ID belongs to exactly one chunk. The ledger includes
each chunk's primary and repeated context IDs, attempt status, exact chat
request and returned response, and nominated IDs. A region whose entry and
context exceed the budget is marked skipped. A transport or response failure
is retained as a failed attempt. A completed empty nomination counts as
scanned. The opened run uses one attempt per chunk. Lookup takes each filing's
scan once and passes the same verified evidence to each requested fiscal year.
An incomplete scan retains a provisional mapping where one was available and
withholds a numeric answer and a grounded absence.

The verifier resolves candidate rows and checks the original monetary and
fiscal context. A model-proposed header or scale only confirms a link where
the original verifier identifies its locator as governing the observation.
Disclosure nominations open their original spans. The verifier checks
applicability to the issuer, scope, and reporting period and retains any gap.
The scoring step reads the independent reference separately from capture.

## Offline replay on Windows

From the repository root, use the locked environment and the original #103
archives under the [custody paths](../fresh-live-lookup/README.md). The opened
Autodesk original comes from the existing Phase 6 runner fixture. Offline
replay blocks sockets before loading original bytes or reading model replies.
Each rebuilt request must match the retained request and every per-filing
ledger must reproduce byte for byte.

```powershell
$retained = 'artifacts/phase06/whole-filing-lookup'
$out = Join-Path build ('whole-filing-lookup-' + [guid]::NewGuid())
.venv/Scripts/python.exe artifacts/phase06/whole_filing_lookup.py $out --replay $retained
if ($LASTEXITCODE -ne 0) { throw 'Whole-filing replay failed' }
.venv/Scripts/python.exe artifacts/phase06/score_whole_filing_lookup.py $out "$out/score.json.gz"
if ($LASTEXITCODE -ne 0) { throw 'Whole-filing score failed' }
if ((Get-FileHash "$out/score.json.gz").Hash -ne (Get-FileHash "$retained/score.json.gz").Hash) {
    throw 'Whole-filing score differs'
}
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_whole_filing_lookup.py
```

Omit `--replay $retained` and use a new output directory for live capture with
the pinned local Qwen3-4B Q4_K_M weights and llama.cpp build in
`settings.json`. The live runner binds only to localhost and verifies the
model and runtime hashes before sending requests.
