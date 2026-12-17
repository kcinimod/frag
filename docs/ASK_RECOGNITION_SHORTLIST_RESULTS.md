# Recognition shortlist trial results

The model-selected shortlist did not clear either outstanding recognition
gap. The second prompt recovered relevant policy candidates and preserved
Forestar's verified result. Nucor still fell from verified to provisional
because an applicability decision remained open. The trial did not meet
the criteria to advance to Ask integration. [Trial and issue](https://github.com/kcinimod/frag/issues/252)

## Original filing results

| Case | Current shortlist | First prompt | Prompt with examples | Original paragraphs sent |
| --- | --- | --- | --- | --- |
| CDW FY2024 | Provisional | Provisional | Provisional | 333 of 451 |
| Dollar Tree FY2024 | Provisional | Provisional | Provisional | 255 of 357 |
| Nucor FY2024 | Verified | Provisional | Provisional | 260 of 282 |
| Nike FY2025 | Verified | Verified | Verified | 261 of 348 |
| Forestar FY2025 | Verified | Provisional | Verified | 243 of 243 |
| Forestar missing consolidation | Withheld | Withheld | Withheld | 243 of 243 |

The first prompt made no shortlist selections across 68 scan calls.
The exact prompts show that the model saw all eight passages nominated
by the current CDW recognition agent and two of Nucor's three nominated
passages. The shortlists were empty even when an operative policy was
in the input. Forestar and Nucor still had checked policy coverage through
the existing recovery checks, but an open recognition discovery decision
kept their results provisional.

The second prompt changed only the shortlisting instructions. It showed
concrete examples of recognition timing and made explicit that a policy
for one stream qualifies. It selected 14 CDW passages, six outside the
current pool, and four Dollar Tree passages, three outside the current
pool. The existing recognition agent nominated seven CDW and one Dollar
Tree passage. The unchanged coverage checks still did not establish the
timing for CDW's Other(2) or Dollar Tree's Other revenue.

With the second prompt, Nucor retained 10 of its 11 originally cited
recognition spans and coverage for all 11 streams. Review of a nominated
passage left an unresolved distinction between over-time recognition and
shipment. Nike retained all four original recognition spans, and Forestar
retained all three. Their reported amounts were unchanged. The synthetic
Forestar control withheld the amount throughout.

Each model variant ran 10 to 12 shortlist calls per filing. Across the six
cases, the baseline made 169 model completions, the first prompt made 230,
and the second made 236. Exact baseline replies were reused when requests
matched. Observed endpoint times included this reuse and concurrent runs,
so they are recorded as trial timings rather than serving latency estimates.
Four filings reached the cap with narrative still unscanned. The trial
therefore leaves open what a full scan could find in those filings.

All 18 endpoint results reproduced with network access blocked. All 741
links opened from the captured results and reopened during replay.

## Timing and scope prompt refinements

Two additional prompts used the original trial's inputs, budget, and
review. The first asked for passages with both a timing rule and its
scope. The second also admitted explicit accounting-policy cross-references
that map a revenue stream to a timing rule. Both prompts found new CDW
sources. Dollar Tree's shortlist added 21 new passages with the second
prompt. Neither variant established timing for either residual stream.

| Case | Timing and scope prompt | Prompt with note links |
| --- | --- | --- |
| CDW FY2024 | Withheld after a conflict finding | Provisional |
| Dollar Tree FY2024 | Provisional | Provisional |
| Nucor FY2024 | Provisional | Provisional |
| Nike FY2025 | Verified | Verified |
| Forestar FY2025 | Verified | Verified |
| Forestar missing consolidation | Withheld | Withheld |

The original CDW FY2024 10-K says billed freight enters net sales when
the underlying product revenue is recognized (`8:1321905`). Its Other(2)
footnote identifies delivery charges as one example (`8:2298817`). Those
passages establish timing for freight and leave the rest of the category
uncovered. A newly nominated, separate policy for vendor-delivered services
(`8:1319299`) applies net presentation at the point of sale. The existing
applicability reviewer called it conflicting in the first refinement, so
that run withheld the CDW amount. The second refinement was provisional.

Dollar Tree's statement includes $17,565.8 million of net sales and $12.7
million of Other revenue in $17,578.5 million of FY2024 total revenue. The
original Other revenue cell uses `us-gaap:RevenueNotFromContractWithCustomer`.
The cited recognition policy (`8:1020772`) describes when merchandise
sales and gift cards enter revenue. It leaves the timing of the separately
reported Other revenue line open.

Both refinements sent Nucor's original Racking Group paragraph
(`12935:5712`). The paragraph specifically says its supply and installation
contracts are recognized over time. The unchanged applicability review
marked it unresolved because it was looking for a tie to shipment. This
is a review problem for a correctly retrieved stream-specific policy.
Both runs still established timing coverage for all 11 Nucor streams.

The original recognition shortlist remains the serving configuration.
The bounded trial cannot establish that every unscanned passage is
irrelevant. Its evidence supports a separate applicability review change
for Nucor and a targeted evidence search for the residual streams before
reconsidering the shortlist replacement.

All 12 refinement results reproduced offline and all 501 returned links
reopened. The [refinement capture](../artifacts/phase06/recognition-shortlist-refinements-252.zip)
contains the original scope audit, prompts, updated runner, and exact
model tapes. Its SHA-256 is
`869db40fcbafa01664fa050620f63693bbd3cf5c7ddccd0a9ef3cb885b39ba20`.

## Replay in the FRAG workspace

The [capture](../artifacts/phase06/recognition-shortlist-trial-252.zip)
contains the trial runner, scoring script, case manifests, exact model
tapes, and endpoint receipts. It reuses the original SEC payloads from the
earlier Ask cohort. `prepare_inputs.py` verifies every original response
against its saved SHA-256 before reconstructing the trial inputs.
The capture SHA-256 is
`781338a87c8e8d1d1269166f8ff4c6cd5a79691bb8cecadfa1a9ec4c7686d54c`.

Run from the FRAG workspace root with the `unified-ask` worktree and its
existing virtual environment. Extract into a workspace without a previous
copy of the capture. Replay uses the unchanged Ask code at `c01b304`.

```powershell
$fragTrial = 'build/ask-recognition-shortlist-252'
$env:PYTHONPATH = 'build/unified-ask/src;build/semantic-197-152/scripts;build/semantic-197-152/artifacts/phase06;build/step3-disclosure-extras'
Expand-Archive -LiteralPath build/unified-ask/artifacts/phase06/recognition-shortlist-trial-252.zip -DestinationPath .
& build/unified-ask/.venv/Scripts/python.exe -B "$fragTrial/prepare_inputs.py"
foreach ($arm in @('baseline', 'model', 'model-recall')) {
    $env:FRAG_SHORTLIST_ARM = $arm
    foreach ($case in @('cdw', 'dollar-tree', 'nucor', 'nike', 'forestar', 'forestar-missing')) {
        & build/unified-ask/.venv/Scripts/python.exe -B "$fragTrial/run_trial.py" `
            --inputs "$fragTrial/inputs/$case/inputs.json" `
            --output "$fragTrial/reproduced/$arm/$case" `
            --replay-from "$fragTrial/results/$arm/$case/live" `
            --assets build/unified-ask/web/dist
        if ($LASTEXITCODE) { throw "Replay failed for $arm/$case" }
    }
}
& build/unified-ask/.venv/Scripts/python.exe -B "$fragTrial/score_trial.py" "$fragTrial/results" model model-recall
```

To replay the refinements, extract their capture over the restored initial
capture, replacing the trial scripts, and run the same loop for
`model-scoped` and `model-linked`. The scoring command takes all four arm
names when both captures are present.
