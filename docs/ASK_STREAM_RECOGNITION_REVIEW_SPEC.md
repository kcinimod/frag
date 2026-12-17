# Stream-specific recognition review in Ask

## Problem

Ask can establish coverage for a reconciled annual revenue breakdown and
still mark a valid policy unresolved when it judges that policy against a
different stream's timing. In the Nucor FY2024 trial the Racking Group's
installation contracts were recognized over time. A reviewer expected a
shipment trigger for the passage, and the verified control fell to provisional.

## Solution

Use one reusable recognition review agent with tasks created from the
original, reconciled streams of the annual revenue observation. Each task
identifies the transactions covered by the original policy and its operative
timing. Reuse a confirmed policy across streams only when the original
evidence establishes that wider scope. Preserve separate tasks for mixed or
open streams. Show the stream or group, review status, and source references
in the existing Ask trace.

Review a nominated recognition policy against its own transaction class
before deciding whether it supports, qualifies, or conflicts with the period's
reported revenue. Allow both shipment and over-time treatment when their
original scopes differ. A policy about one part of a residual category must
leave the rest open until the original evidence establishes its treatment.
Preserve original locator checks, reconciliation, independent confirmation,
bounded recovery, and conflict and provisional controls.

## User stories

1. As an Ask user, I want Nucor's different original timing policies judged
   in their own scope so the verified annual amount remains available.
2. As an Ask user, I want to inspect individual recognition tasks and
   shared-policy groups in the trace so I can see what evidence each used.
3. As an Ask user, I want residual disclosure gaps preserved so an original
   statement amount does not imply more recognition coverage than the filing provides.
4. As an Ask user, I want existing citations and saved results to reopen offline.

## Implementation and verification

- Use the existing LangGraph runtime and local reviewer. Derive the task list
  from the accepted original breakdown. When there is no reconciled partition,
  review consolidated scope as a single task. Avoid duplicate calls for evidence
  whose shared scope is already confirmed.
- Retain the existing Ask endpoint and trace as public verification seams.
  Test the saved result, exact original citations, and offline replay.
- Exercise Nucor's original shipment and Racking Group evidence, CDW Other(2),
  Dollar Tree Other revenue, verified Nike and Forestar, and the synthetic
  missing-consolidation control. Preserve historical replay contracts.
- Keep the recognition shortlist and annual amount calculation in scope only
  as existing inputs and outputs of this change.

## Tickets

1. **Review recognition policies in their original transaction scope** ([#254](https://github.com/kcinimod/frag/issues/254)).
   Show Nucor's policies as compatible when their original scopes are distinct.
   Preserve unsupported residuals and genuine contradictions. No blockers.
2. **Run and trace recognition tasks for reconciled revenue streams** ([#255](https://github.com/kcinimod/frag/issues/255)).
   Show dynamic tasks and reuse explicitly confirmed shared scope. This can
   be verified independently against the existing recognition checks.
