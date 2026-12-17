# Stream-review regression and Step 4 evidence checks

Can the published stream review preserve the 64 archived request outcomes
and release evidence correctly for unfamiliar original filings? Run Ask
at `8eb0e52` with the same pinned local reviewer. The comparison baseline
for the archived cases is `provisional-verified` at `c01b304`. Reuse a
retained model response only when its exact request matches. Freeze each
new filing and its expected evidence before asking the model.

## Fixed inputs

- The 64 archived requests, including warm repeats and the synthetic
  missing-consolidation control.
- FIGS FY2024, which uses a common point-in-time transfer rule for apparel
  products and separately discusses gift-card breakage.
- Camping World FY2024, which discloses timing when work is performed and
  when e-commerce products ship in the same revenue category.
- Stabilis Solutions FY2025, whose revenue breakdown includes a residual
  Other line with an example of cost-plus customer rebilling.
- Step 4 cases for a verified compatible pair, a provisional compatible
  pair, an unsupported pair with a citable companion amount, and an
  explicitly requested equal-length comparison when the original weeks
  differ. Include a same-filing original comparison for a new issuer.

## Scoring and decision

On the archived cases, compare result status, normalized amounts, growth,
original citation reopening, and remaining evidence-gap classes. Inspect
every change and replay every run offline. On the new cases, independently
check issuer, accession, annual periods, original statement amounts, scope,
and operative timing evidence. Record the first stage that fails. A real
disclosure gap can correctly produce a provisional or withheld result.

Step 4 checks whether the evidence supports the requested observation or
pair on one original reporting basis. Verify the resulting arithmetic
whenever the workflow proceeds to calculation. A provisional input must
carry its unresolved disclosure into the result. Incompatible or missing
original operands must leave the percentage withheld.

Advance with the Step 4 results when the archived regression preserves
the established outcomes and the new cases show a supported answer or a
well-grounded gap. Record any missing support or incorrect disposition at
its originating stage. Keep the new cases out of tuning until their first
run and expected evidence are preserved.
