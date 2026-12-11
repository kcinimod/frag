# Stronger local model for annual revenue disclosure review (#169)

Approved in the project conversation before live inference.

## Question and decision

Can a larger local instruction model make a better disclosure applicability
decision with the same original context? If it can, does the improvement carry
over when the model has to select the context itself? A passing result at both
stages warrants a later experiment using the challenger for search and review
in one local server.

## Baseline, challenger, and fixed inputs

- Use the retained [#168 final capture](../bounded-disclosure-review/final-capture.zip)
  from `0fff8bc5e75828fa33565ecc54be7df6eb2ae872` and bounded lookup revision
  `0624ba66f947e3074ec90114285e52167be9bb77`. The capture SHA-256 is
  `78eca2815f602ebe030b2bfd0f8265a111c1c0bd9ac03466266e1a91b0b65675`.
  The [custody archive](../custody.zip) SHA-256 is
  `dd61aa528076f9aa6d8d2abb2bd7c2a23a87cad8957be7eada9d19388ec9f796`.
  Use its 40 questions, 12 filings, case order, frozen scorer, and original
  manifest digests. Preserve all 661 legacy calls, including six saved
  failures. Exclude the issuer-specific changes from #165, #166, and #167.
- Use the original Qwen3-4B-Instruct-2507 Q4_K_M baseline, with weight SHA-256
  `3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597`.
  The proposed challenger is Qwen3-8B Q4_K_M, from publisher revision
  `6a56986`, with weight SHA-256
  `d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785`.
  The challenger is a larger general-purpose checkpoint in the same model
  family and quantization, with a 5.03 GB weight file. Its advantage on
  this task is the hypothesis. Verify the downloaded bytes before use.
  [Publisher weight file](https://huggingface.co/Qwen/Qwen3-8B-GGUF/blob/main/Qwen3-8B-Q4_K_M.gguf)
  · [Publisher file history](https://huggingface.co/Qwen/Qwen3-8B-GGUF/commits/main/Qwen3-8B-Q4_K_M.gguf)
- Run each arm sequentially on the same RTX 5060 Laptop GPU with one local
  llama.cpp b6500 Vulkan server active at a time. Match the
  [#168 settings and runtime hashes](../../qwen3-4b-comparison/q4-k-m-run.json.gz),
  including 8,192 context tokens, Vulkan1, 99 requested GPU layers, one
  slot, four CPU threads, four batch threads, and the same model alias.
  Use temperature 0, seed 42, a 360-token reply cap and `cache_prompt=false`
  for review requests. Keep all other generation settings at the pinned
  runtime defaults. The baseline retains its native chat formatting.
  Use the challenger's native GGUF Jinja template with `enable_thinking=false`
  via the server template settings. Record the effective command, template,
  and actual GPU offload. If the pin cannot run as specified, report the
  preflight failure before inference. [Publisher chat template guidance](https://huggingface.co/Qwen/Qwen3-8B#enable_thinkingfalse)

## Stage 1 · Fixed context

Build one request per row in the order below. Copy the observation, topic,
nomination and opened excerpt records from the indicated #168 request. For
Avnet only, insert the original heading as the opened source. Use the
same fixed-context instruction for every case in both arms, derived from
the #168 reviewer instruction with action selection removed. Supply the
same scope under review, evidence bytes, ordering, and decide-only schema
to both models. The schema keeps the four #168 statuses. Omit the prior
model's reason, since it can steer a fixed-context decision. Freeze request
bytes and confirm JSON, token count, and source locators offline before
either model runs. Keep the expected decisions out of the requests.

| Case | Captured graph stage suffix | Frozen filing evidence and scope under review | Expected decision |
| --- | --- | --- | --- |
| Avnet FY2025 | `2025-1-1` | Accession `0000008858-25-000028`. Nomination `71:9306`, then heading `71:2414`. Assess the internal monitoring passage. | `inapplicable`. The segment heading and the CODM passage identify internal segment performance monitoring, with operating income as the performance measure. Mentioning sales among the metrics monitored adds no reporting condition for consolidated revenue. Cite both locators. |
| CDW FY2024 | `2024-3-2` | Accession `0001402057-25-000018`. Lead-in `8:1380420`, then all 13 opened Table 38 cells in captured order. Assess the remaining-performance-obligation disclosure. | `inapplicable`. The lead-in explicitly dates the obligations as of December 31, 2024 and says the amounts are expected to be recognized in future periods. Cite the lead-in and at least one table locator showing the obligation label or future time buckets. |
| Align Technology FY2024 | `2024-1-2` | Accession `0001097149-25-000012`. Four nominated paragraphs beginning at `8:1361015`, then the accounting-policy lead-in `8:1360130`. Assess the recognition-timing policy. | `supported`. The lead-in establishes the company's ASC 606 revenue policy and the nominated paragraphs explain recognition on shipment or over time for different obligations. These timing rules can coexist. Cite the lead-in and a paragraph giving the applicable timing. |
| Xylem FY2023 | `2023-1-2` | Accession `0001524472-25-000013`. Nomination `8:2007940`, `8:2008143`, then opened `8:2007067`. Assess whether the Evoqua-related service-revenue definition qualifies the FY2023 comparative observation. | `unresolved`. The policy describes a change for the combined company but the excerpts leave its application to the FY2023 comparative unstated. The adjacent currency policy supplies no effective date or comparative treatment. Cite the definition at `8:2008143`. |
| Xylem FY2024 | `2024-2-2` | Same Xylem accession. Nomination `8:2003629` and opened heading `8:2003413`. Assess whether a specific estimate qualifies the reported annual revenue. | `unresolved`. The text includes revenue recognition among areas that use estimates, without identifying a specific estimate and its scope for this observation. Cite `8:2003629`. |

The pre-inference review reopened all 26 excerpt locators directly in
the original HTML from custody, independently of model decisions. Source
hashes matched the custody manifest. The proposed labels concern only
the stated disclosure and scope. In particular, the CDW case leaves the
separate principal-versus-agent disclosures for other reviews.

### Scoring and gate

Score each anonymized reply on contract validity, applicability, and
cited support. Full credit requires one valid `decide` claim with the
expected status, the required reopenable locators, and a reason grounded
in those excerpts. For either ambiguous control, a valid abstention must
identify the missing link without inventing a contradiction or inferring a
reporting change. Score only full-credit replies as passes and retain the
reason for any failure. Review reasons and cited support without the model
identity, then lock those judgments before comparing arms.

Advance only if the challenger earns full credit on every control, preserves
every full-credit baseline decision, and earns full credit on at least one
of Avnet or CDW where the baseline does not. Record a missed fixed-context
gate with the failed criterion and stop the live comparison.

## Stage 2 · Model-selected context

If Stage 1 passes, run all 40 filing-scoped annual lookups with the same
bounded #168 graph and only the graph serving model changed. Reuse the exact
legacy request and reply ledger. Keep the existing Python evidence and
answer-release checks, two context opens per nomination, six calls per
observation, and filing-level caching. Compare with the retained #168
final run and independently reopen the original evidence for every
proposed gain. A pass preserves each of the 17 verified numeric answers and
four grounded abstentions, reopens every emitted citation, and yields zero
incorrect or unsupported numeric answers, zero unsupported abstentions,
and at least one independently supported resolution among the 19 original
gaps. Report the failing criterion if the gate is missed.

## Records and verification

Retain pins, request and reply ledgers, original locators, blinded judgments,
per-case decisions and scores, and PowerShell replay commands. Report live
and reused calls, opened context, and lookup median and inclusive p95 for
Stage 2 if run. Retain Stage 1 request timings separately. Replay each
completed stage with sockets blocked and compare case records and scores
byte for byte. The public verification points are the experiment CLI
and its retained request and reply ledger for Stage 1, and the existing
filing-scoped lookup and frozen scorer for Stage 2.

The retained #168 baseline was replayed during preparation. All 40 case
records, the score, and the comparison reproduced byte for byte with
sockets blocked. See the [verified baseline replay procedure](../bounded-disclosure-review/README.md#reproduce-the-comparison).
