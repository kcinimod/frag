# Focused annual interval heading comparison (#126)

Determine whether per-cell original header chains recover exact annual
reporting intervals for Sprouts FY2024, Wingstop FY2024, and Becton
Dickinson FY2025. Use the corresponding retained lookups from
`e9f32241031657edf2da849a1d9deb7032b92b09` as the baseline.

Keep the preserved filing bytes, statement and row, observation cells,
naming flow, model weights, runtime, and inference settings fixed. Reuse
the retained statement and row replies and matching naming replies.
Change the interval request to supply ordered headers in each selected
cell's physical column and adjacent statement captions. Keep the existing
gates for fiscal-year names, monetary captions and applicable notes.

Score all nine exact interval links (original value cell, tagged start and
end, and governing original heading and date or year citations) separately
from exact fiscal-year links. Record unchanged and unresolved observations.
Require zero incorrect fiscal-year links and zero incorrect or unsupported
numeric answers. Check neighboring columns, mismatched dates, and missing
governing headings with authored replies. Preserve the dated cell and its
gap on rejection. Retain requests and replies and verify a socket-blocked
replay. Use these results to decide whether the candidate qualifies for
the broader opened-cohort comparison in #125.

The first approved run returned reconstructed dates as citation strings.
Retain that run and retry with the citation schema restricted to the original
source IDs already supplied in the header chains. Keep the remaining inputs
and scoring checks fixed.
