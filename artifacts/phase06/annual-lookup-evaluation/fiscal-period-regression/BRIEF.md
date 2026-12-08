# Opened-cohort fiscal-period evaluation (#128)

Approved in the project conversation before live inference.

Do the combined #126 annual interval and #127 fiscal-year naming changes improve
evidence coverage enough to justify a fresh evaluation?

Compare the normal annual revenue lookup at baseline
`e9f32241031657edf2da849a1d9deb7032b92b09` and candidate
`91678817ae48290f1b5c7e3904388eb0ad956c0f`. Enable both recovery options in the
candidate. Use the same 40 opened #124 questions across 12 preserved filings, in
the frozen runner's order. Keep original bytes, Qwen3-4B-Instruct-2507 Q4_K_M
weights, llama.cpp runtime, inference settings, same-filing reply reuse, and
independently reviewed scoring references fixed. Take fresh measurements for both
arms. Exercise normal statement and row selection, monetary verification, and
applicable-note review. Record the focused #126 and #127 diagnostics separately.

Score exact original revenue cells, annual intervals, and issuer fiscal-year
links independently against the 36 reviewed cells, and retain per-question
counts across all 40 lookups. Report supported answers, grounded abstentions,
evidence gaps, incorrect or unsupported answers, reopened citations, actual
model calls, reused replies, and latency excluding server startup. Identify the
stages responsible for gains and regressions.

Require zero incorrect fiscal-year links and zero incorrect or unsupported
numeric answers. Use the observed improvements and regressions to decide whether
to propose a fresh evaluation. Retain per-case requests, replies, citations,
gaps, timings and scores. Reproduce all 80 canonical case records and the score
byte for byte with sockets blocked, and publish the PowerShell replay commands.
