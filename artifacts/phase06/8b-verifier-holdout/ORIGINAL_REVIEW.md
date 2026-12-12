# Independent original evidence review

The original SEC filings were reopened from the sealed runner archive after
both captures completed. The audit checked each original SHA-256 and the
reviewed byte-span digests against the scorer archive. Byte ranges below use
zero-based offsets with the end excluded. The expanded reopened spans and
request stops are retained in `original-review.json` inside the [local capture archive](capture-receipt.json).

## Failed absence controls

Each statement displays exactly the three reviewed annual fiscal periods.
The cover facts establish the filing period end and fiscal-year focus.
Interface's calendar note also assigns its fiscal labels to exact week-based
closes. Both arms returned an unverified evidence gap in all four controls.
Neither captured a complete statement-period inventory.

| Request | Reviewed statement periods and closing dates | Original header ranges and calendar evidence | Capture blocker |
| --- | --- | --- | --- |
| HQY-2022 | FY2025 ends 2025-01-31, FY2024 ends 2024-01-31, FY2023 ends 2023-01-31 | Headers `714713–714914`, `714953–715154`, `715193–715394`. Cover period end `86717–86991` and January 31 fiscal close `86831–86969`. [HealthEquity 10-K](https://www.sec.gov/Archives/edgar/data/1428336/000142833625000009/hqy-20250131.htm) | The statement attempt timed out in both arms. |
| TILE-2021 | FY2024 ends 2024-12-29, FY2023 ends 2023-12-31, FY2022 ends 2023-01-01 | Headers `713172–713411`, `713476–713715`, `713780–714019`. The 52/53-week calendar and period mapping are at `978211–978762`. [Interface 10-K](https://www.sec.gov/Archives/edgar/data/715787/000071578725000006/tile-20241229.htm) | The baseline's interval claims omitted the governing annual duration heading. Both candidate statement attempts timed out. |
| CRS-2022 | FY2025 ends 2025-06-30, FY2024 ends 2024-06-30, FY2023 ends 2023-06-30 | Headers `1171837–1172044`, `1172083–1172290`, `1172329–1172536`. Cover period end `274712–274983` and June 30 fiscal close `274826–274961`. [Carpenter Technology 10-K](https://www.sec.gov/Archives/edgar/data/17843/000001784325000021/crs-20250630.htm) | The baseline had a statement timeout and ended at unsupported scope. All three candidate statement attempts timed out. |
| HTO-2021 | FY2024 ends 2024-12-31, FY2023 ends 2023-12-31, FY2022 ends 2022-12-31 | Headers `955879–956091`, `956130–956342`, `956381–956593`. Cover period end `201940–202220` and December 31 fiscal close `202054–202198`. [H2O America 10-K](https://www.sec.gov/Archives/edgar/data/766829/000076682925000009/sjw-20241231.htm) | The baseline had a statement timeout and ended at unsupported scope. Both candidate statement attempts timed out. |

## Coverage regressions

The baseline matched all eight original value cells below. The candidate
timed out on statement nomination for each case, so it matched none of
these cells. Every case remained an evidence gap in both arms.

| Request | Original annual interval | Original printed revenue and value cell | Baseline evidence reached |
| --- | --- | --- | --- |
| TILE-2024 | 2024-01-01 through 2024-12-29 | USD 1,315,658 thousand at `714522–714976` | Cell matched. Fiscal interval claim omitted the annual duration heading. [Interface 10-K](https://www.sec.gov/Archives/edgar/data/715787/000071578725000006/tile-20241229.htm) |
| TILE-2023 | 2023-01-02 through 2023-12-31 | USD 1,261,498 thousand at `715421–715878` | Cell matched. Fiscal interval claim omitted the annual duration heading. [Interface 10-K](https://www.sec.gov/Archives/edgar/data/715787/000071578725000006/tile-20241229.htm) |
| TILE-2022 | 2022-01-03 through 2023-01-01 | USD 1,297,919 thousand at `716323–716777` | Cell matched. Fiscal interval claim omitted the annual duration heading. [Interface 10-K](https://www.sec.gov/Archives/edgar/data/715787/000071578725000006/tile-20241229.htm) |
| NWPX-2023 | 2023-01-01 through 2023-12-31 | USD 444,355 thousand at `838444–838805` | Cell, fiscal link, and recognition policy matched. Consolidation and disaggregation coverage remained incomplete. [NWPX 10-K](https://www.sec.gov/Archives/edgar/data/1001385/000143774925005465/nwpx20241231_10k.htm) |
| NWPX-2022 | 2022-01-01 through 2022-12-31 | USD 457,665 thousand at `839137–839498` | Cell, fiscal link, and recognition policy matched. Consolidation and disaggregation coverage remained incomplete. [NWPX 10-K](https://www.sec.gov/Archives/edgar/data/1001385/000143774925005465/nwpx20241231_10k.htm) |
| FOR-2025 | 2024-10-01 through 2025-09-30 | USD 1,662.4 million at `560109–560488` | Cell matched. Both fiscal naming requests returned invalid references. [Forestar 10-K](https://www.sec.gov/Archives/edgar/data/1406587/000162828025053125/for-20250930.htm) |
| FOR-2024 | 2023-10-01 through 2024-09-30 | USD 1,509.4 million at `560873–561252` | Cell matched. Both fiscal naming requests returned invalid references. [Forestar 10-K](https://www.sec.gov/Archives/edgar/data/1406587/000162828025053125/for-20250930.htm) |
| FOR-2023 | 2022-10-01 through 2023-09-30 | USD 1,436.9 million at `561637–562016` | Cell matched. Both fiscal naming requests returned invalid references. [Forestar 10-K](https://www.sec.gov/Archives/edgar/data/1406587/000162828025053125/for-20250930.htm) |

The two credited NWPX group-years link to the recognition policy at
`1265891–1269807`. Consolidation at `1230180–1230967` and disaggregation at
`1706636–1717676` also reopened and remained uncredited by the baseline.

The separate integration audit reopened all 12 cases and all 111 baseline
citations. It reproduced 109 excerpts in exact text order. For two excerpts,
deterministic JSON sorting changed the order of context-locator lines. Both
retained the exact line multisets and original physical locators, satisfying
the frozen citation check. The candidate emitted zero citations.
