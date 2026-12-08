# Revised annual lookup regression check

Measure the change in evidence coverage and safety after separating fiscal-year naming from annual interval claims and rejecting structurally invalid statement nominations individually.

Use the original frozen #124 candidate as the before result. Reuse the retained #124 baseline as the comparison anchor. Run revision `e9f32241031657edf2da849a1d9deb7032b92b09` on the original 12 filings and 40 questions. Keep the model weights, runtime, same-filing reply reuse, custody archives and scorer fixed. Capture new model replies for the revised candidate.

Compare exact original cells, exact fiscal-year links, grounded abstentions, supported and unsafe numeric answers, model calls and latency. Check the observed differences against the same per-case coverage and safety criteria. Replay the revised capture with sockets blocked and check canonical score equality. This check measures the effect on opened filings and informs follow-up diagnosis. The historical held-out result and adoption decision remain as recorded.
