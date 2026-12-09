# Applicable notes and answer verification (#136)

Approved in the project conversation before live inference.

## Question and baseline

Can original note context and observation-specific review recover more applicable
disclosures and explain the final answer stops on the 17 cases identified in the
[retained #134 comparison](../combined-gap-recovery/README.md)?

## Candidate and fixed inputs

- Change only targeted note discovery, applicability review, and the reporting
  of verification gaps. Reuse discovery for the same filing and statement.
- Preserve the #134 original filing bytes, question order, statement
  selection, annual interval, fiscal-year naming, and monetary evidence.
  Replay and check every upstream request and reply. Use the same pinned
  model, inference settings, and runtime for new review requests.
- Use Avnet FY2023–FY2025, Becton Dickinson FY2023–FY2025, CAVA FY2022–FY2024,
  Deckers FY2023–FY2025, Sprouts FY2022–FY2023, and Wingstop FY2022–FY2024.
  Check Sprouts FY2024 separately for preservation of its supported answer.

## Scoring and decision

- Use the frozen #124 references to score the #134 and candidate cases.
  Keep the references out of lookup inputs. Require increased credited group
  coverage overall and restoration of Avnet FY2025's gross-versus-net
  citation. Account for each remaining Deckers verification condition.
- Require zero unsupported answers, exact upstream evidence, and reopening
  of every citation. Through the normal annual lookup, exercise missing,
  conflicting, out-of-period, and wrong-scope notes, preserving partial
  citations and specific gaps.
- Retain original hashes, stage requests and replies, scores, stage timings,
  and discovery reuse counts. Compare review time separately because
  upstream replies are replayed. Reproduce candidate records and scores with
  sockets blocked using Windows PowerShell commands.
- Use the result to decide whether the disclosure changes qualify for the
  combined opened-cohort comparison under #135.
