# Fresh live revenue lookup custody protocol

Issue #103 prepares the independent reference for #101. Pin this protocol
and [the primary and reserve order](fresh-live-lookup/order.json) in Git
before retrieving any prospective cohort filings. Select using SEC source
evidence only. Keep preparation outside the candidate process and do not
load FRAG extraction, lookup, model outputs, or ranking code during review.

## Eligibility and question freeze

Walk the complete ordered list as written and accept the first 12 eligible
issuer families. For each registrant choose the first original Form 10-K
filed in calendar 2025, sorted by filing date and accession. Require a
domestic registrant, the audited USD consolidated income statement in
the primary filing, a visible consolidated revenue total and physical
value cells, exactly three unambiguous annual reporting periods, and
accession-specific SEC Company Facts corroborating the displayed values
and reporting intervals. Check official registrant names, former names,
known related registrants, CIKs, accessions, and original SHA-256 against
the historical inventories and accepted issuers. Treat distinct business
segments within one corporate family as part of that family. Log each
exclusion with the evidence or failed endpoint. For a transient retrieval
failure, retry twice before recording an exclusion. For an excluded
issuer advance to the next unused entry. Stop and record any shortage
if the fixed reserves are exhausted.

Ask “What was revenue in FY{year}?” for all three displayed fiscal years
in descending order. For the first four accepted issuers, append the same
question for the fiscal year immediately before the oldest displayed
year. Confirm absence against the complete original statement inventory.
This yields 36 present-period questions and four absence controls.

The order targets calendar year, fixed noncalendar and 52/53-week
reporters across several industries. The intended disclosure coverage
includes ordinary recognition policies and material changes to the
reporting basis such as recasts, accounting changes, acquisitions or
gross-versus-net treatment. Record actual calendar and disclosure
coverage. If the fixed sequence leaves a coverage gap, record it and
withhold release pending review of the freeze. Candidate results never
change eligibility, eligibility order, questions, or coverage.

## Independent review and seals

Review the printed statement, its accompanying notes, and accession-specific
Company Facts without the candidate. Reopen original byte spans for the
audited statement heading, row labels, revenue cells, fiscal headings,
reporting intervals, issuer, scope, currency and scale, applicable
disclosures, and the surrounding headings that establish their context.
Record which years each disclosure applies to and why, and preserve
unresolved judgments. Retain the full period inventory for each absence
control. Fiscal labels are taken from the original reporting basis even
when the fiscal label differs from the report end's calendar year.

Use separate local custody directories for the runner and scorer. The
runner archive contains only SEC originals, source metadata, and
questions. The scorer archive contains the expected observations,
applicable disclosure judgments, corroborating Company Facts, and review
records. Publish a receipt with their SHA-256 hashes, the disjointness
audit, coverage counts, and preparation revision. Custody is procedural
under the local account as in #85. Give the frozen evaluator only the
runner archive after the preparation and scoring freezes and #102
qualification are complete. Scoring remains a separate process.
