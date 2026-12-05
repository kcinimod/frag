# Hershey standalone net-sales disclosure recovery

The #114 applicability variant recovered two fully cited standalone annual revenue lookups. Both cases are opened development cases. The #110 question-driven baseline and the discovery-only variant left both observations provisional. [Approved brief](BRIEF.md) · [Paired case score](score.json.gz)

| Fiscal year | Consolidated net sales | Baseline | Discovery only | Discovery and applicability |
| --- | ---: | --- | --- | --- |
| FY2022 | USD 10,419,294,000 | Provisional | Provisional | Verified, eight reopened citations |
| FY2023 | USD 11,164,992,000 | Provisional | Provisional | Verified, eight reopened citations |

Discovery found three annual segment tables and the geographic net-sales reconciliation under **Segment Information**. The frozen verifier could not establish a unique annual column in either layout. With the same shortlist, the applicability variant identified the requested annual segment table and the corresponding geographic column. It matched each total to the statement using original inline XBRL issuer, interval, consolidated scope, currency, scale, and concept, then checked that the two reported totals agreed with the mapped statement amount. The original consolidation and recognition verdicts remained supported. The scorer required those two groups and the disaggregation for each year, including the original heading, the requested segment table, and the geographic reconciliation and lead-ins. [Discovery ledger](discovery.json.gz) · [Applicability ledger](applicability.json.gz) · [Original #113 diagnosis](../applicable-note-gap-trace/README.md)

| Control | Observed result |
| --- | --- |
| Geographic passage omitted from discovery | FY2022 stayed provisional with a missing-disclosure gap. |
| Requested segment table omitted from discovery | FY2022 stayed provisional even though the geographic table and other annual segment tables opened. |
| Only the FY2023 segment table available | FY2022 stayed provisional. The table was inapplicable. |
| FY2022 segment total tagged with a segment context | FY2022 stayed provisional with a consolidated-scope evidence gap. |
| FY2022 segment total changed by USD 1,000 | FY2022 stayed provisional with a conflict against the consolidated statement. |
| Sour Strips acquisition | The November 8, 2024 closing was inapplicable and uncited for FY2022 and FY2023. The FY2024 control reopened the original date and inclusion terms as support. |

The wrong-scope and conflicting-amount controls are synthetic derivatives of the original. The control ledger retains their exact byte edits and the scorer reopens against each derivative's own hash. The acquisition control also found the Weaver business combination in FY2023. Its passage supported only the FY2023 acquisition control and earned no credit in the paired recovery score. [Control ledgers](controls.json.gz) · [Scored controls and excerpts](score.json.gz)

All 40 baseline cases replayed. The paired scorer verified the exact #110 score for the 38 lookups outside the recovery slice. Both variants retained all 24 exact annual mappings and Lam Research FY2022's grounded absence, with zero incorrect or unsupported numeric answers. With the applicability variant active, the 12 opened positive lookups from #100 retained their original answers and evidence. Ten of the 12 #113 lookups still stop at applicable notes in the paired score, including Hershey FY2024. The outcome supports proceeding to broader opened-cohort testing. [Paired score and remaining gaps](score.json.gz)

## Offline replay on Windows

Use Python 3.12.14 from the locked environment, the local [#109 custody archives](../whole-filing-cohort/README.md), and the historical Git revisions. The experiment checks the #110 freeze and replays its exact requests and replies. The lookup worker receives only runner inputs. The scoring worker reopens original citations and uses the independent review. Both block Python sockets. The four retained gzip outputs reproduce byte for byte.

```powershell
$out = Join-Path build ('hershey-note-recovery-' + [guid]::NewGuid())
$record = 'artifacts/phase06/hershey-note-recovery'
.venv/Scripts/python.exe scripts/replay_hershey_notes.py $out --compare $record
if ($LASTEXITCODE -ne 0) { throw 'Hershey disclosure replay failed' }
```
