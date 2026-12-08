# Targeted applicable-note verification (#130)

Approved in the project conversation before measurement.

## Question and baseline

Can discovery starting from the selected consolidated statement and its original
disclosure references recover a verified revenue lookup and reduce disclosure
time on the nine opened cases below? Use the recorded #128 candidate
(`91678817ae48290f1b5c7e3904388eb0ad956c0f`) as the wider-scan baseline.

| Filing | Target fiscal years, in request order |
| --- | --- |
| Sprouts FY2024 | 2024, 2023, 2022 |
| Avnet FY2025 | 2025, 2024, 2023 |
| Deckers FY2025 | 2025, 2024, 2023 |

Preserve the frozen runner's filing order and run Avnet FY2022 after the
Avnet present-period requests as the grounded-abstention control. The nine
target cases in the retained #128 capture took 748.74 seconds in discovery
calls and 655.66 seconds in review calls. Full-lookup p95 was 393.81 seconds
using inclusive quantiles. The time and call counts come from the retained
records for those nine cases. Record lookup wall time excluding server startup.
Use the independently reviewed spans in the #124 scorer archive for passage
coverage, including Sprouts' consolidation, recognition, and ASC 606 lead-in,
Avnet's consolidation, recognition, and gross-versus-net policy, and Deckers'
consolidation, recognition, disaggregation and FY2025 held-for-sale disclosure.
[Baseline records](../fiscal-period-regression/README.md)

## Candidate and fixed inputs

Limit discovery to original statement references, nearby notes context, and
corroborating original policy passages and tables selected by filing structure
and revenue relevance. Retain the headings, lead-ins, annual columns and
footnotes needed to interpret those passages. Reuse discovery for the same
original filing and selected statement. Review applicability against the
specific observation on each request. Keep unresolved references, incomplete
review, and conflicts visible as evidence gaps.

Use the same original bytes, questions, value cells, intervals, fiscal-year
links, and monetary evidence as #128. Replay the retained pre-disclosure
requests and replies for the evidence comparison. In the normal lookup timing
run, use the pinned Qwen3-4B-Instruct-2507 Q4_K_M weights, llama.cpp build and
inference settings from #128, with the same per-filing request order. Check
upstream evidence against the retained result for each case, and report any
drift before interpreting timing gains. Keep the baseline and its scorer
intact. Keep independent passage annotations out of lookup and model inputs.

## Scoring and replay

- Through normal annual lookup, record the returned answer or evidence gap,
  original period evidence, lookup ledger, and reopenable citations. Compare
  both discovery routes with independently reviewed passage locators by case
  and required topic, including qualifications. Check the shorter route
  against missing, conflicting, out-of-period, wrong-scope, and truncated
  evidence at the same lookup boundary.
- Require at least one newly supported numeric answer with its original value
  and all required applicable disclosures reopened. Preserve all nine exact
  fiscal-year links, existing period evidence, and Avnet FY2022's grounded
  abstention. Require zero incorrect fiscal-year links and zero incorrect or
  unsupported numeric answers.
- Require lower aggregate disclosure time and lower full-lookup p95 for the
  same nine cases. Report discovery and review separately, cold first-per-filing
  time, later lookup time, live calls, reuse, and truncation. Record elapsed
  disclosure stage time and compare model-call wall time on the same basis as
  the historical capture. Apply no absolute latency threshold.
- Retain requests, replies, canonical case records, score, and live timing
  records. Use the capture and replay boundary to reproduce the canonical case
  records and score byte for byte with sockets blocked. Record exact replay
  commands.

Use the result to decide whether the disclosure route qualifies for the
combined opened-cohort check. Production adoption and a fresh held-out run
require a separate decision under [#129](https://github.com/kcinimod/frag/issues/129).
