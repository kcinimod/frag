# Fresh annual revenue lookup evaluation

## Evaluation brief

Issue #104 measures whether live local row search followed by original-filing
verification produces verified annual revenue answers and grounded abstentions
on fresh issuer families. The baseline uses the rules-only standalone lookup.
The candidate uses the annual row question, Qwen3-4B-Instruct-2507 Q4_K_M, and
original-note applicability checks qualified in [#102](OPENED_LIVE_LOOKUP.md).
Keep the 12 sealed filings, 40 questions, reference, scoring code, and acceptance
criteria fixed between arms. The independent #103 review stays with the scorer.

Measure the independently reviewed table and row, exact original value and
fiscal interval, required disclosure discovery and applicability, verified facts,
supported cited answers, grounded absence, and incorrect or unsupported numeric
answers. A required disclosure group-year earns discovery credit when the
discovered passages for its topic cover the visible text of the reviewed
disclosure and linked continuations. Support also requires applicability
decisions for the observation's period, issuer, and consolidated scope whose
combined original spans cover the reviewed heading and disclosure. Answer credit
requires those spans to appear in the answer citations.

Both arms can also show discovery and applicability through original disclosure
locators attached by the standalone lookup to a verified fact for that period.
The rules arm reports those retained locators and has no separate discovery
trace for notes that never reached a verified fact.

Pass requires all three exact annual mappings for at least 11 of 12 issuers,
all three verified and fully cited answers for at least 11 of 12 issuers,
four grounded absence controls, and zero incorrect or unsupported numeric
answers. A pass supports considering a separate integration proposal. Preserve
the [historical #85 result](FRESH_LOOKUP_HOLDOUT.md).
