# Issue #111 whole-filing disclosure discovery

The #108 Autodesk scan completed all 70 chunks and located the FY2025 annual statement cell. The first loss was disclosure nomination. The same original supplied the question-driven baseline's verified answer. All offsets below are one-based HTML characters on line 8 of SHA-256 `8f8296f88b288b775baf5f8b312d44201ad339f401493eba726e9d5430e98de1`. End positions are exclusive. [#108 capture](../whole-filing-lookup/ADSK.json.gz) · [#108 score](../whole-filing-lookup/score.json.gz) · [Independent filing review](../AUTODESK_FILING_REVIEW.md)

| Disclosure | Original span and #108 chunk | Model nomination and original verification |
| --- | --- | --- |
| Sales model | 305844–307121 in chunk 4 and 695484–696184 in chunk 33. The adjacent explanation at 696240–697934 is in chunk 34. | None at the first two spans. Chunk 33 used all eight note slots. Nearby selections at 618769 and 696240 reopened and received supported FY2025 verdicts, but the reviewed group remained incomplete. |
| Acquisitions | 2312542–2313045 in chunk 58 and 2355061–2355722 in chunk 59. The acquisition heading was in chunk 58 and carried into chunk 59. | Neither required passage was nominated. Chunk 59 nominated 2350724, which reopened under the FY2024 heading and was inapplicable to FY2025. |
| Disaggregation | Table `T49`, 1745954–1796808 in chunk 53. The table and its rows were visible, with Note 1 carried in from the previous chunk and the disaggregation heading in the body. | The model selected introductory and neighboring paragraphs, including `P8:1745401`. The original linker could not use that paragraph to open `T49`. The verifier withheld the FY2025 breakdown verdict. |
| Hedges | Table `T72`, 2453410–2469333 in chunk 62. The scan carried the derivative instruments heading and included the reclassification row. | The eight note nominations pointed at later paragraphs. The original linker never opened `T72`, so the verifier could not establish whether the hedge reclassification entered FY2025 revenue. |

## Pinned opened variant

**Question and baseline.** Can original-span discovery restore the FY2025 Autodesk answer lost by #108 while preserving its other opened results? Compare against the retained #108 whole-filing ledgers and the scorer's pinned question-driven baseline.

**Changed variable.** Add the `original-spans-v1` discovery policy. It emits a link at the original start of every covered disclosure candidate from the existing filing-text and table-shape retrieval rules, including bounded consolidation and revenue recognition policies. Raw model disclosures remain in the ledger for comparison. Forward only the original-span links to the applicability verifier. The model still nominates the annual row, headers and scale using the same whole-filing requests. Candidate retrieval is issuer-independent and uses no reviewed coordinates or scorer data. The [pre-run SHA-256 record](PINNED_SHA256SUMS) hashes the exact working files on the capture host, including their line endings.

**Fixed inputs.** Use the same five #108 originals, questions, independent references, model and runtime hashes, decoding settings, statement discovery, lookup rules, applicability verifier and scorer.

**Checks and decision.** Run Autodesk first and then the five opened filings. Require a fully cited FY2025 Autodesk answer, the nine #106 mappings, Nike FY2022 grounded absence, complete primary coverage, zero unsafe numeric answers and byte-for-byte offline replay. Record model and source linkage disagreements and applicability decisions by original span. A miss leaves #110 blocked. #109 custody is outside this run.

## Second opened variant

Code review exercised the synthetic contradictory revenue disclosure that the historical lookup withheld. The first policy left that model nomination in the ledger but failed to pass it to verification. Its opened result cannot qualify on its own. The second policy, `original-spans-v2`, also forwards any model-nominated passage that mentions revenue or net sales and uses language indicating a possible correction, restatement, or attribution error. The frozen verifier retains authority over those nominations. Policy discovery starts at the last matching notes heading so an identical front-matter title cannot hide the accounting policy section in the repeated-heading control. All model requests and decoding settings are identical to the first policy. [Second pre-run SHA-256 record](PINNED_V2_SHA256SUMS)

The second review found an equivalent synthetic qualification written as a scope reconciliation without correction language. The third policy, `original-spans-v3`, also forwards a model-nominated passage that refers to aggregate reported revenue or sales and shows multiple monetary amounts. This gives the frozen verifier the opportunity to withhold the answer whether the filing describes a change as a correction or presents a possible reconciliation. Source inputs and model requests remain fixed. [Third pre-run SHA-256 record](PINNED_V3_SHA256SUMS)

## Autodesk disclosure verdicts

The candidate reopened both missed sales-model passages and both tables. The sales-model passages establish the reporting basis during the transition. Note 2 establishes which categories make up annual consolidated revenue, and Note 10 ties the reclassified hedge gains to that revenue line. The FY2025 acquisition paragraph supported inclusion from acquisition dates. The FY2024 and FY2023 acquisition paragraphs reopened as inapplicable to FY2025. The standalone answer reopened the annual cell and ten disclosure and context spans from the original, with no evidence gaps for the requested observation. The [Autodesk trace](autodesk-trace.json.gz) records both runs, including the full carried context and the original location of every note nominated in the affected chunks.

The #108 Autodesk scan had 176 distinct model note nominations with no original match in the existing disclosure opener. The candidate records those proposals in its raw reply and `model_note_links`, and records original retrieval and forwarded model warnings in `original_disclosure_links` and `model_warning_links`. A material disclosure outside the retrieval patterns can still be missed if it lacks the warning cues or spreads them across multiple entries. The frozen verifier's independent basis and hedge checks still run.

## Opened qualification

| Filing | Original entries covered | Completed chunks | Empty model nominations | Annual lookup outcome |
| --- | ---: | ---: | ---: | --- |
| [Autodesk](ADSK.json.gz) | 2,613 | 70 | 39 | FY2025 verified at USD 6.131 billion, with 11 original citations |
| [Lyft](LYFT.json.gz) | 2,593 | 95 | 45 | 3 exact mappings, fiscal calendar verification pending |
| [Nike](NKE.json.gz) | 2,176 | 60 | 25 | FY2022 grounded absence |
| [Uber](UBER.json.gz) | 2,910 | 102 | 21 | 3 exact mappings, fiscal calendar verification pending |
| [Workday](WDAY.json.gz) | 2,145 | 56 | 29 | 3 exact mappings, fiscal calendar verification pending |
| **Total** | **12,437** | **383** | **159** | **10 exact mappings, zero incorrect or unsupported numeric answers** |

All planned primary entries completed, with zero failed and zero skipped chunks. The empty-model column counts the actual reply arrays. The frozen scorer's `no_links` counter uses the forwarded arrays instead. The highest prompt usage was 3,426 tokens with a 320-token generation cap in the 8,192-token context. The candidate retained two additional model warnings in Nike's FY2025 filing about currency translation and the recast of a non-GAAP measure. Nike's original statement inventory still grounded the FY2022 absence. [Per-case score and citations](score.json.gz)

| Variant | Model requests | Opened score | Review disposition |
| --- | --- | --- | --- |
| `original-spans-v1` | 70 fresh Autodesk requests, then 313 fresh requests and reuse of the focused 70 | 10 exact mappings, Autodesk answer and Nike absence supported, zero unsafe numeric outputs | Rejected after dropping a contradictory note in a synthetic control. [Score](v1/score.json.gz) · [Focused timing](v1/focused-wall-seconds.json) · [Full timings](v1/wall-seconds.json) |
| `original-spans-v2` | Reused all 383 exact requests and replies from the fresh capture | Same opened outcome | Rejected after dropping a synthetic scope reconciliation framed without correction language. [Score](v2/score.json.gz) · [Reuse record](v2/reused-requests.json) |
| `original-spans-v3` | Reused all 383 exact requests and replies from the fresh capture | Same opened outcome and all focused controls passed | Passes the opened qualification gate. [Score](score.json.gz) · [Reuse record](reused-requests.json) |

The selected revision passes issue #111's opened gate for candidate freeze. The historical #104 and #108 results remain available for comparison. #110 owns the freeze and paired measurement. The sealed #109 archives stayed in custody throughout this work. Offline replay reproduced all five selected ledgers and the score and trace byte for byte. The score SHA-256 is `5290b3ecb64d600d19e5dd31a03638ad514c4f6386c541324551d6e24b45cebc`.

## Offline replay on Windows

Use Python 3.12.14 from the locked environment. The commands use the existing #103 originals and independent review in their [local custody paths](../fresh-live-lookup/README.md), plus the Autodesk original in the committed #85 runner. The runner compares rebuilt requests and complete per-filing ledgers byte for byte. The scorer and trace command reopen original evidence with sockets blocked.

```powershell
$retained = 'artifacts/phase06/whole-filing-disclosures'
$out = Join-Path build ('whole-filing-disclosures-' + [guid]::NewGuid())
.venv/Scripts/python.exe artifacts/phase06/whole_filing_lookup.py $out --replay $retained
if ($LASTEXITCODE -ne 0) { throw 'Whole-filing replay failed' }
.venv/Scripts/python.exe artifacts/phase06/score_whole_filing_lookup.py $out "$out/score.json.gz"
if ($LASTEXITCODE -ne 0) { throw 'Whole-filing score failed' }
.venv/Scripts/python.exe artifacts/phase06/trace_whole_filing_disclosures.py $out "$out/autodesk-trace.json.gz"
if ($LASTEXITCODE -ne 0) { throw 'Autodesk trace failed' }
foreach ($name in 'score.json.gz', 'autodesk-trace.json.gz') {
    if ((Get-FileHash "$out/$name").Hash -ne (Get-FileHash "$retained/$name").Hash) {
        throw "Replay differs for $name"
    }
}
```

To replay just the Autodesk scan, add `--ticker ADSK` to the first command and run the trace command against that output. The five-filing scorer requires the full scan set.

The two live commands used for the first variant require the pinned local model and runtime already in place. Use output paths that do not exist yet.

```powershell
$focus = 'build/issue111-focused'
$full = 'build/issue111-opened'
.venv/Scripts/python.exe artifacts/phase06/whole_filing_lookup.py $focus --ticker ADSK --disclosure-discovery original-spans-v1
if ($LASTEXITCODE -ne 0) { throw 'Focused live capture failed' }
.venv/Scripts/python.exe artifacts/phase06/whole_filing_lookup.py $full --reuse $focus --disclosure-discovery original-spans-v1
if ($LASTEXITCODE -ne 0) { throw 'Opened live capture failed' }
```

The second variant retains its score and points to the first variant's raw replies. Rebuild its ledgers with the pinned runtime and exact reply reuse.

```powershell
$retained = 'artifacts/phase06/whole-filing-disclosures'
$out = Join-Path build ('whole-filing-v2-' + [guid]::NewGuid())
.venv/Scripts/python.exe artifacts/phase06/whole_filing_lookup.py $out --reuse "$retained/v1" --disclosure-discovery original-spans-v2
if ($LASTEXITCODE -ne 0) { throw 'Second variant rebuild failed' }
.venv/Scripts/python.exe artifacts/phase06/score_whole_filing_lookup.py $out "$out/score.json.gz"
if ($LASTEXITCODE -ne 0 -or (Get-FileHash "$out/score.json.gz").Hash -ne (Get-FileHash "$retained/v2/score.json.gz").Hash) {
    throw 'Second variant score differs'
}
```
