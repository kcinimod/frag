# Whole-filing scan cohort protocol

Issue #109 prepares the independent reference for the paired experiment in
#107. The custodian uses the selection rules and physical evidence review
from [#103](../FRESH_LIVE_LOOKUP_PROTOCOL.md), with the additions below.
The candidate and baseline receive no originals, questions, or review
materials during preparation.

Walk [the fixed order](order.json) and accept the first 12 eligible
issuer families. Use the first original Form 10-K filed in calendar 2025
by each registrant. Apply the domestic, USD, annual consolidated revenue,
physical cell, and accession-specific Company Facts checks from #103.
Record the source and reason for each eligibility exclusion. Retry
transient retrieval twice and use the next issuer in the fixed order
when an issuer is excluded. Stop when the reserves are exhausted.

Ask the same standalone revenue question for all three displayed fiscal
years in descending order. For the first four accepted issuers, also ask
for the immediately preceding fiscal year and check its absence against
the complete original statement period inventory. This fixes 36 present
questions and four absence controls.

Require calendar-year, fixed noncalendar, and 52/53-week reporters.
Require fiscal headers with both printed year labels and printed dates,
and a mix of monetary captions inside and outside the statement table.
Record scope, revenue recognition, and material changes in reporting
basis or comparability when present, with at least one material
disclosure beyond ordinary recognition, scope, or disaggregation.
If the accepted issuers leave a coverage gap, record it and withhold
release pending review of the freeze.

Check historical issuer families, CIKs, accessions, and original
SHA-256 hashes using the #103 inventories and the final #103/#104
sources, plus opened qualification originals through #108. Review
SEC submissions histories and the filing identity, including known
predecessor and related registrants. Keep reference decisions and
Company Facts in scorer custody.

Publish only the protocol, order, archive seals, aggregate audit and
offline verification command. Use separate local runner and scorer
custody directories as in #103. Release only runner originals, source
metadata, and questions after both arms and the scorer are frozen.
Keep the scorer archive in custody until scoring.
