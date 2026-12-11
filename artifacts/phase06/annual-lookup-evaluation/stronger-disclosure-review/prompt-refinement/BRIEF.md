# Fixed-context prompt refinement

Can a more explicit decision procedure help the pinned Qwen3-8B reviewer
pass all five opened cases? The baseline is the challenger's 1-of-5
result in the original #169 comparison.

Change only the system instruction. Keep the checkpoint, quantization,
weight hash, server, chat template, decoding settings, request order,
observation, scope, excerpts, and reply schema fixed. Use the original
reviewed labels and required citation groups. Check the reason against
the original evidence and require all five cases to earn full credit
in one run. Preserve every tried instruction and reply. Iterate using
general decision rules, without issuer names, years, case IDs, or
filing locators in the instruction.

Use this check to choose an instruction for possible evaluation on fresh
cases. These five cases are open for tuning.

## First variant

Define each outcome by the relationship between the exact scope under
review and the reported observation. Ask the reviewer to distinguish
an affirmative scope mismatch from insufficient evidence, and to cite
the excerpt that establishes the relationship or shows what is missing.

## Second variant

The first draft selected inapplicable on both ambiguity controls. Test a
decision procedure that treats inapplicability as a claim requiring explicit
evidence of a separate period, reporting scope, or purpose. Put the missing
evidence check before that distinction and require each reason to name the
specific missing link or affirmative boundary.

## Third variant

The ordered checklist caused the model to echo the definitions and miss
the evidence boundary. Test a shorter instruction with evidence-specific
examples of an established boundary versus an unanswered question.
Ask for the reason and citations before the status.

## Fourth variant

The shorter instruction preserved the internal monitoring and policy
decisions, but the reviewer interpreted the remaining contract obligations
through the general revenue policy and treated both missing links as
evidence of exclusion. Test short examples that contrast these closely
related decisions using generic facts and no filing identifiers.

## Fifth variant

The examples resolved both ambiguity controls and the two target cases.
On the recognition-policy control the reviewer imported facts from the
first example instead of using the filing. Keep the examples, lead with
the recognition-policy example, and require the reason to be anchored
in the cited filing text.

## Sixth variant

Moving the first example disrupted several decisions that the fourth
variant had already resolved. Restore the fourth variant's wording and
example order. Append only a final grounding check with a reminder about
what establishes an applicable recognition-timing policy.

## Seventh variant

The grounding check yielded the right policy status and required
locators, but the reason added a product-specific detail that needed
another citation. The obligations case also conflated the general rule
with the future schedule. Test a final check for both errors while
retaining the otherwise successful instruction.

## Eighth variant

All five statuses and required citation groups matched in the seventh
variant. The recognition-policy reason still added a claim that needed
another citation and ran into the length limit. Test a shorter reason
that gives only the decisive fact from the cited excerpt.

## Ninth variant

The shorter reason linked the recognition decision to a grounded
shipment trigger, but the model cited two nominated paragraphs and
omitted the opened accounting-policy lead-in. Test an explicit source
order that makes the opened locator the first citation for supported
decisions.

## Tenth variant

The ninth variant included the required opened citation. Its reason
still made an assertion about a product covered only in an uncited
paragraph. Test an instruction to state the recognition rule without
listing individual products, while preserving citation coverage.

## Eleventh variant

The tenth variant still named the uncited product and regressed the
future-period decision. Return to the concise-reason variant and ask
for the opened policy lead-in plus every clause needed to support the
reason, including citations for multiple obligations where relevant.

## Twelfth variant

The model continued to cite a subset of the timing passages for its
supported reason. Test citing the complete supplied policy bundle for
supported decisions. Keep the evidence requirement for the two other
observed statuses as before.

## Thirteenth variant

The final citation reminders left the replies unchanged. Replace the
accumulated reminders with one source instruction before the decision
rules. Have the model select supporting citations before writing its
reason, so the factual claim stays within its chosen sources.

## Verification with original request serialization

The early trials sent the schema dictionary in construction order.
The original comparison read its frozen request file before sending
the request, which sorts JSON object keys. Schema property order can
affect constrained decoding. Use the original serialization for the
final validation. Report the earlier runs as exploratory and retain
them separately.

The first original-order run grounded the recognition-policy decision.
It still inferred that a change for a combined company applied to the
comparative year. Test a final instruction requiring filing evidence of
effective-period or retrospective treatment before applying a changed
definition to a comparative observation.

The added comparative check pulled a general recognition-policy
decision into the missing-evidence category. Test a localized edit to
the comparative example, keeping the working instructions for general
recognition policies and their citations in place.

The localized example preserved the four grounded decisions but still
permitted an inference about the comparative. Add a short final check
limited to changed revenue definitions, with a specific abstention
reason when comparative treatment is unstated.

The scoped definition check gave all five intended statuses and citation
groups. The recognition-policy reason again mentioned a product missing
from its citations. Test a minimal example of a recognition-policy
reason that states one verified trigger without product details.

The example grounded the general policy answer, but the accumulated
instructions led to a future-period policy substitution and the wrong
abstention reason on the estimate. Consolidate the instructions into one
decision list with distinct reasons tied to expressly stated evidence.

The consolidated rules regressed the separation of scope and reporting
period. Return to the changed-definition variant, which selected all
five statuses correctly. Edit the recognition-policy example in place
to give the evidence-backed reason and citations together.

The edited example grounded recognition timing while preserving the
other statuses. The estimates reply reused the comparative-period
reason. Test paired abstention reasons, each tied to its own missing
evidence.
