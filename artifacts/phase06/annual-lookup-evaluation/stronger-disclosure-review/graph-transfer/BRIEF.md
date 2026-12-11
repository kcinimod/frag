# Refined disclosure review with model-selected context

Approved in the project conversation before live inference.

## Question and decision

How many of the 19 gaps from #168 does the five-case prompt refinement
resolve when the model has to choose what original context to open?
Treat 19 resolutions as the target. Use the verified gap count and
remaining stopping points to judge transfer to the full opened cohort.

## Baseline and changes

Use the retained [#168 final capture](../../bounded-disclosure-review/final-capture.zip)
at `0fff8bc5e75828fa33565ecc54be7df6eb2ae872` and lookup revision
`0624ba66f947e3074ec90114285e52167be9bb77`. Keep the 40 questions,
12 original filings, order, 661 legacy request and reply records,
frozen scorer, lookup code, graph actions, budgets, citation checks,
and answer-release checks. The historical baseline has 17 verified
numeric answers, four grounded abstentions, and 19 gaps.

Use the same Qwen3-8B Q4_K_M weight hash, native Jinja template with
`enable_thinking=false`, b6500 Vulkan runtime and 8,192-token context
as the [prompt refinement](../prompt-refinement/README.md), for graph
calls only. Use [the selected instruction](../prompt-refinement/disclosure-reasons.txt)
with normalized text SHA-256
`411979cd1323ce454276ab8d0b9470a563b7be0f665a9ddfb3a930abc2a2cca2`.
Keep the original #168 instruction for initial graph requests where
there is no opened context. Once there is context, prepend graph
instructions that map the nominated topic to the disclosure under
review and allow another eligible open. Make the fixed-context
decide-only instruction conditional on concluding. Send those requests with
the schema property order used in the winning fixed-context run.
The historical comparison measures this configuration as a whole,
including both the graph model and the decision instruction changes.

## Scoring and records

Require all 17 verified numeric answers and four grounded abstentions
to survive, every emitted citation to reopen, and zero incorrect or
unsupported numeric answers and zero unsupported abstentions. Reopen
the original filing evidence and review the reasoning for every proposed
gap closure before counting it. Report every unresolved case and its
stopping point. Retain the request and reply ledger, graph opens,
timings, frozen score and independent judgments. Replay all 40 records,
the score and the comparison with sockets blocked.
