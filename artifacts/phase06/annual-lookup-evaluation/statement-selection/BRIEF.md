# Annual statement and revenue row selection (#131)

Approved in the project conversation before the paired comparison.

## Question and baseline

Can original statement and row validation disambiguate the 19 stopped lookups
in the retained #128 candidate (`91678817ae48290f1b5c7e3904388eb0ad956c0f`)
and preserve its 18 matched physical cells?

## Candidate and fixed inputs

Change validation of statement and row nominations using the original table
title, contents and Inline XBRL. Keep the frozen #124 question order, original
bytes and independent review, and the #128 requests and replies for every
unchanged request. Keep the period, fiscal-year naming, monetary,
applicable-note and answer verification checks active. Do not supply review
annotations to the lookup or model.

First replay both arms with sockets blocked. For a newly reached request
without a byte-equivalent historical request, report unavailable model evidence
and let normal lookup handle the gap. If live evidence is needed, use the
same pinned Qwen3-4B-Instruct-2507 Q4_K_M weights, llama.cpp runtime and
inference settings as #128. Keep historical and newly observed replies
identifiable. Record any new calls and their elapsed time.

## Scoring and replay

- Classify all 19 stops using the retained nominations, reviews, and
  independently reviewed original table and cell coordinates.
- Score statement and physical row selection on all 40 questions. Count
  distinct exact original cells separately from requested-period matches.
  Match the physical table, row, cell and source byte position, and reopen
  the reviewed original spans. An absent period has no expected amount.
- Require at least one recovered exact cell among the 19 stops and preserve
  all 18 previously matched cells. Exercise competing statements, wrong rows,
  and interim, segment and supplemental tables. Require zero incorrect or
  unsupported numeric answers and retain specific evidence gaps and rejected
  nominations. Report downstream results separately from selection coverage.
- Retain requests, replies, canonical case records and scores. Reproduce the
  canonical records and scores byte for byte with sockets blocked.

The result informs whether to carry the selection candidate into the combined
opened-cohort check. Adoption and any fresh held-out run are separate decisions
under [#129](https://github.com/kcinimod/frag/issues/129).
