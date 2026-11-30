# Fresh Phase 6 revenue lookup evaluation protocol

Issue #85 compares the #77 candidate baseline
`b3603b788b0b350c75f1f3dd9e30a6b1f3f75f46` with the #85 candidate
`88b99cac9afc24f31d12385772cc18baca4856e2`. Replay uses only those
committed production trees and a single locked dependency environment.

Consider issuer families in [the fixed order](fresh-lookup/order.json).
Use the first domestic Form 10-K filed during 2025, ordered by filing
date and accession. Require a visible audited USD consolidated revenue
row with exactly three unambiguous annual reporting periods, original
value cells, and corroboration of amounts and dates by SEC Company Facts.
Screen for overlaps by family (including former names and related
registrants), CIK, accession, and original SHA-256 against the earlier
inventory, both #65 cohorts, and the #77 cohort. For transient retrieval
failures, retry twice. Record each exclusion and take the next eligible
issuer in order until 12 qualify. Eligibility uses original evidence
and SEC metadata.

Review physical cell and header coordinates directly from original HTML,
using visible fiscal dates and labels, inline reporting intervals and
FY focus, and accession-specific Company Facts. Ask about all three
displayed fiscal years for each issuer and the year immediately before
the oldest displayed fiscal year for each of the first four eligible
issuers. Prepare the references without importing either production
tree. Seal the originals, submissions, and questions in the runner
archive. Seal the reviews, expected outcomes, and Company Facts in the
scorer archive. Custody is local and procedural under the current
account. Commit the complete freeze before either production tree
receives the originals. Worker processes receive only the runner archive.

Exercise ordinary standalone rules selection and the existing filing
workflow inspection, lookup, and citation reopening with sockets
blocked, using the #77 fixed lookup plan adapter. Score statement
and row matches, exact annual periods and original value cells, exact
verified facts, supported answers, grounded absent-period controls,
incorrect numeric answers, and unsupported numeric answers per path.
An exact observation requires matching fiscal year, dates, original
table, row, and value cell, raw amount, normalized amount, currency,
scale, and scope. An absent-period control requires original statement
heading, revenue row and complete annual fiscal headers to reopen.
Attribute the earliest recorded evidence gap for every unsuccessful
lookup and retain the full diagnostics.

The #64 checkpoint requires the standalone candidate to match all three
annual mappings in at least 11 of 12 filings, ground all four absent
periods, and return zero incorrect or unsupported numeric answers.
Report the existing filing workflow independently. Repeat the complete
run with sockets blocked and check both the run and score byte for byte.
A passing result supports considering integration in a separate issue.
