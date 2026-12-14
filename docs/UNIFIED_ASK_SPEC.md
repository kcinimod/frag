# Unified Ask workspace

## First release

Use one **Ask** workspace for revenue questions in the browser. The user names an issuer and the requested fiscal year in the question. Growth requests keep the existing requirements for two fiscal years. The workspace uses the issuer-driven collection workflow from #186 and #187. It can reuse a saved filing or acquire an applicable original 10-K when an annual revenue lookup needs one.

- Place the live trace diagram on the left and the conversation on the right. Let both panels use the available desktop width. Put the sole question composer at the bottom of the conversation panel. On mobile, open to **Chat** by default and use a **Trace** tab to view the diagram for the selected turn. Switching back to Chat restores the conversation and draft.
- Keep the existing React Flow diagram from #178. Show the running trace for a new question and let the user reopen the trace for a previous answer in the current tab. Keep stage details accessible from the trace without replacing the chat panel.
- Route each question through one execution. The trace shows the actual question interpretation, cache reuse or SEC acquisition when applicable, the evidence checks that ran, and the result. Make the verified answer itself a link. On mobile, tapping it opens the original evidence for that exact answer, or a list of its original citations when it has several. Returning to Chat restores the same turn.
- Use Source inspector to browse, add, and inspect filings. Remove its separate Ask forms and the filing-versus-collection picker from the chat workspace. Keep links to saved sources and retained traces working.
- Display the current tab's question and answer history so users can revisit past runs. Each question in this release still needs its own issuer. If an issuer is missing or ambiguous, ask for clarification before filing acquisition.

## Acceptance checks

1. On desktop, confirm that the trace uses the left side and chat uses the right side, with one composer. On mobile, open the workspace and confirm it starts on Chat. Switch to Trace and back and confirm the conversation and draft are restored, with no horizontal page overflow.
2. Enter `NVIDIA FY2023 revenue` with the filing absent. Confirm that one run updates the left diagram, and the right panel shows the verified answer with citations when the evidence checks pass. On mobile, tap the answer, open an original citation, and return to the same chat turn. Repeat with the filing saved and confirm that the trace records cache reuse.
3. Enter `What was revenue in FY2022?` as a separate turn. Confirm that the app asks for an issuer and makes no SEC request. Select an earlier answer and confirm that its exact trace opens without resubmitting.
4. Open Source inspector. Confirm that manual filing management and evidence links work and that there is one place in the browser to submit a question.

## Follow-up for session context

The first question establishes the conversation's issuer once FRAG resolves it. Later questions that omit the issuer inherit the most recently resolved explicit issuer in that session. A valid explicit change updates the default for that turn and the turns that follow. An unresolved or ambiguous issuer never updates the default. **New chat** clears the issuer context.

For example, `NVIDIA FY2023 revenue` followed by `What about FY2022?` queries NVIDIA. If the user then asks `Microsoft FY2023 revenue`, the next unnamed follow-up uses Microsoft. A follow-up can still require clarification when its fiscal year or operation is ambiguous.

## Implementation dependencies

Unify the #178 trace canvas and the #186–187 lookup changes in a common branch. Carry the trace recorder through the same request that produces the answer, including interpretation and acquisition, so the diagram reports the path taken by the submitted question.

## Sources in Ask (#195)

Put **Sources** inside the Ask workspace as an on-demand panel. It lists preserved filings and opens each filing's metadata, reported observations, and original evidence. A link from an answer or trace opens the specific filing when its source is known. Closing the panel restores the current conversation, draft, and selected trace. On mobile, open Sources from Chat and return to the same turn when it closes.

Remove manual SEC filing search, download controls, and HTML upload from the browser. Ask drives filing acquisition when a question needs an original 10-K. Keep existing saved-filing links usable by opening the corresponding Sources panel in Ask.

Verify that a filing acquired by Ask appears in Sources, that its original evidence opens, that an existing saved-filing link opens the correct source, and that closing Sources restores the composer and trace on desktop and mobile. Confirm that the browser offers no manual acquisition forms.
