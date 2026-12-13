# Opened semantic statement comparison

The first candidate, `144a1dce47aca322a0610c29beec7e5ebfb60a6b`, improved aggregate statement coverage and missed the requirement to preserve each previously matched revenue cell. All 40 cases and both score reports replayed byte for byte with sockets blocked. [First case-by-case comparison](first-comparison.json) · [Independent score](first-score.json)

| Measure | Retained baseline | First candidate |
| --- | ---: | ---: |
| Completed questions | 40 | 40 |
| Validated statements | 23 | 28 |
| Exact original revenue cells | 21 | 24 |
| Exact issuer fiscal-year links | 3 | 8 |
| Supported numeric answers | 0 | 0 |
| Grounded abstentions | 0 | 1 |
| Evidence gaps | 40 | 39 |
| Incorrect or unsupported releases or abstentions | 0 | 0 |
| Public citations reopened | 186 / 186 | 293 / 293 |
| Statement review spans reopened | — | 252 / 252 |

The first candidate gained 12 exact cells and lost nine. It preserved all three baseline fiscal-year links and added five. HealthEquity, H2O America, Flexsteel, and Vestis supplied the exact cell gains. EZCORP, Forestar, and IDT each lost three. H2O America FY2021 was the grounded abstention.

| First stopping point | Retained baseline | First candidate |
| --- | ---: | ---: |
| Statement scope | 17 | 12 |
| Extraction | 20 | 19 |
| Observation verification | 0 | 2 |
| Disclosure verification | 3 | 6 |

All nine losses occurred at statement scope. The IDT reviewer cited parent-attributed earnings even though the table displays a separate consolidated net-income row. The scope check treated genuine equity-method lines in the EZCORP and Forestar statements as disclosure labels. The [approved correction brief](CORRECTION_BRIEF.md) records how the repeat addresses these cases.

The first candidate issued 112 live upstream and 36 live verifier requests. It reused 187 upstream replies within their filings. Thirty-one upstream calls and six verifier batch checks failed to provide an accepted response.

The full live capture and score receipts are retained locally at `build/issue184-measurement/first-retained-capture.zip` in the integration worktree. Archive SHA-256 `8f6e3a64984ac058143a8d10bfed214bb52e51e0ec442bcd1d22119737382452`. The independent score SHA-256 is `3d852f077b0a97c185d975cd78f827c42ec23ba8e0ea7c527ba9b5656aaee959`. The comparison SHA-256 is `738c740c7f20edbf4534cb7b23d2462f04e1d5af7bd1fb92ed96b72b3146c6d0`. [PowerShell scoring and replay](COHORT.md#candidate-capture-and-replay)

## Exact-match repeat

Revision `71265e870659ff00eec7181c5b1e95ec4fd4606d` completed 40 questions and validated 34 statements. It matched 30 exact revenue cells and eight issuer fiscal-year links. It recovered the six EZCORP and Forestar baseline matches. IDT FY2023–FY2025 remained the only lost matches, so this repeat missed the preservation gate. [Case-by-case comparison](corrected-comparison.json) · [Independent score](corrected-score.json)

The correction request returned the IDT parent-attribution row again. The three cases stopped at statement scope. Across the cohort, six cases stopped at statement scope, 25 at extraction, six at disclosure verification, and two at observation verification. The remaining case was the grounded H2O America FY2021 abstention. The scorer recorded zero numeric releases and zero unsupported outcomes. All 311 public citations and 306 statement spans reopened.

The repeat issued 45 new 4B requests and six new 8B requests, retained 81 exact 4B replies and 30 exact 8B replies, and reused 209 replies within their filings. The transport audit, all 40 socket-blocked case records, and both score reports matched. The archive at `build/issue184-measurement/corrected-retained-capture.zip` has SHA-256 `ef8293f13a6849460bb2ba4efd313fc1ee42854209617e375f6a0754f38a4ec4`. The score SHA-256 is `514464e0d2821e1a378704799cf75467536e1eca1eec1799ec820fdc28fc6752`, and the comparison SHA-256 is `2874997b3d10374dfb2b298de3b44d799f30d6b070d5a831b7eb242c8105ce75`. [Targeted IDT verification brief](IDT_VERIFICATION_BRIEF.md)
