# Runtime discovery agents in Ask

Ask runs a LangGraph workflow for discovery. Each agent has a named job,
bounded evidence to inspect, and the original references it can return.
Ask validates selections before using them to retrieve evidence, check a
disclosure, or release a number.

## Runtime roles

- The request agent resolves the issuer, operation, and fiscal periods.
- The filing agent nominates the eligible original for the resolved
  issuer and period. Ask establishes eligibility from SEC metadata and
  the original cover before nomination. A cached original that still
  passes those checks can be reused.
- The statement agent nominates the statement, revenue row and amount.
  The period and monetary agents select original period and unit evidence
  for that same observation. Original cells, Inline XBRL, fiscal dates,
  currency and scale must agree before preparation can advance.
- Separate disclosure agents find consolidation, recognition, the
  revenue breakdown, and qualifying or linked notes. Recognition covers
  the disclosed streams. Breakdown reconciliation and qualification
  applicability remain separate checks. Agents can draw candidates from
  bounded original filing passages, including different heading layouts.
- The comparable agent checks the original operand pair for a growth
  answer after the calculation checks establish a unique comparison
  basis. Quarterly requests have statement, period, monetary, and
  qualification jobs scoped to the original quarter evidence.

The serving command enables the runtime workflow. LangGraph coordinates
the jobs and the configured local model handles nominations. The
original evidence checks still determine which amounts Ask can release.
Quarterly and growth jobs can rerun on a fresh question. Completed annual
review receipts support warm reuse.

## Trace

Show each executed runtime agent as a named, inspectable node in the
existing Ask trace. Show its outcome and original evidence references
where available. Distinguish reuse, a skipped job, and a failed or
unresolved job from an executed agent that found support. Record actual
branches and revisit attempts using the existing route behavior.

## Verification

Run through the normal Ask endpoint. Verify that cold Nike and Forestar
show the observation and disclosure jobs and still reproduce their
amounts and original citations. Exercise a missing observation, a
missing disclosure, invalid agent references, a warm verified lookup,
quarterly and growth requests, and saved offline replay. Use a
repository-pinned local model, frozen original filings, and the same
release conditions for the integration comparison. Inspect the actual
trace in a browser and preserve legacy replay records and citations.

### Results

The pinned Qwen3-4B Q4_K_M reviewer returned the following results through
the Ask endpoint with original filings and recorded SEC transport.

| Request | Verified result |
| --- | ---: |
| Nike FY2025 reported consolidated revenue | USD 46,309,000,000 |
| Forestar FY2025 reported consolidated revenue | USD 1,662,400,000 |
| Urban Outfitters FY2025 reported consolidated revenue | USD 5,550,666,000 |
| NVIDIA Q2 FY2024 reported consolidated revenue | USD 13,507,000,000 |
| NVIDIA FY2024 to FY2025 reported consolidated revenue growth | 114.20% |

Cold Forestar showed nine discovery jobs in Chromium. The warm run reused
the filing and skipped the seven already satisfied observation and
disclosure jobs. The named nodes and their evidence references survived a
session reload. Offline replay reproduced the annual, quarterly, and
growth results and original citations. A synthetic filing with its
consolidation policy removed withheld the number, and regression tests
exercise invalid nominations and missing observation evidence.

The initial NVIDIA growth model reply was invalid when the schema
required a joined pair of long fact IDs. The prompt and schema now use a
short candidate ID and the trace retains the two original fact IDs.
