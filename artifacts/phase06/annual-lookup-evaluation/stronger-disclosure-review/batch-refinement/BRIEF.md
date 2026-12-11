# Disclosure batch instruction refinement

Can targeted instructions help the existing disclosure batches avoid
false conflicts, missing decisions, and omissions of applicable accounting
policies? The graph follow-up retained the earlier batch replies. Its
longest live graph prompt used 1,843 of 8,192 tokens and all 60 graph
calls finished normally. Keep request grouping and the 8,192-token context.

Use eight opened batches from the retained graph capture. The historical
replies identify the failures. For the controlled comparison, run both
the original system instruction and the refined instruction on the same
pinned Qwen3-8B server. Hold evidence, order, schema, output token budget,
runtime, and request serialization fixed. Change only the system text.
Treat the published-precision decision as distinct from narrative review.
Record rendered prompt token counts, per-candidate decisions, valid
coverage, evidence judgments, and replay instructions. The development
test informs instruction refinement on opened material. Adoption and
end-to-end measurement require separate evaluation.

| Batch | Checks |
| --- | --- |
| Avnet FY2025, 2 | Sales-tax and tariff policy and principal-versus-agent basis apply. Goodwill valuation and internal CODM monitoring are separate. |
| AbbVie FY2024, 2 | The ImmunoGen amount is a post-acquisition component whose timing affects scope. Credit losses, hedge accounting and stock awards concern different measures. |
| Align Technology FY2024, 1 | Consolidation, acquisition inclusion and the recognition timing for distinct obligations can all be supported. |
| Align Technology FY2024, 4 | Shipping or processing fees included in net revenue qualify it. Employee stock plans, deferred tax assets, and internal profit monitoring are separate. |
| CDW FY2024, 4 | Recognition can precede billing, and principal-versus-agent gross/net policy qualifies revenue. Asset allowances and fair value are separate. |
| Jacobs FY2025, 2 | Review both IDs. The software-license and variable consideration policy applies. The remaining-obligations discussion concerns expected recognition. |
| Xylem FY2024, 4 | The hedge policy expressly affecting revenue can apply. Intangible valuation, held-for-sale losses and impairment charges concern other measures. |
| BD FY2025, rounded geography | The regions form a complete continuing-operations geographic grouping. Independently reconcile rounded components and total against the statement in the same basis. |

## Second trial

The first refinement corrected CDW's recognition-before-billing decision,
regressed Avnet's tax treatment, and repeated the Xylem hedge omission. Its
BD explanation also asserted an exact sum where independent rounding
produces a difference. Replace the narrative instructions and give
explicit priority to passages that say an item enters or is excluded
from the reported revenue line. Keep the coverage and accounting
scope checks. In the rounded review, ask the model to describe the
partition and scope and leave arithmetic to Python.

## Third trial

The replacement instruction found both revenue-basis disclosures but
accepted several balance-sheet or income items as revenue qualifiers.
Restore the original review framing and the first refinement. Add an
explicit test for the income-statement line named in the source. Require
the rounded explanation to state the original coverage and basis.

## Fourth trial

The revenue-line check fixed the tax, hedge and receivable distinctions.
It still dismissed an acquired operation explicitly included in revenue
and treated an outstanding-obligation paragraph as a recognition policy.
Use separate instructions for the existing accounting-policy batches,
where the first refinement handled both checked policy examples, and
tighten the acquisition inclusion rule in the qualification instructions.
Keep the working rounded-coverage instruction.

## Fifth trial

The topic-specific instructions matched all 28 checked statuses. Some
qualification explanations merely repeated the label, and the CDW
timing explanation blurred recognized revenue with the receivable
balance. Test a final requirement for a concrete evidence statement
and keep the other two instructions unchanged.
