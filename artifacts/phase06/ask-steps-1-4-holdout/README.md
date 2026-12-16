# Unified Ask Steps 1–4 fresh-issuer pilot

[Evaluation protocol](../../../docs/ASK_STEPS_1_4_HOLDOUT_SPEC.md) · [GitHub issue #211](https://github.com/kcinimod/frag/issues/211)

## Results

Ask interpreted all six requests correctly. It preserved the intended
original for two of the five numeric requests. Both reached evidence
checking and withheld the answer. The five numeric requests include one
repeat of the Chemed question. No unsupported figure was released.

| Case | First observed stop | Recorded outcome |
| --- | --- | --- |
| Chemed and Comfort Systems USA FY2024 | None | Ask asked which issuer to use and made zero SEC requests. |
| Chemed FY2024 revenue | Step 2 | The tagged cover date contains the month and day. The visible year is split across separate HTML elements. The annual cover parser returned no full date, so Ask did not preserve the 10-K. [Chemed 10-K](https://www.sec.gov/Archives/edgar/data/19584/000156276225000038/che-20241231x10k.htm) |
| Badger Meter Q3 FY2024 revenue | Step 2 | The filing nests the fiscal-year tag inside the reporting-date tag. The parser captured the outer date and did not register the nested year. Ask declined the 10-Q after nine candidate filing requests. [Badger Meter 10-Q](https://www.sec.gov/Archives/edgar/data/9092/000095017024115576/bmi-20240930.htm) |
| Comfort Systems USA FY2023 to FY2024 revenue growth | Step 4 was the first definite failure | Ask acquired the FY2024 10-K and found both correct statement values in the ranked evidence. They stayed provisional because applicable disclosures were unverified. Step 3 disclosure retrieval is indeterminate from the trace. No growth rate or original citations were returned. [Comfort Systems USA 10-K](https://www.sec.gov/Archives/edgar/data/1035983/000155837025001222/fix-20241231x10k.htm) |
| Cavco Industries FY2025 revenue | Step 3 | Ask acquired the correct 10-K and the model nominated the correct `Net revenue` row. The workflow did not establish the fiscal-period evidence and produced no observation. It never reached the recognition scope check for the insurance premium policy. [Cavco Industries 10-K](https://www.sec.gov/Archives/edgar/data/278166/000027816625000057/cvco-20250329.htm) |
| Chemed FY2024 revenue, repeated | Step 2 | The first attempt had preserved no filing. Ask repeated the two filing downloads and failed at the same cover date. |

A separate opened Cavco control confirmed warm filing reuse. The cold
request made four SEC requests and preserved the target 10-K. The repeat
used the same saved original and made zero SEC requests. It reproduced
the same evidence gap. This control is outside the six-case pilot score.

All 17 filing requests in the complete pilot received captured HTTP 200
responses. Twelve were for other accessions inspected during acquisition.
The offline replay reproduced all six Ask responses, including trace
content with volatile run identifiers and timing fields excluded. The
replayed outcomes and stage scores matched the live run. Separately, 63
existing Ask, acquisition, and verification tests passed on opened inputs.

## Method

The measurement uses the collection Ask API with the production question
interpreter, acquisition logic, retrieval, and verifier. SEC traffic is
served from captured EDGAR responses, and the local Qwen3-4B model handles
the model calls. The issuer audit, gold references, and candidate source
are frozen before the first measured request. The Ask runner receives the
questions, SEC response map, and original filing bytes. The scorer has
the separately prepared expected values and evidence locators.

| Step | What the score checks |
| --- | --- |
| 1. Resolve request | Issuer, fiscal period, and operation, or the appropriate clarification |
| 2. Find or acquire filing | The correct preserved original and accession, cold retrieval and warm reuse, or no acquisition on clarification |
| 3. Retrieve evidence | The original statement cell for the requested period with the correct value, unit, and scope, and evidence of the applicable disclosure |
| 4. Check evidence | The support decision and original citations for the selected observations and disclosures |

The Ask API runs through its normal response. The score ends at Step 4.
The released answer is retained to audit whether a numeric answer escaped
without the required support. A clarification ends the measurement for
that question after Step 1. A warm repeat tests reuse of the first run's
source and evidence store, and counts separately from the cold questions.

## Transport correction

The first pass resolved all six requests. Its recording had the four target
filings and omitted companion filings that Ask inspects to establish fiscal
periods. The harness returned HTTP 404 for those omitted URLs and prevented
normal acquisition. The result is retained as a test setup failure.

The recovery capture adds 12 SEC originals needed to cover the existing search
windows. The questions, original responses, reference evidence, model, and Ask
source match the first freeze. The acquisition score checks that the target
filing was downloaded and preserved. Additional cold candidate downloads
remain visible as acquisition cost. The warm and clarification cases retain
their zero-download and zero-acquisition checks.

## Records and replay

The [capture archive](capture.zip) preserves both attempts, their SEC
responses and model replies, the original filing stores, the independent
references, the audit and freeze receipts, and the opened warm control.
Its SHA-256 is
`06ecfecaaba5f71b06acd6d70bc6df5a66fc018f0be0c3e8fff178be8cb42890`.
See [PowerShell replay commands](RUNNER.md) and
`expanded/live/score.json` inside the archive for the per-case checks.

None of the four issuer families appeared in 1,786 unique readable text
payloads screened across prior manifests and archives. The audit lists
paths it could not read and limits its conclusion to accessible project
records. This is a six-case pilot on one Ask version. These cases are
now available for regression replay.
