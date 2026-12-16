# Ask issuer regression refinements

The 50-issuer regression showed three failure modes in the Ask serving
path. The request, filing, or statement job can reject a valid original
before disclosure review. A recovered provisional observation can lose its
original evidence links when Ask withholds the answer. A numeric answer can
match the statement and omit a qualification identified in the independent
filing review. [Issue map](https://github.com/kcinimod/frag/issues/237)

## Acceptance

- Resolve the recorded single-issuer Lyft FY2024 request. Keep the
  two-issuer clarification with no SEC requests.
- Use the verified identity and fiscal-period evidence for Avnet's eligible
  original. Establish the correct original HEICO FY2025 consolidated
  statement observation before disclosure review. Keep original evidence
  checks on the issuer, date, scope, amount, and units.
- For Chemed, Cavco, and HealthEquity, preserve original links they can
  reopen while the answer is withheld. Replay must reproduce the evidence
  gap and its original citations without a model call or SEC download.
- Find original qualification evidence for Lockheed Martin's booking-rate
  adjustment and CES sale, and Forestar's related-party scope. Reopen the
  model's nominations against the original and apply the established release
  checks. A case with an unresolved material qualification remains
  provisional. The missing-consolidation-policy control must still withhold.
- Compare original amounts and reopened citations with the frozen references.
  Exercise warm annual reuse, a quarterly answer, comparable growth, and saved
  offline replay.

The regression compares the current Ask endpoint with its recorded
pre-refinement results. The question, original filing, SEC payload,
Qwen3-4B Q4_K_M reviewer, and scored evidence checks are held fixed. The
selected regressions cover the three observed failure modes and previously
supported paths.

## Verification

The first endpoint pass covered 24 requests. The acquisition follow-up
repeated eight requests against the additional original scope review.
All 32 reproduced offline, and all 768 returned links reopened from their
originals.

- Lyft resolved its explicit FY2024 and matched the statement amount of
  USD 5,786,016,000. Avnet selected its eligible original and HEICO
  established the original observation. Their public answers still
  withhold revenue at breakdown verification.
- Chemed, Cavco, and HealthEquity withheld numbers and returned 61, 36,
  and 13 original evidence links in their cold runs, respectively.
- Lockheed Martin cited the original booking-rate adjustment and CES
  continuing-operations presentation. Forestar cited the original
  D.R. Horton ownership and concentration evidence. The missing-policy
  control withheld the amount.
- The acquisition follow-up cited AbbVie's original acquired operating
  results and the original Hershey Sour Strips and O'Reilly Vast Auto
  inclusion dates. The full archived disclosure-span audit still flags
  surrounding material for those three issuers. The Lyft answer also
  leaves some independently reviewed disclosure spans partly uncited.
- Previously issued annual citations and pinned validation records
  remain reopenable. Live Ask requests use a new review receipt version
  so older review results are rechecked under the current qualifications.

The retained local cases, captures, and replay commands are under
`build/ask-refinements-2026-12-17/`.
