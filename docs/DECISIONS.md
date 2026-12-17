# Decision log

## Review revenue recognition by original transaction scope

Assess each nominated recognition policy for the transactions it governs.
Build recognition review tasks from the reconciled original revenue
streams. Reuse a confirmed common policy when its original scope supports
the participating streams. Review individual mixed and uncovered streams
against their own original evidence and expose their results in the Ask
trace. Preserve older receipts and their comparison citations.
[Spec](ASK_STREAM_RECOGNITION_REVIEW_SPEC.md)

## Continue with provisional statement evidence

Retain an original annual statement observation when only applicable
disclosure review remains open and the consolidation scope is verified.
Save it with the disclosure gap and stopping reason. The verified fact
catalogue still requires full review. Require an original same-filing
comparison basis before calculating growth, and carry the provisional
status into the result. A completed direct and focused disclosure search
can record exhaustion. A budget stop or failed reviewer records an
incomplete review.
[Spec](ASK_PROVISIONAL_EVIDENCE_SPEC.md)

## Run bounded discovery agents in the Ask serving workflow

Use LangGraph to run each discovery job with the configured local model
and a bounded evidence catalogue. Preserve original-filing eligibility,
locator reopening, disclosure applicability, and arithmetic as separate
verification checks. Record nominations and reuse in the Ask trace and
retain the original evidence and historical replay contracts.
[Spec](ASK_DISCOVERY_AGENTS_SPEC.md)

## Let the model find consolidation policies in original filing passages

Use original narrative position, table layout and optional tagged policy
locations to assemble bounded evidence pools for exact annual Ask review.
The model decides which supplied passages state the consolidation policy.
Reopen each nominated original passage for applicability review, and use
surrounding original text as context. Keep existing release requirements
and record opening and later outcomes in the trace.
[Spec](ASK_MODEL_LED_NOTE_DISCOVERY_SPEC.md)

## Search lettered and later notes in annual Ask review (#227)

Use the first two original numbered or lettered notes for the opening
nomination. If consolidation evidence is still unavailable, allow one
bounded pass over the next six original notes. Record each pass and reopen
its cited original heading and policy. Keep substantive conflicts, unresolved
disclosures and original-source reopening errors as release blockers.

## Preserve the meaning of historical replay records (#227)

Version the disclosure receipt schema independently of the verifier
algorithm. For older v1 and v2 records, compare the fields defined by their
saved schema and retain exact checks of requests, decisions, evidence,
answers and citations. Use the recorded planner alias in historical
offline runners and the current alias for new lookups.
[Spec](ASK_NOTE_DISCOVERY_AND_REPLAY_SPEC.md)

## Reconcile undimensioned annual revenue components exactly (#225)

For exact provisional annual Ask observations, verify original components
with undimensioned Inline XBRL tags when the dimension-based path cannot
reconcile. Require the model to confirm that the disclosed rows are
complete and non-overlapping. Check original tag identities, reporting
context, currency and scale, and tie the component sum exactly to both the
note and statement. Interpret a dash as zero only with a correctly bound
explicit zero transform. Preserve separate recognition and release checks.
[Spec](ASK_REVENUE_BREAKDOWN_RECONCILIATION_SPEC.md)

## Nominate original consolidation passages with the local model (#223)

On the exact provisional annual Ask path, present up to twelve original
narrative spans from each of the first two numbered notes. Limit each note to
3,000 excerpt characters and each passage to 1,200 characters. Validate returned
references and reopen full original passages with their numbered note context.
Apply the existing applicability, recognition coverage, and breakdown checks
before releasing an amount. Reuse complete reviews of the same observation,
including reviews saved under the previous cache key.
[Spec](ASK_MODEL_LED_CONSOLIDATION_SPEC.md)

## Review exact parser observations before releasing annual revenue (#220)

Ask reviews unresolved disclosures for an exact parser-produced annual
observation. The review uses the original filing and preserves statement
evidence. Store only a complete review for reuse against the same source
and observation. Pin the applied review keys in saved collection lookups
so later verification cannot change an older replay. Trace branch and
return edges follow recorded execution.
[Spec](ASK_DISCLOSURE_REVIEW_AND_TRACE_SPEC.md)

## Interpret the question before acquiring a filing (#186 and #187)

Use the local model to interpret supported revenue questions. Validate the
structured operation, issuer mention, and fiscal-year inputs before lookup.
Recording the request and reply allows replay through the same validation.

For collection revenue lookup, reuse an eligible preserved original before
calling EDGAR. Resolve the issuer to a CIK and verify candidate original
10-Ks against their cover and issuer fiscal-year evidence. Preserve the
selected original by content hash and use its existing evidence checks
before returning a cited amount.

## Verify semantic statement claims against the original filing (#183)

Interpret heading variations from the original text and table together.
Reopen the governing heading, physical revenue total, and consolidated
after-tax earnings row before using the statement for an annual lookup.
Check ownership, reporting columns, issuer, and inline earnings evidence
before passing the selection to fiscal-period and disclosure verification.
Archived lookup settings keep their original review contract for replay.
[Focused controls and original citations](../artifacts/phase06/semantic-statement-review/README.md)

## Device allocation for the fresh 8B comparison (#180)

The retained 4B and 8B server logs show about 9,742 MiB of combined Vulkan
buffers against 8,151 MiB of GPU memory. The approved setup runs the shared
4B upstream stages on CPU in both arms and each arm's verifier on Vulkan1.
Both pairs passed the local startup check. Report lookup latency and startup
separately. The decision uses the approved evidence gates.
[Startup evidence](../artifacts/phase06/8b-verifier-holdout/RUNTIME_PREFLIGHT.md)

## Held-out 8B evidence gate (#181)

The comparison failed the numeric-gain and grounded-absence gates. All
candidate requests timed out at statement nomination, leaving the frozen
workflow without a candidate disclosure-verifier call. Both arms returned
40 evidence gaps. The exact socket-blocked replay preserves this outcome.
[Decision and retained measurement](../artifacts/phase06/8b-verifier-holdout/MEASUREMENT.md)

## Stop the stronger disclosure reviewer comparison at fixed context (#169)

The approved fixed-context gate required a gain on Avnet or CDW and
correct decisions on the controls. Qwen3-8B Q4_K_M correctly classified
the Align Technology policy but missed both target cases and both Xylem
abstention controls. Keep the 40-question model-selected context stage
gated and leave a same-model search and review experiment unadopted.
[Evaluation record](../artifacts/phase06/annual-lookup-evaluation/stronger-disclosure-review/README.md)

The later [graph transfer run](../artifacts/phase06/annual-lookup-evaluation/stronger-disclosure-review/graph-transfer/README.md)
retained the five-case prompt refinement as an experiment. Its three
scorer gains all cleared the same Avnet monitoring nomination. The independent
review confirmed their amounts and found an omitted accounting-policy
disclosure, leaving zero fully audited new answers.

The [full-cohort batch run](../artifacts/phase06/annual-lookup-evaluation/stronger-disclosure-review/full-batch-transfer/README.md)
produced seven independently verified closures. It missed the release
gate because two previously supported answers regressed and three
numeric answers lacked required citation coverage. Keep this batch
configuration in the experiment.

The [release recovery experiment](../artifacts/phase06/annual-lookup-evaluation/stronger-disclosure-review/release-recovery/README.md)
passed the original cohort gate after adding verified source headings
to applicable recognition candidates and one validated retry for
malformed batches. It restored both Wingstop answers and cleared three
additional original gaps at Align Technology.

The [final cohort run](../artifacts/phase06/annual-lookup-evaluation/stronger-disclosure-review/remaining-gap-recovery/README.md)
closed all 19 gaps from the original run. The verifier accepts original
plain decimal Inline XBRL amounts when no transform is declared, using
the same context, scale, and visible-value checks. The experiment
retains explicit original policy evidence and classifies acquisition
and discontinued-operations disclosures against the requested interval.
The 40 opened questions measure the behavior on this cohort.

## Use bounded context review for unresolved disclosures (#168)

Keep the model-led disclosure review pilot opt-in. A known unresolved
narrative nomination can ask the local model to select original context.
Python offers eligible locators from the selected filing and checks each
request and citation. Review allows two opens per nomination and six
model calls per observation. Accept a changed applicability decision
only when it cites the nomination and newly opened evidence. Keep
conflicts and exhausted reviews as evidence gaps. Reuse the existing
filing lookup and verification gates for answer release.

## Accept and disclose annual revenue reconciliation at published precision (#164)

Retain the exact reconciliation first. In the opt-in model-led lookup, a
complete original breakdown can also reconcile when the published ranges
for the statement, component sum, and breakdown total share a common
amount. Use the original tables'
displayed units, amounts, and Inline XBRL accuracy. Preserve the statement
amount and disclose the breakdown sum, published precision, and difference.
Other applicable disclosures still need their own verification.

## Disclose inferred fiscal-year labels (#163)

Allow the model-led annual filing lookup to infer a fiscal-year label after
checking for issuer assignments. Use the verified calendar-year statement
interval together with the filing's tagged fiscal year. Cite the evidence
and identify the label as inferred, including in a statement inventory used
to establish absence. Keep fiscal-year naming open when the filing evidence
is ambiguous or conflicting. Record this setting separately from the
historical lookup captures.

## Bind alternate annual revenue observations to their own filing (#162)

Record the accession, reporting interval, basis and original locators for
each observation from a later comparative or a previously unreviewed annual
report. Keep the original filing-scoped disposition with its own evidence.
For Becton Dickinson FY2025, the later continuing-operations reconciliation
and discontinued-operations amount explain the relationship between the
two reporting bases. Record unavailable original checks as blockers and
retain the reviewed Inline XBRL source when available.
[Original 10-K audit](../artifacts/phase06/annual-lookup-evaluation/original-10k-audit/README.md)

## Preserve the executable revision behind the #152 capture (#153)

The retained #152 records are at `02e88d3`. They pin `245b138` as the
revision that produced the lookup outputs. The follow-up integration includes
both histories. Replay preserves the original requests, replies, and scoring
references. Focused controls identify cases that use authored replies and
retain those replies with the evidence they reviewed.

## Verify reconciliation precision and the role of a partial note (#156, #157)

A complete original breakdown must use a single component axis and tie to
the consolidated amount. Both the printed amounts and their Inline XBRL
accuracy must meet statement precision. If the selected statement provides
the exact breakdown, a separate original note can corroborate a matching
tagged component for the same period. Preserve applicable conflicts as gaps.

## Keep original disclosure scope in the verification record (#158 through #160)

Separate standing recognition and deduction policies from a schedule of
future obligations. Cite the schedule when its dates explain its exclusion
from the selected observation. Preserve discontinued operations as a
qualification on the reported presentation. Credit an included acquisition
contribution for its disclosed period and retain the original effective-date
evidence. A conflicting review can be cleared only when the complete source
supports the alternative reporting basis or the included component.

## Evaluate the integrated annual evidence follow-up against #141 (#152)

Use the passing #141 repeat and frozen opened-cohort scorer for the
preservation decision. Keep the original filings, ordered questions, and
runtime fixed. Independently reopen alternate original locators when
adjudicating a candidate evidence gain. The combined run preserved the
baseline evidence, confirmed five additional supported answers, and recorded
the exact requirements for 27 remaining gaps. Treat the separate-session
latencies as observed measurements.
[Approved brief and results](../artifacts/phase06/annual-lookup-evaluation/remaining-evidence/README.md)

## Bind revenue comparisons to their original intervals (#145)

An adjacent issuer fiscal-year comparison heading and consolidated revenue
paragraph can establish a link when the printed close identifies one
statement observation and the contiguous prior period identifies one
comparative observation. Both reported amounts must match the original
statement within the precision of the comparison and the original sources
must support the reporting scope. Preserve source locators for the
comparison, the annual intervals and any corroborating issuer calendar.
[Jacobs evidence](../artifacts/phase06/annual-lookup-evaluation/jacobs-issuer-naming-review/README.md)

## Resolve a dollar marker in the original selected amount cell (#147)

When a literal dollar marker appears before the sole Inline XBRL fact
inside the selected amount cell, the full cell can supply the currency
locator if the marker resolves uniquely for that column. Require agreement
with the selected scale caption and the original Inline XBRL unit and scale.
[HEICO evidence](../artifacts/phase06/annual-lookup-evaluation/heico-monetary-review/README.md)

## Verify precise components and cite partial disclosures in their role (#148, #149)

An original statement can establish a product-or-service reconciliation
using distinct period-specific components on one axis and an exact sum at
the statement's scale. Require a supported separate partial disclosure
with a shared original component to corroborate the breakdown. The
statement supplies the reconciled amount and the partial disclosure
supplies its independently supported evidence. Avnet's rounded segment
and geographic totals leave the exact consolidated breakdown unresolved.
[Wingstop reconciliation](../artifacts/phase06/annual-lookup-evaluation/wingstop-revenue-reconciliation/README.md)
[Avnet precision review](../artifacts/phase06/annual-lookup-evaluation/avnet-revenue-breakdown-review/README.md)

## Evaluate qualification scope on the requested revenue observation (#150, #151)

An isolated original passage can establish that a disputed item applies to
a separate measure or to a segment comparison. Apply that disposition only
when the passage has a supported, limited scope. A mixed or contradictory
disclosure still needs applicable-note review and can withhold the amount.
[Becton Dickinson evidence](../artifacts/phase06/annual-lookup-evaluation/becton-dickinson-qualification-review/README.md)
[CAVA and Deckers evidence](../artifacts/phase06/annual-lookup-evaluation/cava-deckers-qualification/README.md)

## Require original interval and naming evidence before monetary review (#141)

An adjoining annual caption can supply the month and day when the selected
statement prints a year in each value column. Reopen the caption and the
original year cell and check the tagged interval. Give an issuer fiscal-year
name to an interval only when the filing directly assigns that name or
establishes an applicable naming convention. A recurring close rule can
corroborate the interval. Preserve dated cells and a specific evidence gap
when the requested fiscal-year name remains unresolved.
Accept explicit name-to-date pairs that share an annual-period phrase.
The repeat opened-cohort comparison passed all preservation and
zero-error gates, and its records and score reproduced offline.
[Comparison and replay](../artifacts/phase06/annual-lookup-evaluation/interval-and-name-repair/README.md)

## Keep the combined annual revenue candidate on the opened cohort (#140)

The candidate gained five supported numeric answers. Its scoped heading
response dropped three accepted Becton Dickinson interval links, and its
Jacobs naming evidence assigned FY2025 to the FY2024 interval. The candidate
missed the preservation and zero-mislink gates for proceeding to a fresh
evaluation. Retain the captures as reproducible evidence of both regressions.
[Comparison and replay](../artifacts/phase06/annual-lookup-evaluation/post-134-evidence-recovery/README.md)

## Retain AbbVie and CDW FY2021 as naming evidence gaps (#139)

Carry the six exact dated intervals into the combined comparison and keep
the two FY2021 abstentions withheld until original issuer naming evidence
establishes a complete statement period inventory. CDW's recurring
December 31 closing policy establishes the close and leaves fiscal-year
naming unresolved.
[Lookup records and frozen score](../artifacts/phase06/annual-lookup-evaluation/period-absence-recheck/README.md)

## Match printed fiscal-year names to shared Inline XBRL contexts (#138)

Accept an explicit ordered list of fiscal-year names when its tagged
amounts have a one-to-one correspondence with the already-verified annual
reporting contexts. Keep the original prose as the source of the names and
retain the dated revenue cell when the linkage is missing or conflicting.
Carry the candidate into the combined comparison.
[Focused evidence and rejection controls](../artifacts/phase06/annual-lookup-evaluation/tagged-fiscal-year-naming/README.md)

## Bind annual intervals through scoped statement headings (#137)

Use original headings that govern the selected physical column. A leading
stub can describe its year row, and a caption immediately following the
selected statement title can establish duration. Reopen the original column
date and validate it against the Inline XBRL interval. Preserve dates and
the reason for any unresolved link. The focused evidence supports carrying
the scoped candidate into the combined comparison.
[Original interval evidence and controls](../artifacts/phase06/annual-lookup-evaluation/annual-interval-recovery/README.md)

## Retain applicable revenue components while requiring reconciliation (#136)

Keep discovery scoped to the original filing and selected statement. Review
the applicability of each disclosure for the requested observation. Cite
checked annual components when the filing establishes them, and keep the
fact provisional if the disclosures do not reconcile to the consolidated
total. Preserve the specific verification condition and partial citations
for the next opened-cohort comparison.
[Applicable-note comparison](../artifacts/phase06/annual-lookup-evaluation/applicable-notes-recovery/README.md)

## Propose a fresh held-out annual revenue evaluation (#134)

Advance the combined candidate to consideration for a fresh evaluation
after it passed both zero-error gates, preserved every previously exact
link and the grounded Avnet abstention, added a supported numeric answer,
and reduced full-cohort p95. The next evaluation requires separate
approval. The 37 remaining evidence gaps and higher median lookup time
carry forward as measures to track.
[Opened-cohort comparison and replay](../artifacts/phase06/annual-lookup-evaluation/combined-gap-recovery/README.md)

## Ground annual revenue absence in the statement and issuer calendar (#133)

Require a validated primary statement, a complete inventory of named annual
periods, and agreement with applicable issuer calendar evidence. Keep dated
cells available when a header or naming claim remains unresolved. Carry the
option into the combined opened-cohort check with the frozen scoring references.
[Evidence review and replay](../artifacts/phase06/annual-lookup-evaluation/period-absence/README.md)

## Carry primary statement validation into the combined opened-cohort check (#131)

Keep model nomination and review, then require original evidence for the
statement title, annual consolidated operating results and earnings, and
the physical consolidated revenue total. The opened comparison preserved
all 18 baseline cells and recovered 18 more from the stopped lookups. Keep
validation opt-in for the combined check and defer production adoption.
[Comparison and replay](../artifacts/phase06/annual-lookup-evaluation/statement-selection/README.md)

## Carry targeted note verification into the combined opened-cohort check (#130)

Reuse disclosure discovery by original filing and statement. Verify each
observation against its original policy, applicable qualifications, and
reconciled annual table evidence. Reopen additional original calendar
corroboration when it supports the established observation. The measured
route passes the disclosure slice gates for the combined #129 evaluation.
[Comparison and replay](../artifacts/phase06/annual-lookup-evaluation/targeted-note-verification/README.md)

## Hold the fresh fiscal-period evaluation after the opened comparison (#128)

The combined candidate passed both zero-error gates and improved annual
interval and issuer-name coverage. Applicable disclosure verification still
withheld all nine newly named numeric lookups. The candidate took 9.9 times
the baseline's total lookup time and produced one unsupported abstention
under the frozen scoring rules. Keep the current adoption decision and defer
a fresh evaluation.
[Comparison and replay](../artifacts/phase06/annual-lookup-evaluation/fiscal-period-regression/README.md)

## Recover issuer fiscal-year names after rejected nominations (#127)

Keep rejected naming citations in the lookup ledger. Reopen original
definitions and applicable fiscal calendars after establishing the
annual interval. For a nearest-weekday policy, match the computed close
and prior close to the tagged start and end and check the printed week
count. A dated cell remains available when its name is absent or disputed.
[Comparison and replay](../artifacts/phase06/annual-lookup-evaluation/fiscal-year-naming/README.md)

## Verify annual interval headers in the original value column (#126)

Supply the candidate model with the ordered original headers that contain
each selected value column and the captions beside its statement. Validate
the cited date against Inline XBRL and retain both the header citations and
any evidence gap. The focused comparison reuses the pinned naming requests.
[Comparison brief and offline verification](../artifacts/phase06/annual-lookup-evaluation/interval-headings/README.md)

## Retain the annual lookup baseline after the claim protocol regression (#124)

Separate period claim shapes and reject structurally invalid statement
nominations individually. The opened-cohort recheck recovered nine additional
original cells and established zero fiscal-year links. The baseline remains the
reference workflow. [Regression evidence and replay](../artifacts/phase06/annual-lookup-evaluation/claims-regression/README.md)

## Keep the existing annual revenue workflow after the paired evaluation (#124)

The candidate met both zero-error thresholds, lost the baseline's grounded
absence for CDW FY2021, and failed to preserve its exact fiscal-year links.
The candidate remains available for evaluation. The archived cohort records
the historical comparison. [Paired results and evidence](../artifacts/phase06/annual-lookup-evaluation/README.md)

## Bind applicable notes to an annual revenue observation (#123)

Send visible filing text and physical table cells to the local model for
disclosure discovery and applicability. Require a consolidation policy,
revenue recognition policy, and an original revenue reconciliation. Keep
any further material qualification tied to the same observation. Validate
original references, the reconciliation's physical period column, and
agreement with the original Inline XBRL total before verifying the lookup.
[Disclosure comparison and replay](../artifacts/phase06/model-notes/README.md)

## Bind monetary captions to annual revenue cells (#122)

Give the candidate model original inter-table blocks, the statement caption,
and physical header and body cells. Require a defensible source for both scale
and currency, preserving each locator. Validate source membership, column
containment, and agreement with Inline XBRL before normalizing the lookup.
[Monetary evidence and replay](../artifacts/phase06/model-money/README.md)

## Bind fiscal-year names to dated statement cells (#120)

The model interprets annual statement headers and issuer naming passages.
Python checks physical column containment and links the cited date to the
original Inline XBRL interval. The cover fiscal focus is retained as a
cross-check. The candidate withholds an unresolved fiscal-year lookup and
keeps the dated cell and its evidence available for inspection.
[Original evidence and replay](../artifacts/phase06/model-periods/README.md)

## Qualify the disclosed annual context on fresh issuers before adoption (#115)

The opened replay recovered six additional annual lookups without a mapping,
answer, or grounded-absence regression. The original evidence still leaves
three forecast-revenue hedge qualifications and one acquisition qualification
unresolved. Consider a fresh issuer-disjoint evaluation before adoption.
[Experiment results](../artifacts/phase06/disclosure-recovery/README.md)

## Advance Hershey's disclosure checks to broader opened testing (#114)

Targeted discovery found the original segment and geographic net-sales
tables. Binding their original annual totals to the mapped consolidated
observation recovered both opened lookups with all required citations.
The paired score preserved the baseline mappings and grounded absence.
The applicability change merits broader opened regression testing before
an adoption decision. [Experiment results](../artifacts/phase06/hershey-note-recovery/README.md)

## Start Hershey recovery at disclosure discovery (#113)

The opened FY2022 and FY2023 lookups have supported consolidation and
recognition evidence. Their required net-sales reconciliation was absent
from the baseline shortlist. Test targeted discovery of the annual segment
tables and geographic reconciliation before changing applicability rules.
Track the separate FY2024 acquisition requirement.
[Original evidence and replay](../artifacts/phase06/applicable-note-gap-trace/README.md)

## Retain question-driven discovery after the paired measurement (#110)

The whole-filing scan did not meet the paired preservation and improvement
criteria in #107. It lost Lam Research's three exact mappings and grounded
absence at row nomination and supplied no gains. Both arms withheld all
numeric answers. Measured scan wall time was 5.30 times the baseline after
accounting for reuse across questions.
[Paired results, costs and replay](../artifacts/phase06/whole-filing-measurement/README.md)

## Qualify original-span discovery on the opened filings (#111)

Use original disclosure starts to supplement the whole-filing scan and pass
model nominations that flag corrections or possible revenue reconciliations to
the frozen applicability verifier. Keep original model replies for review.
The revised policy passes the opened gate. Its warning rules can still miss
unfamiliar wording and evidence split across entries. Leave candidate freeze and
the paired measurement to #110.
[Qualification, evidence trace and replay](../artifacts/phase06/whole-filing-disclosures/README.md)

## Hold the whole-filing scan cohort in custody (#109)

Freeze issuer order and review eligibility before collection. Preserve
the reviewed reference and Company Facts in the scorer archive. Hold the
runner originals and questions until both arms and the scorer are frozen.
Recheck disjointness against the final development inventory before release.
[Cohort seals and offline verification](../artifacts/phase06/whole-filing-cohort/README.md)

## Keep whole-filing annual revenue discovery experimental (#108)

Use the opened whole-filing ledger to distinguish coverage from discovery
and verification. The final scan completed all planned chunks and preserved
the nine #106 mappings and Nike's grounded absence. Autodesk FY2025 lost
support from four required disclosure groups. The opened candidate therefore
misses the preservation criterion for freezing. Retain the prompts,
responses, and original citation audit as the basis for follow-up.
[Opened results and replay](../artifacts/phase06/whole-filing-lookup/README.md)

## Verify monetary declarations with share exceptions at the revenue cell (#106)

Use the monetary clause that governs the selected table and physical revenue
column. Treat share-count and per-share exceptions according to their own
quantities. Require the displayed scale and currency to agree with the
physical cell's Inline XBRL unit, scale, and amount before retaining a mapping.
Keep the fiscal-calendar and applicable-disclosure checks in force.
[Case records and replay](../artifacts/phase06/monetary-caption-mapping/README.md)

## Keep live annual revenue lookup experimental after the sealed evaluation (#104)

The live candidate missed the independently scored mapping, fully cited answer,
and grounded absence thresholds on the 12-issuer cohort. The original-filing
evidence checks withheld every numeric answer. Preserve the scored runs and
the separate #85 historical outcome. Use new issuer families for any future
acceptance measurement after development on these filings.
[Paired results and replay](../artifacts/phase06/fresh-live-lookup/measurement/README.md)

## Keep the fresh live lookup reference in scorer custody (#103)

Freeze issuer order, eligibility, and the question rule before retrieval.
Seal the original filings and questions separately from the manually
reviewed reference. Keep the archives in local custody and commit the
seals and aggregate audit. Release runner access after the #104
evaluation freeze and reuse the #102 opened qualification.
[Cohort protocol](../artifacts/phase06/FRESH_LIVE_LOOKUP_PROTOCOL.md) ·
[Custody receipt](../artifacts/phase06/fresh-live-lookup/receipt.json)

## Issue #88 Autodesk applicable-note trace

Use a frozen original-filing review to evaluate note discovery before
attributing a verification gap to applicability or to the final verifier.
Replay the standalone lookup from the pinned original and use saved model
responses to reproduce the earlier selector retry with sockets blocked.
[Autodesk findings and replay](../artifacts/phase06/AUTODESK_NOTES_TRACE.md)

## Issue #84 Buckle adjacent-period net sales growth

Establish each pair's reported basis from the verified annual statement cells,
Notes A and M, and the Item 7 net sales change table and discussion. Allow
growth on the filing's 52- and 53-week periods and cite both week counts
when withholding an explicit equal-length comparison.
[Original evidence and offline replay](../artifacts/phase06/BUCKLE_REVENUE_GROWTH.md)

## Issue #83 Urban Outfitters shared fiscal year-end

Associate each visible fiscal-year cell with the shared January 31 caption.
Verify both endpoints against the fiscal year-end policy and inline duration.
Require the visible dollar marker and thousands declaration to agree with
the inline USD unit and scale. Verify the reported net sales basis through
the consolidation policy and the applicable revenue and segment disclosures.
[Original evidence and offline replay](../artifacts/phase06/URBAN_OUTFITTERS_REVENUE_LOOKUPS.md)

## Issue #82 Abercrombie & Fitch explicit fiscal labels

Require the explicit fiscal labels, cover fiscal focus, consolidated inline
intervals, and Note 2 calendar table to agree. Tie net sales to the
consolidated accounting basis and the revenue and segment disclosures in
Notes 2, 3, and 17. Comparison compatibility requires its own evidence.
[Original evidence and offline replay](../artifacts/phase06/ABERCROMBIE_REVENUE_LOOKUPS.md)

## Issue #81 American Eagle Outfitters split fiscal dates

Associate the month/day and year cells by their original column spans.
Require the cover fiscal focus, consolidated inline XBRL interval, and Note 2
calendar and accounting policies to agree before verifying the amount.
Comparison compatibility requires its own evidence.
[Original evidence and offline replay](../artifacts/phase06/AMERICAN_EAGLE_REVENUE_LOOKUPS.md)

## Issue #79 Buckle net sales verification

Reconcile the visible statement and inline annual contexts with the original
Note A fiscal calendar. Require the consolidated accounting and net sales
policies and use the revenues note to establish fiscal-year applicability.
Keep comparison compatibility unresolved until its disclosures are verified.
[Buckle lookup results and offline replay](../artifacts/phase06/BUCKLE_REVENUE_LOOKUPS.md)

## Issue #78 statement period inventory

Establish the standalone statement period inventory independently of the
checks that verify a reported amount. A complete inventory can support an
absent-year lookup with citations. A displayed year still requires a
verified revenue observation to support a numeric answer.
[Opened controls and offline replay](../artifacts/phase06/OPENED_ABSENT_PERIODS.md)

## Issue #77 fresh verification checkpoint

Keep standalone revenue integration deferred. The #76 candidate tied the
frozen #68 candidate at four complete fresh issuers against the threshold
of 11. It cleared the statement issuer check for Buckle and Broadcom, where
fiscal calendar verification became the first remaining gap. The candidate
grounded zero of four absent-period controls.
[Decision and offline replay](../artifacts/phase06/FRESH_VERIFICATION_HOLDOUT.md)

## Issue #67 statement and fiscal-period extraction

Recover unfamiliar statement and period layouts in the standalone extractor.
Reconcile the visible amount columns and monetary scale with the filing's
fiscal focus and inline annual revenue contexts. Keep these observations
provisional until the existing verification requirements are met.
[Development results and candidate](../artifacts/phase06/EXPANDED_EXTRACTION_CANDIDATE.md)

## Issues #62 and #63 revenue extraction follow-up

Keep familiar revenue labels and use consistent company-wide annual inline
XBRL revenue facts to qualify unfamiliar labels in the consolidated statement.
Use the displayed fiscal-year columns to associate external lists of year-end
dates with amount cells. Corroborate the dates and starts with tagged annual
contexts or the filing's fiscal calendar disclosure. Preserve an explicit
gap when the available evidence cannot establish a start.
Keep the revisions in the offline extraction workflow. The frozen candidate
and baseline both matched 0 of 12 observations in the fresh four-issuer check.
[Fresh results](../artifacts/phase06/REVENUE_EXTRACTION_FRESH.md)
[Development replay](../artifacts/phase06/REVENUE_EXTRACTION_FOLLOWUPS.md)

## Issue #60 issuer-disjoint extraction comparison

Retain rules alone. On the frozen issuer-disjoint set, the shortlisted model
tied the rules baseline and the model-only strategy failed to select any
reviewed row. The shared validator rejected all six broad-model selections.
[Frozen experiment and adoption gate](../artifacts/phase06/REVENUE_SELECTION_ACCEPTANCE.md)

## Issue #58 paired revenue selection

Give the two model strategies the same prompt, row representation, batching
policy, runtime, and deterministic extractor. Use every plausible rules
candidate before ranking for the shortlisted input. Replay all strategies
on the same originals and assess shortlist coverage, model choice, and
downstream extraction against the independent review.
[Paired evaluation record](../artifacts/phase06/REVENUE_SELECTION_COMPARISON.md)

## Issue #56 rules-alone extraction baseline

Capture the common visible HTML inventory before shortlisting. Select table
and row IDs, then pass the selected label's physical coordinates to the shared
original-evidence extractor. Score the resulting observations against the
sealed review after selection. Record provisional observations and each
downstream gap, keeping the #45 acceptance record as the historical baseline.
[Baseline record](../artifacts/phase06/REVENUE_SELECTION_BASELINE.md)

## Issue #2: immutable local source preservation

The source identifier is `sha256:<hash of unchanged input bytes>`. Original bytes
live in a separate directory from a SQLite source catalogue. SQLite serializes
writes and enforces a unique source identifier. Metadata and declared provenance
are immutable: conflicting retries fail rather than silently relabeling evidence.
The first input path and UTC preservation timestamp remain available on retries.
Unknown identity fields and parser version are null; no parser runs in this ticket.

The public CLI ingest-and-inspect workflow is the already confirmed testing
boundary in issue #1. Tests use temporary stores and fresh CLI processes whose
socket operations are denied. Synthetic fixtures cannot establish real-source
or financial-verification acceptance. Content is opaque bytes, never instructions.

This log records implementation choices within issue #2. Downloads, extraction,
financial verification, and their consequential design decisions remain pending.

## Phase 1 design discussion: feature and UI together

The project owner agreed that each future feature issue should include a
reviewable UI outcome in one evolving app. The first UI follow-up will cover the
already completed issue #2, which remains closed. It will show the preserved
source ID, hash, supplied filing metadata, and provenance, including whether the
input is synthetic. The project owner also confirmed that this first slice will
support browser-based ingestion of local HTML. Issue #3 will extend that same
source view with provisional revenue facts, their supporting evidence, and
unresolved requirements.

The project owner confirmed the direction of an interactive evidence workspace.
Use a TypeScript frontend so later slices can add side-by-side comparisons,
linked evidence, and filters. The stack is React with Vite for the
frontend and a small Flask API backed by the same Python ingestion and inspection
logic and store as the CLI. Build the browser assets with Node and serve them
from the Python app on localhost through uv for offline review. Docker is
deferred for this slice.
In the browser, the user will select a local HTML file, declare its provenance,
and optionally supply filing metadata. A successful upload opens the saved
source record. Repeating an identical submission returns the same record.
Conflicting metadata or provenance displays an error and preserves the record.

The browser acceptance checks cover offline upload and inspection, repeat
submissions, conflicting claims, and shared storage with the CLI. The local
Phase 1 specification now includes the browser workflow. The first UI follow-up
is tracked in [issue #7](https://github.com/kcinimod/frag/issues/7).

## Issue #3 provisional annual revenue

The parser selects the statement heading and Total revenue label, associates
the displayed years with values through the logical table grid, and checks the
inline XBRL annual contexts for the original layout. The original document's
inline cover fields identify the supported form, entity, and report end without
requiring supplied metadata. Currency comes from the
statement's USD declaration or referenced XBRL unit. The statement scale applies
to revenue even when the disclosure also has a per-share exception. Amounts use
exact decimal strings. An unresolved amount stays null and ambiguous geometry
produces a diagnostic.

The source record keeps its byte-derived identity. The fact ID derives from
source ID, metric, and fiscal year. The SQLite catalogue stores extraction
results by source ID and parser version separately from the original source
record. Reingestion fills the current parser version while preserving earlier
results. Inspect can derive the current view in memory for older stores.

## Issue #4 independent verification

The independent reference is packaged separately from the extractor. For the
one reviewed filing, it pins the preserved source identity and fingerprints of
manually selected statement elements, contexts, note headings, and disclosure
ranges. A verified fact requires matching fields and geometry, resolvable original
markup, and bounded applicable notes. Comparison additionally requires both
observations and the reviewed comparative disclosures. The original input hash
is required for real-source acceptance. Explicitly synthetic derivatives report
per-observation reference matches while retaining provisional fact status.

The catalogue cache key combines parser and evidence versions. Observation IDs
remain byte-, metric-, and period-based. A failed per-observation annual context
leaves the other period available. Ambiguous shared statement geometry still
produces a source-level diagnostic.

## Issue #5 SEC acquisition

The download command targets the selected EDGAR document and checks the source
catalogue for a preserved SEC response before validating the user-agent
setting or opening a connection. The original bytes and catalogue record are the cache. A local
input can cite the same filing URL while retaining its local provenance, so the
download lookup uses both the URL and the `sec_download` provenance. Use
separate stores when comparing direct and locally supplied bytes to preserve
the storage contract for immutable provenance.

Requests use an operator-configured identifying user agent. Retry delays start
at one second for transient errors and respect a longer `Retry-After` within
the wait limit. A server-requested wait beyond the limit ends the command so
the next request can be scheduled separately. The workstation's direct SEC
request initially returned HTTP 403. A monitored contact succeeded on a later
attempt. [SEC acquisition record](../artifacts/phase01/SEC_ACQUISITION.md)

## Issue #6 Phase 1 acceptance evidence

The checked-in, independently reviewed mirror copy is the replay input. Its
size matches the SEC filing index and its preserved source hash pins both
verified observations. The separate direct response retains its own source hash
and provisional status. The Phase 1 manifest points to the original archive,
derived facts, and independent reference. Both replay modes use temporary
stores and emit JSON to stdout so a synthetic run cannot replace that manifest.
The replay blocks Python socket operations in each CLI process. The Phase 1
handoff marks the review checkpoint. [Phase 1 handoff](../artifacts/phase01/HANDOFF.md)

## Local planner for annual revenue lookup

Use llama.cpp b6500 and Qwen2.5-0.5B-Instruct Q4_K_M on the CPU for issue #10.
Setup verifies the runtime archive and weights against pinned SHA-256
digests. The application sends one schema-constrained request over loopback
and validates the proposed fact ID against the independently resolved fiscal
year and the selected filing's verified evidence. The model uses structured
fact fields as context. The citation viewer renders the original cell.
The process can run with the model loaded for repeated local questions.
[Lookup acceptance and measurements](../artifacts/phase02/LOOKUP_HANDOFF.md)

## Filing chatbot for reported revenue growth

Resolve the requested operation and chronological fiscal-year roles before
calling the planner. The plan must match the three-step program for the
selected filing's eligible facts. The existing calculator checks comparison
compatibility before arithmetic and returns the trace and original filing
citations for both the calculator and the chatbot. Saved chatbot plans use
`replay-ask`. The earlier `replay-lookup` command is an alias.
[Growth chat acceptance](../artifacts/phase02/CHAT_GROWTH_HANDOFF.md)

## Collection revenue lookup

Build a content-addressed collection snapshot from a single catalogue read
view using versioned extraction results. Keep the verified evidence and
distinct observations linked to their original sources and parent tables.
Resolve company, operation, and reporting period before keyword ranking and
structured selection. Pin explicit replay to the exact recorded source set
and validate its versions, candidate ranking, and outcome.
[Collection handoff](../artifacts/phase03/COLLECTION_HANDOFF.md)

## One-pass collection revenue growth

Apply the context limit to revenue observations and separately selected
comparison records and disclosures. Require a verified comparative and
current pair from one filing and route that pair through the deterministic
calculator. Keep selected verified observations and open requirements when
coverage is incomplete. Include comparison evidence in the snapshot hash
so replay detects changes to the basis and disclosures.
[Growth baseline](../artifacts/phase03/GROWTH_BASELINE.md)

## Bounded fiscal-year recovery

Use the same first-pass selection in both retrieval modes. When one year is
missing, filter already-ranked eligible candidates for that year within the
pinned snapshot. Prefer evidence from the initially selected filings so the
existing calculator can check the comparison on its original basis.

Count searches and calculations against the call budget. Check elapsed
time before and after each action and discard results that arrive past the
limit. Reuse the recorded elapsed checkpoints on offline replay so machine
speed cannot change the replayed stop reason.
[Bounded recovery validation](../artifacts/phase03/BOUNDED_RECOVERY.md)

## Bounded filing context recovery

Use a shared final context limit and allow explicit replay to constrain what
the first pass sees. Bounded retrieval follows table and disclosure references
from eligible observations in the pinned snapshot. It checks the locators
against the preserved original and counts each follow-up against the existing
budget. The calculator uses the facts and comparison evidence selected for the
answer. Keep the earlier retrieval versions replayable so the original
validation records remain reproducible.
[Phase 3 handoff](../artifacts/phase03/HANDOFF.md)

## Context for a supported partial growth result

When a fiscal year is missing, use the available context for the supported
observations' statement tables and applicable notes. Defer comparison
disclosures until both years are selected. Record this selection behavior
under a new retrieval version and preserve replay of earlier versions.
When first-pass evidence covers the requested years across separate filings,
reuse ranked candidates to check for a verified pair from the same filing.
If the calculation is deferred, return caveats supported by the selected
comparison evidence. Link applicable notes from annual revenue lookups.

## FinQA dev diagnostic records

Resolve annotation locators against the report's text and table. Include the
table header with selected data rows and record excerpts omitted by the
context budget. Keep reference labels in the scorer inputs and record the
exact request sent to the planner.

FinQA program validation limits numeric literals to the question and
delivered excerpts, permits the upstream constant vocabulary, and requires
table reductions to name a delivered data row. Record operand locations in
the execution trace. The dev coverage sample reports internal scores.

Use a separate cohort manifest to check that every expected ID has one
outcome before scoring. Submit every ID to the pinned scorer in its
prediction format, with an EOF-only prediction when no executable program
is available. Compare each translated execution with replay and reconcile
per-question matches with the upstream aggregate. Record discrepancies
when the upstream row-label syntax cannot represent a selected table row.

## Frozen FinQA evidence comparison

Use Qwen2.5-1.5B-Instruct Q4_K_M with four CPU threads and no GPU offload
for both modes. Keep zero demonstrations and one planner attempt per
question. Rank retrieved passages and table rows by distinct question
keyword overlap, including the original column headings for rows. Apply
the same 2,800-byte evidence budget in both
modes. Keep the frozen settings and full coverage as the public test
acceptance criteria and use no numeric accuracy threshold.
[Measured dev comparison and frozen protocol](../artifacts/phase04/FINQA_COMPARISON.md)

## FinQA public test checkpoints

Use the pinned test split's question order and a SQLite checkpoint keyed by
evidence mode and question ID. Commit each completed outcome in one
transaction. Compare the checkpoint's cohort, upstream hashes, and
configuration with the frozen protocol before resuming. A scored report
uses the full denominator in both modes. Keep counts internal unless the
pinned evaluator agrees with replay and the per-question and aggregate
scores reconcile in both modes.
[FinQA public test run and replay](../artifacts/phase04/FINQA_PUBLIC_TEST.md)

## SEC development issuers and fiscal periods

Use Microsoft and Apple as development issuers. Exclude their filing families
from the reserved SEC evaluation. For statements with independently dated
columns, compare year-ends with the inline XBRL duration context and the
applicable fiscal-calendar disclosure. Pin the original hash and exact note
spans before publishing a verified lookup. Evaluate compatibility separately
before using those observations for growth.
[Development evidence](../artifacts/phase04/development/README.md)

## Reported revenue growth on development 10-Ks

For issue #23, pin the reviewed FY2022 and FY2023 pair in the Apple FY2023
10-K. Keep FY2021 available as a standalone verified observation. The
calculation uses reported consolidated totals and cites the fiscal-calendar
and foreign-currency disclosures. Resolve evidence gaps before invoking the planner, and
retain the available verified operands and their original citations.
[Development growth and replay](../artifacts/phase04/development/README.md#fy2022-to-fy2023-growth)

## SEC holdout custody

Keep the reserved originals and questions in a runner archive outside the
development checkout. Store expected results and citation locators in a
separate scorer archive. Record the archive hashes in the repository and
release the runner archive only after the evaluation freeze. Replace the
whole issuer group if a reserved filing is used in development.
[Holdout handoff](../artifacts/phase04/SEC_HOLDOUT.md)

## Score the SEC holdout through the filing workflow

Use the committed filing-scoped CLI and original browser citation routes.
Freeze the runner, scorer, model settings, and rubric before the blinded
run. Count evidence gaps on answerable cases as end-to-end misses. Require
the missing year and the missing annual observation for abstention credit.
Retain the run and offline replay separately from the FinQA benchmark.
[SEC held-out acceptance checkpoint](../artifacts/phase04/SEC_ACCEPTANCE.md)

## Keep Phase 5 development comparisons on fixed filing inputs

Reuse the 15 development questions, original filing hashes, and scoring
references from issue #27 across the Phase 5 checkpoints. Record each
production configuration separately and report extraction and verification
before comparing question results. Use the development CIKs to exclude the
entire issuer families from the fresh holdout.
[Phase 5 development baseline](../artifacts/phase05/README.md)

## Verify shared year-end statements observation by observation

Associate fiscal years with revenue cells through the visible statement grid.
Require the inline SEC CIK, annual duration, unit, scale, and amount to agree
with the statement and require accounting-policy evidence. Preserve a
provisional visible observation and locator when inline verification fails.
Keep comparison compatibility unresolved until the evidence establishes it.
[Unseen-issuer lookup checkpoint](../artifacts/phase05/UNSEEN_LOOKUP.md)

## Verify separately titled statements with fiscal-calendar disclosures

Associate the adjacent title, combined period and scale header, and dated
revenue cells. Check the issuer identified by the consolidation disclosure
against the cover and inline SEC CIK, and assess the disclosed week count
against each annual context. Keep a visible observation provisional when
its disclosure or context does not establish agreement.
[Development layout verification](../artifacts/phase05/DEVELOPMENT_LAYOUTS.md)

## Establish original-evidence growth compatibility for a filing's latest pair

Use the current and immediately preceding annual columns in the same
consolidated statement. Require verified observations, consecutive periods,
and agreement on the revenue concept. Preserve original disclosures that
qualify comparability with the withheld growth result. A disclosed 52-week
and 53-week pair can support growth on the reported calendar. A request for
equal-length years requires matching durations. Both independently verified
amounts remain available for lookup.
[Verified growth checkpoint](../artifacts/phase05/VERIFIED_GROWTH.md)

## Establish year absence from the statement headers

Capture the displayed annual periods and source locators before verifying
individual revenue observations. An absence claim requires a complete
period inventory from the relevant consolidated statement. If a year is
displayed or the period inventory is unresolved, a missing verified
observation is an evidence gap. Retain independently verified growth
operands with their statement and disclosure citations.
[Evidence gap checkpoint](../artifacts/phase05/EVIDENCE_GAPS.md)

## Base SEC acceptance on cited answers and grounded abstentions

Require 11 supported numeric answers and three grounded abstentions per
pass, derived from the independent development score. Keep all cases in
the denominator and treat wrong numbers, unsupported citations, contradicted
reasons and replay mismatches as blocking. The fresh cohort failed the gate
at statement extraction. The evaluation gives no basis for a planner or
retrieval change. Replace any issuer family used in subsequent development
before another acceptance measurement.
[Frozen protocol](../artifacts/phase05/HOLDOUT_PROTOCOL.md) ·
[Measured checkpoint](../artifacts/phase05/SEC_ACCEPTANCE.md)

### Freeze the Phase 6 development baseline (#36)

Use committed production revision `96fa9501f9f383d9586c165cfcda78e3323b4401`
for the pre-change run. It shares the Phase 5 acceptance production bytes
and uses the same Qwen2.5-0.5B weights, runtime, and retrieval settings.
Keep those settings through the first comparison and retain the Phase 5
acceptance evidence. Audit all 12 development issuer families and their
statement, header, and unit placement combinations before opening fresh
evaluation inputs.
[Phase 6 freeze and measurements](../artifacts/phase06/README.md)

### Establish dated revenue columns from the visible statement (#37)

Associate full dates and split month/day and year cells by visible table
columns. Preserve original locators for both parts of a split date and
inherit the scale from the statement’s unit declaration. Check the inline
amount, currency, and fiscal context against the visible observation. Use
the fiscal calendar and revenue policy notes for verification. Cite the
applicable acquisition and pro forma disclosures for the reported
comparison. Keep the existing reviewed Apple evidence path for its issuer.
[Cisco implementation issue](https://github.com/kcinimod/frag/issues/37)

### Associate fiscal years beside a shared year-end (#38)

Use the visible cell spans when a shared year-end and its fiscal years
appear in the same row. Read the scale from the shared cell or the
statement's preamble, and check annual inline contexts and USD against
the original. Resolve split or cross-referenced accounting notes from
their visible headings and cited text. Carry the refranchising disclosure
into Coca-Cola's reported growth caveats.
[Issue #38 evidence and checks](../artifacts/phase06/PG_KO_REVENUE.md)

### Preserve fiscal labels and week-based reporting dates (#39)

Keep a displayed fiscal label with its observation even when the period ends
in the next calendar year. For the split Fiscal header, associate labels by
column and derive the periods from the cover date and disclosed fiscal
calendar. Require the inline context to agree with those periods. Use the
shared visible statement path for titles inside or outside the table and
retain visible observations with an explicit verification gap when the inline
evidence is missing.
[Issue #39 evidence and checks](../artifacts/phase06/GE_HD_UPS_REVENUE.md)

### Cite original fiscal dates for unequal day counts (#40)

When an equal-length request is withheld over different day counts, link
the verified inline contexts alongside the two original revenue cells.
The dates let readers check the inclusive day counts and keep the filed
amounts available. Preserve the citation shape of earlier validation
records through replay.
[Issue #40 evidence and checks](../artifacts/phase06/GROUNDED_EVIDENCE.md)

### Score truthful gaps and cited companion evidence (#41)

Classify a truthful evidence gap on an answerable case as incomplete.
Record a verified companion on incomplete growth when the observation agrees
with reviewed original evidence and its opened citations support it. Keep
both results outside the supported-answer and grounded-abstention counts.
Use the frozen Phase 5 checks for numeric answers, citations, and replay.
[Phase 6 scoring controls](../artifacts/phase06/README.md#phase-6-scoring-controls)

### Compare the Phase 6 development candidate against the frozen baseline (#42)

Measure the committed candidate with the original opened and earlier inputs
and the frozen planner and retrieval settings. Score original statement
extraction separately from verification. Count historical GE FY2018 as a
matched provisional observation and keep Apple FY2024 as an incomplete
regression while the original's identity and disclosures need verification.
[Development gate results and replay](../artifacts/phase06/DEVELOPMENT_GATE.md)

### Seal the Phase 6 fresh SEC holdout (#43)

Reserve entire issuer families, including their amendments, alternate copies,
and related questions. Keep preserved originals and questions in a runner
archive. Keep expected results, original evidence locators, and the
independent review in a scorer archive. Publish only aggregate findings and
the archive digests. Release runner inputs when the acceptance freeze is
recorded and keep the scoring references with the scorer.
[Fresh holdout custody](../artifacts/phase06/SEC_HOLDOUT.md)

### Preserve the first fresh acceptance decision (#44)

Bind the published decision to the frozen protocol and the original cold,
warm, and socket-blocked runs. Keep the independent references in scorer
custody and publish the digest of the full score for exact reproduction.
Preserve the failed decision and the evidence for each stop.
[Fresh acceptance checkpoint](../artifacts/phase06/SEC_ACCEPTANCE.md)

### Verify year-only fiscal headers against the disclosed calendar (#48)

Associate the revenue cells with the visible year columns and units. Use the
fiscal-calendar disclosure to map each fiscal label to its stated end date
and week count, then corroborate the mapping with the cell's inline context.
Cite the calendar disclosure on both reported growth and an equal-length
abstention. Retain both verified operands when the requested comparison
withholds the percentage.
[Target validation](../artifacts/phase06/TARGET_REVENUE.md)

### Corroborate January fiscal periods from Note 1 (#49)

Match the dated column to the disclosed last-weekday rule and the annual
week count. Preserve the period derived from the visible statement and
calendar when inline XBRL is absent. Verification also requires agreement
with the inline fact, entity context, and currency unit. Cite the original
comparative presentation, consolidation, fiscal calendar, and revenue
recognition disclosures for verified NVIDIA results.
[NVIDIA validation](../artifacts/phase06/NVIDIA_REVENUE.md)

### Verify fiscal years across three consolidated statement layouts (#50)

Use the shared year-end, a full date in the first period cell, or a disclosed
fiscal calendar to establish the visible period columns. Verify the filing
cover, statement units, inline context, and applicable disclosures before
answering. Preserve the names of unnumbered original disclosures in citations.
[Ford, McDonald’s, and Disney validation](../artifacts/phase06/FORD_MCDONALDS_DISNEY_REVENUE.md)

### Retain complete payloads for acceptance replay (#52)

Store regenerated results and opened citation responses so scoring can
verify equality independently. Treat missing payloads and replay
differences as blocking findings. Preserve the #44 workflow by exporting
its evaluator and production snapshots from their pinned commits.
[Exact offline replay](../artifacts/phase06/EXACT_REPLAY.md)

### Review enclosing citation spans for the opened cohort (#53)

Bind the reviewed citation excerpts to the sealed scorer archive and the
original filing bytes. Each added span must enclose the sealed disclosure
it supports. Use this separate review and the stricter development gate
only for the opened #44 cohort.
[Opened-cohort gate and citation review](../artifacts/phase06/CONTINUATION_GATE.md)

### Bind continuation custody to the passed development gate (#54)

Keep the new seal and issuer and layout audit distinct from the historical
#44 receipt. Keep case-specific evidence in scorer custody. Recheck the
issuer lineages and layout inventory at the acceptance freeze before
releasing runner inputs. [Continuation holdout custody](../artifacts/phase06/CONTINUATION_HOLDOUT.md)

### Record the second fresh Phase 6 decision (#45)

Retain the #54 run with its fixed production and evaluation revisions and
the separate scoring archive. Both passes failed the gate and exactly
reproduced their results and citation sets offline. Keep #44's original
result and scoring policy as the historical checkpoint.
[Second fresh acceptance decision](../artifacts/phase06/CONTINUATION_ACCEPTANCE.md)

### Bound model-only selection by visible table and row order (#57)

Present every visible table and row in source order, splitting long row
text across batches. Constrain each decision to the current batch's stable
row IDs and explicit abstention. Compare nominations in further bounded
batches. Apply the same original-cell checks as rules alone to the final
selection and retain each model response for offline replay.
[Model-only selection and evidence](../artifacts/phase06/REVENUE_SELECTION_MODEL.md)

### Reserve an issuer-disjoint extraction holdout (#59)

Use original domestic 10-K primary documents for the generalization check
and retain the corresponding scoring evidence separately. Include a primary
document whose consolidated statement is incorporated from an exhibit and
a synthetic statement with a plausible division revenue distractor. Recheck
the frozen development inventory against the sealed lineage and original
identities before releasing the runner archive.
[Extraction holdout custody](../artifacts/phase06/REVENUE_SELECTION_HOLDOUT.md)

### Reserve separate cohorts for the expanded extraction audit (#65)

Select issuers before reviewing originals and record the statement
layouts and fiscal periods from displayed filing evidence. Keep
development originals and reviewed references available for diagnosis.
Reserve a separate issuer cohort and keep its runner inputs in separate
custody from its expected outcomes and Company Facts through the
candidate freeze.
[Expanded cohort custody](../artifacts/phase06/EXPANDED_EXTRACTION_COHORTS.md)

### Freeze the expanded extraction baseline (#66)

Use the #65 preparation revision as the production baseline for both
the 12 new development filings and the four #61 regressions. Replay
ordinary selection before supplying reviewed statement coordinates to
the mapper. Preserve inline checks using reviewed observations and record
whether the mapper can supply the existing verifier's statement policy.
Count exact observations and verified facts independently. Replay the
earlier and opened filing workflows against their retained full result
and citation payloads.
[Expanded extraction baseline](../artifacts/phase06/EXPANDED_EXTRACTION_BASELINE.md)

### Retry extraction through original locators (#70)

Run standalone extraction first and limit model input to the first stop
and bounded excerpts from candidate statements. Resolve model coordinates
against the original table grid. Derive fiscal labels from the displayed dates
and the filing's fiscal year focus. Carry the original verifier's requirements
through the retry and score exact mappings separately. Keep independently
reviewed references in the offline scorer.
[Local filing repair pilot](../artifacts/phase06/FILING_REPAIR.md)

### Bind the expanded revenue statement to the filing registrant (#73)

Use a company caption in the selected statement's header or an independent
audit opinion that explicitly identifies its title and every displayed year-end.
Reconcile the issuer name with the cover and the SEC entity in each revenue
cell's inline context. Treat competing or contradictory issuer evidence as
unresolved. Accept the supplied Delaware suffix when the original cover
confirms the incorporation jurisdiction and the statement corroborates the
registrant name.
[Issuer evidence and offline checks](../artifacts/phase06/STATEMENT_ISSUER_REVENUE.md)

### Defer browser and CLI integration after the expanded holdout (#68)

The frozen candidate matched all reviewed annual cells and reporting
periods for seven of the required eleven issuers. It issued zero incorrect
numeric answers but grounded zero of four absent-period controls.
Publish the exact mappings, lookup outcomes, and offline replay for both
revisions. Defer browser and CLI integration at this checkpoint.
[Expanded extraction decision](../artifacts/phase06/EXPANDED_EXTRACTION_HOLDOUT.md)

### Verify consolidated revenue with lettered accounting policies (#75)

Bind Note A to the consolidated financial statements, the statement issuer,
and the observation's fiscal period. Retain bounded original locators for the
consolidation, sales recognition, returns, and stored value disclosures that
support each observation. A conflicting or inapplicable disclosure leaves an
explicit applicable-notes gap on the affected observation. Comparison
compatibility is evaluated independently. The filing-repair CLI stays on
its recorded verification rules during standalone development.
[Applicable notes and offline replay](../artifacts/phase06/APPLICABLE_REVENUE_NOTES.md)

### Assess each adjacent reported growth pair from standalone evidence (#76)

Bind compatibility to the requested pair of verified observations from
the same consolidated statement. Use the original fiscal-calendar
disclosure and inline periods to qualify unequal weeks. Withhold the
percentage when the request requires equal lengths or when the applicable
comparison evidence leaves a gap. Preserve the verified lookups and cite
the original evidence for the decision.
[Comparison review and offline replay](../artifacts/phase06/REPORTED_REVENUE_GROWTH.md)

### Fresh revenue lookup checkpoint (#85)

The #64 checkpoint does not support considering standalone integration.
Both tested revisions matched all reviewed annual mappings on 7 of 12
fresh issuer families and grounded zero of four standalone absent-period
controls. The existing filing workflow grounded one control. The
independent score and original citations reproduced offline.
[Evaluation and reproduction](../artifacts/phase06/FRESH_LOOKUP_HOLDOUT.md)

### Keep reviewed extraction examples in the local repair pilot (#86)

Generate draft diffs from preserved repair records and use the independent
reference to check each proposal before approval. Share approved layout
guidance with the local fallback on other issuer families. Use the target
filing to resolve the physical cells and apply the existing verification
checks. The paired pilot showed no gain in verified facts or grounded
abstentions. Keep Qwen3 14B for drafting with maintainer review.
[Comparison and offline replay](../artifacts/phase06/REVIEWED_EXTRACTION_PILOT.md)

### Test applicable-note discovery first (#89)

The four-issuer trace found an upstream disclosure discovery stop in all 12
lookups. The next experiment should measure original-span discovery with
statement selection, applicability checks and verification held fixed.
[Audit and experiment scope](../artifacts/phase06/CROSS_ISSUER_NOTES_AUDIT.md)

### Retain applicable-note discovery as a diagnostic (#90)

The discovered consolidation and recognition passages reach the existing
accounting-policy checker across all four opened issuers. The checker still
accepts zero of the 12 lookups. Keep the discovery experiment offline and
evaluate applicability and full disclosure coverage before considering a
rollout. Reserve acceptance for a separate fresh cohort.
[Experiment results and replay](../artifacts/phase06/APPLICABLE_NOTE_EXPERIMENT.md)

### Measure ancillary discovery separately from applicability (#90)

The expanded diagnostic covers all 62 reviewed disclosure group-years on
the four opened filings. Use the original excerpts for future applicability
work and keep fresh-cohort coverage and acceptance separate.
[Expanded discovery replay](../artifacts/phase06/EXPANDED_NOTE_DISCOVERY.md)

### Hold Qwen search fixed for original-cell extraction regression (#95)

Replay the saved Qwen nominations and the independently reviewed rows when
evaluating future fiscal-header and monetary-scale changes. Score exact
observations across all five revenue rows and retain the synthetic and Meta
FY2021 controls. A separate spec will define extraction changes.
[Baseline and retained traces](../artifacts/phase06/ORIGINAL_CELL_EXTRACTION_BASELINE.md)

### Anchor annual statement columns to original fiscal evidence (#97)

Bind visible period headers and physical value cells before comparing the
same-issuer tagged durations. Use the filing's fiscal year focus to name
consecutive annual intervals, including calendar-year rollovers. Keep
the #95 baseline and the candidate's per-field results available offline.
[Fiscal period results and replay](../artifacts/phase06/ORIGINAL_CELL_FISCAL_PERIODS.md)

### Verify statement ownership of monetary captions (#99)

Reopen the monetary declaration and statement heading in the original
filing. Use a saved model caption ID as a locator when the original scan
cannot reach the declaration. Require structural scope before comparing
currency, scale, and signed amounts, and retain both locators on the
provisional observation.
[Caption ownership results and replay](../artifacts/phase06/ORIGINAL_CELL_CAPTION_SCOPE.md)

### Use Qwen3 4B to search unfamiliar filings

Use Qwen3-4B-Instruct-2507 to nominate the consolidated statement table and
row for an unfamiliar filing. Hold those nominations fixed while improving
evidence verification. Reopen the original evidence to establish the physical
value cell, reporting period, statement scope, currency and scale, signed
Inline XBRL amount, and applicable notes. Keep the observation provisional
until those checks pass, and report the first evidence gap when a check fails.
[Search results and replay](../artifacts/phase06/UNFAMILIAR_FILING_SEARCH.md) ·
[Original-cell replay](../artifacts/phase06/ORIGINAL_CELL_CAPTION_SCOPE.md)

### Qualify live annual row search on opened filings (#102)

Resolve the annual lookup before asking Qwen3 4B Q4_K_M to find the
consolidated revenue row. The original question determines the fiscal
observation after the row is selected. Require original statement and
disclosure verification before allowing the standalone answer. The opened
qualification supports carrying this configuration and the current rules-only
baseline into a separately scored holdout. Lockheed Martin FY2021 remained
an evidence gap in both paths.
[Opened gate, limits, and replay](../artifacts/phase06/OPENED_LIVE_LOOKUP.md)
