# Broaden consolidation evidence discovery and preserve replay records

## Problem

Ask can withhold an annual revenue observation when its original consolidation
policy falls outside the opening numbered notes. A synthetic control reproduced
the failure by changing Forestar's Note 1 heading to Note A. Separately, saved
disclosure review and planner records have reproducibility failures even when
their verified answers still agree.

## Approved behavior

- On the normal exact provisional annual Ask path, build the opening evidence
  pool from original numbered or lettered financial statement notes. Use a
  bounded second pass over later original notes when the first pass establishes
  no usable consolidation evidence. Show both passes and their outcomes in the
  trace when executed. Keep the local model responsible for proposing original
  references, and reopen and verify those passages through existing evidence
  checks. Preserve the other disclosure and answer-release requirements.
- Confirm historical receipt differences before making a compatibility change.
  Keep historical saved records. Give emitted records with added review
  metadata an unambiguous schema version and use a version-aware replay
  comparison for metadata proven absent from historical schemas. Keep checks
  exact for requests, selected evidence, decisions, answers and citations.
  Diagnose planner request drift before deciding whether replay must restore
  historical inputs or handle a metadata-only difference.

## Verification brief

Compare the existing bounded numbered-note path with the proposed lettered
and later-note discovery. Use preserved original filings and the same
questions, local model, release gates and evidence checks. Include Forestar,
an original filing with lettered notes, a later-policy case, and an issuer
whose dimensioned breakdown already verifies. Label synthetic controls.
Record original citations, answer or abstention, pass count, warm reuse and
offline replay. A case that never reaches the applicable path supplies no
evidence for that path. Retain the inputs and results. Use this comparison to
assess layout coverage and any change in unsupported answers or withheld
answers.

For replay compatibility, compare current outputs with immutable historical
records. Verify that changing a model input, decision, answer or citation
still fails the comparison.

## Results

The paired Ask runs used Qwen3-4B Q4_K_M and the same preserved original
filings. Both runs verified Forestar FY2025 at USD 1,662,400,000 and Urban
Outfitters FY2025 at USD 5,550,666,000. The original Lockheed Martin FY2024
and Meta FY2024 reached consolidation review and remained withheld for
recognition timing and breakdown reconciliation respectively.

The lettered and late-policy synthetic Forestar controls withheld revenue on
the baseline. The new opening pass verified the Note A control at HTML
8:732537. The later pass verified the relocated Note 8 policy at 8:888869
after the opening pass found no evidence. Both controls returned the same
original statement amount and reused the completed review on the warm request.
Offline playback reproduced the recorded responses, trace decisions and
citations.

The original Buckle FY2024 Ask request stopped before disclosure review
because statement extraction did not establish an observation. A separate
disclosure-boundary diagnostic supplied the independently verified original
statement cell. The baseline found no consolidation passage. The new path
verified Buckle's genuine A-heading policy at HTML 8:673799. The diagnostic
still withheld the amount for missing breakdown evidence and replayed the
same decisions offline.

An additional original Nike FY2025 run reached exact provisional disclosure
review. The Basis of Consolidation paragraph at HTML 8:1640319 is under
unnumbered headings. Neither pass had note passages to send to the model.
Ask withheld the amount and offline replay reproduced that result.

The 12 established cases in the standalone historical cohort again matched
their saved bytes with the recorded historical planner alias. The live
lookup runner retained its current alias. Version-aware comparison of
older annual disclosure records keeps the original artifacts intact.

The paired input manifests, model captures and replays are retained under
`build/ask-note-coverage-228` in the workspace.
