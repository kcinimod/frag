# Model instructions for unresolved revenue disclosures

This exploratory diagnostic follows the four provisional lookups from [#115](https://github.com/kcinimod/frag/issues/115). It measures a local model's evidence nomination and its effect on the existing standalone lookup. The results describe these opened cases.

## Question and baseline

Can instructions drawn from the Python evidence checks help the model find a passage worth reopening? Can the unchanged Python verifier use that passage to complete a lookup? The starting point is the #115 applicability replay. Three Intuitive Surgical years lack annual hedge support. KLA FY2023 lacks acquisition evidence tied to consolidated reporting.

## Variables and fixed inputs

Use a plain request for relevant original evidence as the model baseline. Add instructions for visible year-to-cell alignment, inline XBRL period and scope, income-statement location, and the distinction between acquisition consideration and inclusion in consolidated operations. Keep the candidate excerpts, four questions, original filing bytes, statement nominations, model weights, seed, sampling, reply format, and verifier fixed. Use original-derived candidate IDs and reopen them from the original bytes. Include a recovered Gilead hedge case to check positive nomination. The lookup receives model-nominated locators through the existing disclosure path.

## Scoring and decision

Record whether each prompt nominates an original passage that adds material evidence, whether the verifier accepts that passage, whether the standalone answer changes, and whether the model claims support that the verifier rejects. Intuitive Surgical's immateriality passage is a specific diagnostic for whether the model can surface qualifying prose. KLA's acquisition allocation and the separate Orbograph transaction are distractors if offered as proof of inclusion of the privately held acquisition. Keep the requests, replies, source hashes, reopened decisions, and an offline replay command.

Use the outcomes to explain where instructions helped in this small diagnostic. Any verifier change, adoption decision, or regression benchmark would require separate approval and evaluation.
