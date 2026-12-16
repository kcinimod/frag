# Quarterly revenue and issuer clarification in Ask

Status — Approved and tracked in [#202](https://github.com/kcinimod/frag/issues/202), with tickets [#203](https://github.com/kcinimod/frag/issues/203), [#204](https://github.com/kcinimod/frag/issues/204), and [#205](https://github.com/kcinimod/frag/issues/205).

## User-visible behavior

- `NVIDIA Q2 FY2024 revenue` asks for reported consolidated revenue for that issuer's second fiscal quarter. Ask shows the fiscal quarter and its reporting dates, the verified amount, and links to the original statement and applicable notes. It asks for the quarter or fiscal year when the request leaves either ambiguous.
- `NVIDIA and AMD FY2024 revenue` asks `Which company should I look up for FY2024 revenue, NVIDIA or AMD?` before any filing acquisition. Answering `AMD` continues the original lookup with that issuer and retains FY2024. The same behavior applies to alternatives such as `NVIDIA or AMD FY2024 revenue`. A company mentioned only as context does not automatically become an issuer choice.
- The first quarterly release handles one issuer and one reported fiscal quarter. Q4 qualifies when the filing directly reports the quarter. When a Q4 amount would require deriving a value from annual and year-to-date totals, show the evidence gap. Quarterly growth and multi-issuer answers remain outside this release.

## Implementation decisions

- Extend the versioned request contract with fiscal-quarter scope while preserving the annual request and historical replay formats. The local model identifies issuer mentions, their roles in the request, and the text establishing the fiscal year, period type, and quarter. Python checks that the referenced text exists, validates the quarter and supported operation, and requires a unique requested issuer before acquisition. Use known issuer names and tickers from the existing issuer metadata or saved original covers as a corroborating check for omitted requested issuers. The classifier should ask for clarification when it cannot establish the role of a second issuer. Use the existing pending-clarification flow for the reply. Avoid hand-maintained issuer alias lists and wording filters for quarterly phrases.
- Find or reuse an original filing that establishes the requested issuer, fiscal year, fiscal quarter, and reporting interval. Use applicable original 10-Q evidence and original 10-K evidence for a directly reported fourth quarter. A filing's publication date and a calendar quarter alone cannot establish an issuer's fiscal quarter. Preserve the existing original hashes and acquisition records.
- Reuse original table and Inline XBRL inspection. Tie the selected consolidated revenue cell to the quarter's actual beginning and ending dates, original header, currency and scale, and applicable notes. Distinguish the stand-alone quarter from adjacent year-to-date and prior-year columns. Support issuer calendars when the original establishes the interval, including fiscal quarters reported in weeks. A verified quarterly answer requires complete, reopenable original evidence. Preserve any supported partial evidence and describe the gap when verification fails.
- Keep the existing Ask entry point and trace. Show the interpreted issuer and quarter at request resolution, the selected original at acquisition, and the chosen quarter and excluded periods in retrieval and verification. Keep annual lookup and annual growth behavior and replay support.

## Acceptance checks

- In Ask, enter `NVIDIA and AMD FY2024 revenue`, confirm the clarification names both issuers, and confirm the trace contains no acquisition. Reply `AMD`; the resulting request must be AMD FY2024 annual revenue. Cover `or`, contextual mentions, uncertain roles, and an injected classifier reply that silently selects the first recognized issuer.
- Use a reviewed original filing with stand-alone quarter and year-to-date columns and an independently checked expected figure and reporting interval. Query `NVIDIA Q2 FY2024 revenue` on a fresh acquisition and from the saved original. Check the quarter, amount, units, and reopened citations. Verify missing or ambiguous periods, a mismatched year or issuer, noncalendar fiscal periods, and an unavailable Q4 figure. Verify a directly reported Q4 using a separately reviewed original.
- Run annual lookup, directional growth, and saved-replay regression checks. Confirm a clarified request and a quarterly request each follow the normal browser route. Preserve fixed original inputs and record offline replay commands and results.

## Proposed GitHub tickets

### 1. Resolve fiscal-quarter requests and clarify multiple requested issuers

Implement the structured quarterly request and the issuer-choice clarification with period retention. Deliver the request validation and no-acquisition controls, including the exact NVIDIA and AMD question. This ticket can land with quarterly retrieval gated until the evidence path is ready.

### 2. Acquire and verify original quarterly revenue evidence

Use the agreed request contract from ticket 1. Build quarterly filing selection and verification against the original quarterly cells and disclosures. Deliver verified quarter-versus-year-to-date and Q4 evidence controls, original citations, and offline replay.

### 3. Enable verified quarterly lookup in Ask

Depends on tickets 1 and 2. Wire verified quarterly lookup into the existing Ask and trace paths for fresh and saved filings. Exercise both the exact quarterly question and the multi-issuer clarification through the browser route, and verify annual regression behavior.
