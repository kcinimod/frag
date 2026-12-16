# Unified Ask Steps 1–4 fresh-issuer pilot

Measure where the current Ask implementation succeeds or stalls on unfamiliar filings. No application behavior is changed for this measurement.

- Candidate is the current unified Ask worktree, with the local Qwen3-4B-Instruct-2507 Q4_K_M model for question interpretation and evidence verification and the existing retrieval configuration. Freeze source, harness and model settings before use.
- Use at least four issuer families absent from accessible prior evaluation manifests. Use real SEC filings and freeze the cohort before running Ask. Cover annual revenue, quarterly revenue, annual growth, a two-issuer clarification, and a filing with a scope-relevant disclosure. Record the extent of the issuer audit and any coverage gap.
- Give Ask only the questions and ordinary filing acquisition inputs. Independently construct expected periods, accessions, published values and required citations from the filings. Keep these out of the candidate run. Use controlled SEC responses with preserved real filings when live SEC access is unavailable.
- Score correct intent or clarification at Step 1. At Step 2 score the filing accession and check for a new download on a warm repeat or any acquisition on clarification. At Step 3 check the correct financial statement amount, fiscal period, unit and applicable disclosure in the retrieved evidence. At Step 4 check the support decision and reopen original citations. Record downstream stages that were skipped or unreached. Step 5 is outside the score.
- Preserve the frozen inputs, expected answers, outputs, and replay instructions. Record the first failing stage by case and any unsupported amount released. Run the cohort once without tuning on its results. Opened cases become replay cases.
