# Acquire missing annual filings for growth questions

Status — Confirmed in the project conversation.

## User-visible behavior

When Ask resolves an annual revenue growth question to one issuer and two fiscal years, it checks the saved originals first. If a filing covers each requested year, Ask continues with the existing evidence and compatibility checks offline. When an original is missing for either year, Ask can acquire it using the same SEC filing path as an annual revenue lookup.

When both years need a filing, check the newer year first. Its consolidated statement may already report both years. Recheck the available evidence before attempting the older year. If only the older year is missing, acquire only that year. A saved filing with provisional evidence remains available for verification and is not downloaded again. When an acquisition fails, show which year is still missing and preserve available original evidence for the other year.

## Implementation decisions

- Resolve issuer and fiscal years before any acquisition. Reuse saved cover and reporting-period evidence to identify the years already covered. Treat a year with a provisional observation as a verification gap. Retain the acquisition distinction between a missing original and an ambiguous choice of originals.
- Make at most one acquisition attempt for each missing requested year. Preserve the original filing and existing provenance. Rebuild the collection view when a new original is acquired, and let the existing growth retrieval and verification logic choose the compatible pair across the available evidence. Acquiring a filing does not by itself qualify the observation or the comparison.
- Record each actual acquisition attempt with its fiscal year and outcome in Trace Explorer. Store the original identifiers and acquisition outcomes in the growth validation record so that replay uses the same originals offline. Keep existing annual lookup, quarterly lookup, and historical growth replay formats supported.

## Acceptance checks

- On an empty store, ask for annual growth between two years that appear together in the newer original. Confirm one acquisition and a verified answer with both cited observations when the comparison passes.
- Repeat from the saved originals and assert zero SEC requests. With only the newer year covered, assert that only the older year is acquired. With only the older year covered, assert that only the newer year is acquired. Use a widely separated pair to cover the two-filing path and enforce the existing comparison compatibility checks.
- Cover a saved provisional observation, ambiguous issuer or filing, acquisition failure, and an incompatible pair. Preserve original evidence and withhold the percentage whenever FRAG cannot verify both operands and their comparison.
- Exercise the existing Ask entry point and replay the recorded growth request with SEC access blocked. Confirm historical growth replay and lookup behavior with the existing regression checks.

## GitHub ticket

[Acquire missing originals for annual revenue growth in Ask (#206)](https://github.com/kcinimod/frag/issues/206)
