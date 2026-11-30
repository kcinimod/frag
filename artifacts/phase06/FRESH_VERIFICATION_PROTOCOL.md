# Fresh revenue verification holdout protocol

Issue #77 compares the frozen #68 candidate baseline at
`a7a301627ca1cd25649fa9ca60a44da69f176e48` with the #76 candidate
at `b3603b788b0b350c75f1f3dd9e30a6b1f3f75f46`. Use only the committed
source trees and one dependency environment.

Follow the #65 eligibility and replacement rules. Take the first original
domestic Form 10-K filed in calendar 2025 in filing-date and accession order.
Require a visible audited USD consolidated revenue row with an unambiguous
full annual inventory, original value cells, and corroborating SEC Company
Facts. Use the preordered primary and reserve list in
[`order.json`](fresh-verification/order.json). Check the registrant and
family, including former names and related registrants where applicable,
against the prior inventory and both #65 batches. Retry transient retrieval
errors twice, then use the next unused reserve for an excluded filing. Record
the exclusion. Extraction results never enter eligibility decisions.

Review original headings, rows, value cells, and fiscal headers independently
of FRAG. Ask one revenue lookup per displayed year and, for the first four
eligible issuers, one lookup for the year before the oldest displayed year.
Preserve originals, submissions, and questions in the runner archive and
reviews, answers, and Company Facts in the scorer archive. Before either
production tree sees the inputs, freeze the source trees, archive seals,
all original hashes, disjointness audit, evaluator, lock, and decision rules.

Give each pinned revision identical inputs in an isolated socket-blocked
worker. Exercise ordinary standalone selection and the filing workflow's
inspection, lookup, and original citation interfaces. Also run lookup and
citation reopening on standalone inspection evidence. Use the fixed #68
lookup planner adapter. Score selection, exact observations, verified exact
facts, supported answers, grounded abstentions, unsupported numeric answers,
and incorrect numeric answers separately. Attribute gaps to the earliest
failed check, preserving the worker diagnostics.

Use the #68 exact mapping and numeric answer rules. A grounded absence
must withhold the number, cite the reviewed statement heading and row and
the complete original annual inventory, and reopen those citations. Match
each reopened cited fiscal heading to its independently reviewed original
header cell(s), including split dates when present.

The candidate passes at 11 or more of 12 issuers with every reviewed
mapping exact, four grounded standalone absent-period controls, and zero
incorrect numeric answers in either path. Repeat the full comparison with
sockets blocked and require byte-for-byte equality of the complete results
and score before publishing the checkpoint decision.
