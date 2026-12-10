# Original 10-K audit for the remaining annual revenue lookups (#162)

The audit accounts for the 27 gaps in the [passing #152 comparison](../remaining-evidence/).
Nine are carried forward as verified focused references. The 18 audited requests
keep their original filing-scoped gaps. The FY2021 AbbVie and CDW reports supply
dated revenue observations outside the original 2024 statement inventories.
BD's 2025 Form 10-K provides an exact consolidation-axis bridge across two
tables. Its 2026 Form 10-K provides a separate, exactly reconciled FY2025
continuing-operations result and an arithmetic bridge back to the 2025 statement.
Additional source material is linked here and was kept outside the comparison
inputs for #161.

## Review window and evidence

The audit starts with the original filing, then checks the requested year's
Form 10-K and every available later annual statement displaying its comparison
column as of 2026-12-10. Each issuer's ledger lists the reviewed annual
statements and reporting basis. The older year drops out when the
three-column income statement advances past it. Fiscal years that had yet
to end, quarterly filings, earnings releases, and proxy materials fall
outside this review. Mention of a year in a balance, transaction or
forecast is corroboration at most.

The original filing bytes for all six audit issuers are in
[`custody.zip`](../custody.zip), member `runner/inputs.zip` at
`<original accession>/original.htm`. The ledgers below identify the
consolidated annual contexts, original value locators and applicable notes.
For additional accessions, the original SEC HTML and the SEC Interactive
Data statement together supply the visible fields and its tagged amounts,
duration, units and concepts. These linked pages are custody references.
The SEC rejected command-line requests for raw alternative filings with
HTTP 403. Some issuer mirrors did the same. Exact original Inline XBRL
context IDs, raw dimensions and precision attributes for alternate
accessions remain incomplete wherever the ledger relies on the SEC
rendered view. The BD issuer-hosted 2026 Inline XBRL was available and
checked directly. An incomplete raw check is a blocker for claiming
exhaustion within the reviewed 10-Ks.

## AbbVie Inc. (CIK 0001551152)

The original is accession `0001551152-25-000020`, SHA-256
`f265393d0958ddc30790a2a4a8e8eded27e8ddd51fd44f91ea7ca5f30a346bf2`.
Table 94 uses USD millions. Its `us-gaap:Revenues` cells have
`scale=6`, `decimals=-6`, the matching issuer identifier, and no
dimensions. The three original periods each run January 1 through December 31.
The complete dated inventory is 2022, 2023 and 2024. Its heading, caption,
and dated headers are at `8:1518507`, `8:1519310`, and
`8:1520059`, `8:1519816`, `8:1519573`.
[Original statement](https://www.sec.gov/Archives/edgar/data/1551152/000155115225000020/abbv-20241231.htm#f-56) ·
[Prior original naming and inventory review](../abbvie-cdw-inventory-followup/)

| Lookup | Original statement evidence | Eligible independent statement evidence | Disposition |
| --- | --- | --- | --- |
| ABBV-2021 | No January–December 2021 column in Table 94. | 2021 current year and 2022 and 2023 comparative columns each print USD 56,197 million. | Actionable source candidate on the separate 2021 as-filed basis. Original dated absence is visible. Grounded absence remains incomplete because the original inventory still needs issuer names for all three intervals. This single-year lookup requires no verified companion. |
| ABBV-2022 | USD 58,054 million, `c-12`, `f-58`, `8:1522530`. | 2022 current year and 2023 and original 2024 comparatives agree. | Dated amount corroborated. Exact issuer name assignment remains open. |
| ABBV-2023 | USD 54,318 million, `c-11`, `f-57`, `8:1521657`. | 2023 current year and original 2024 and 2025 comparatives agree. | Dated amount corroborated. Exact issuer name assignment remains open. |
| ABBV-2024 | USD 56,334 million, `c-1`, `f-56`, `8:1520785`. | Original 2024 current year and 2025 comparative agree. | Dated amount corroborated. Exact issuer name assignment remains open. |

| Form 10-K accession | Statement years and reporting basis | Reopen |
| --- | --- | --- |
| `0001551152-22-000007` | December closes 2019–2021. Consolidated GAAP net revenues include a full year of Allergan in 2021. Item 7 explains the different acquisition timing in 2020. Item 8's revenue recognition policy and geographic net revenue table support the 2021 scope and value. | [Original, Item 7 and Item 8](https://www.sec.gov/Archives/edgar/data/1551152/000155115222000007/abbv-20211231.htm) · [Tagged statement](https://www.sec.gov/Archives/edgar/data/1551152/000155115222000007/R3.htm) |
| `0001551152-23-000011` | December closes 2020–2022. Consolidated GAAP net revenues. The revenue recognition policy and geography schedule repeat the totals for 2021 and 2022. | [Original, Item 8](https://www.sec.gov/Archives/edgar/data/1551152/000155115223000011/abbv-20221231.htm) · [Tagged statement](https://www.sec.gov/Archives/edgar/data/1551152/000155115223000011/R3.htm) |
| `0001551152-24-000011` | December closes 2021–2023. Consolidated GAAP net revenues, with the same 2021 and 2022 comparatives in the geographic net revenue schedule. | [Original, Item 8](https://www.sec.gov/Archives/edgar/data/1551152/000155115224000011/abbv-20231231.htm) · [Tagged statement](https://www.sec.gov/Archives/edgar/data/1551152/000155115224000011/R3.htm) |
| `0001551152-25-000020` | Original December closes 2022–2024. Consolidated GAAP net revenues. The 2021 column has dropped out. The cover and prior annual report reference at `8:474226` and `8:884169` support the date evidence from Table 94. | [Original, Table 94](https://www.sec.gov/Archives/edgar/data/1551152/000155115225000020/abbv-20241231.htm#f-56) · [Tagged statement](https://www.sec.gov/Archives/edgar/data/1551152/000155115225000020/R3.htm) |
| `0001551152-26-000008` | December closes 2023–2025. Consolidated GAAP net revenues. The 2023–2024 amounts also repeat in the geographic net revenue schedule. The 2022 column has dropped out. | [Original, Item 8](https://www.sec.gov/Archives/edgar/data/1551152/000155115226000008/abbv-20251231.htm) · [Tagged statement](https://www.sec.gov/Archives/edgar/data/1551152/000155115226000008/R3.htm) |

The covers and Item 7 discussions refer to December closes and dated comparisons.
The Item 8 geographic totals corroborate the reported net amount, and reusing
the same value across reports leaves the naming requirement open. No revenue
recast was identified in the overlapping observations. Inspecting the
alternate raw contexts remains blocked, so this is an ongoing original
naming and inventory gap even where the dated amounts agree.

## CDW Corporation (CIK 0001402057)

The original is accession `0001402057-25-000018`, SHA-256
`c4bae12ace05c34ae9e668f08092c4156959a1cc88a503b9dca418b73e8b288d`.
Table 31's consolidated Net sales line is in USD millions to one decimal
place. It uses `us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax`,
`scale=6`, and `decimals=-5` with undimensioned issuer contexts. Its
complete dated inventory is 2022, 2023 and 2024, each January 1 through
December 31. The statement heading and annual caption are at `8:1006366`
and `8:1007447`. The dated headers are at `8:1008350`, `8:1008041`
and `8:1007732`.
[Original statement](https://www.sec.gov/Archives/edgar/data/1402057/000140205725000018/cdw-20241231.htm#f-140) ·
[Prior original naming and inventory review](../abbvie-cdw-inventory-followup/)

| Lookup | Original statement evidence | Eligible independent statement evidence | Disposition |
| --- | --- | --- | --- |
| CDW-2021 | No January–December 2021 column in Table 31. | 2021 current year and 2022 and 2023 comparative columns each print USD 20,820.8 million. | Actionable source candidate on the separate 2021 as-filed basis. Grounded absence remains incomplete until all three original statement intervals have issuer names. This single-year lookup requires no verified companion. |
| CDW-2022 | USD 23,748.7 million, `c-7`, `f-142`, `8:1010904`. | 2022 current year and 2023 and original 2024 comparatives agree. | Dated amount corroborated. Exact issuer name assignment remains open. |
| CDW-2023 | USD 21,376.0 million, `c-6`, `f-141`, `8:1009999`. | 2023 current year and original 2024 and 2025 comparatives agree. | Dated amount corroborated. Exact issuer name assignment remains open. |
| CDW-2024 | USD 20,998.7 million, `c-1`, `f-140`, `8:1009094`. | Original 2024 current year and 2025 comparative agree. | Dated amount corroborated. Exact issuer name assignment remains open. |

| Form 10-K accession | Statement years and reporting basis | Reopen |
| --- | --- | --- |
| `0001402057-22-000020` | December closes 2019–2021. GAAP consolidated net sales. Note 3 includes Sirius from December 1, 2021, contributing USD 197 million to the 2021 total. Its pro forma table assumes earlier ownership and is separate. Note 17's segment schedule supports the same consolidated total. | [Original, p. 47 and Notes 1 and 3](https://www.sec.gov/Archives/edgar/data/1402057/000140205722000020/cdw-20211231.htm) · [Tagged statement](https://www.sec.gov/Archives/edgar/data/1402057/000140205722000020/R5.htm) · [Tagged segment detail](https://www.sec.gov/Archives/edgar/data/1402057/000140205722000020/R82.htm) |
| `0001402057-23-000052` | December closes 2020–2022. GAAP consolidated net sales. The revenue note repeats the 2021 comparable and reports the 2022 amount by major category. | [Original, Item 8 and revenue note](https://www.sec.gov/Archives/edgar/data/1402057/000140205723000052/cdw-20221231.htm) · [Tagged statement](https://www.sec.gov/Archives/edgar/data/1402057/000140205723000052/R5.htm) |
| `0001402057-24-000015` | December closes 2021–2023. GAAP consolidated net sales, with overlapping totals repeated in the disaggregation by channel and timing. | [Original, Item 8 and revenue note](https://www.sec.gov/Archives/edgar/data/1402057/000140205724000015/cdw-20231231.htm) · [Tagged statement](https://www.sec.gov/Archives/edgar/data/1402057/000140205724000015/R5.htm) |
| `0001402057-25-000018` | Original December closes 2022–2024. GAAP consolidated net sales. The 2021 column has dropped out. Note 1 at `8:1266376` assigns a recurring December 31 close. The adoption passage at `8:1340029` concerns a segment disclosure change. | [Original, Table 31 and Note 1](https://www.sec.gov/Archives/edgar/data/1402057/000140205725000018/cdw-20241231.htm#f-140) · [Tagged statement](https://www.sec.gov/Archives/edgar/data/1402057/000140205725000018/R5.htm) |
| `0001402057-26-000011` | December closes 2023–2025. GAAP consolidated net sales. Note 1 repeats the December 31 close; the revenue note repeats the 2023–2024 amounts. The 2022 column has dropped out. | [Original, p. 44 and Note 1](https://www.sec.gov/Archives/edgar/data/1402057/000140205726000011/cdw-20251231.htm) · [Tagged statement](https://www.sec.gov/Archives/edgar/data/1402057/000140205726000011/R5.htm) |

The period-of-report fields and Note 1 connect the December closes to CDW's
consolidated statements. Under the existing rule, that close policy and
the date-year headers leave explicit fiscal-year assignments unresolved.
No consolidated net-sales recast was identified in the overlapping
observations. Exact alternative raw-context checks remain incomplete.

## Align Technology, Inc. (CIK 0001097149)

The original is accession `0001097149-25-000012`, SHA-256
`24a92115b09411ac42bb4259b7d3d993714681fea1e6f95230286889d3993b77`.
Table 27 uses USD thousands, `scale=3`, `decimals=-3`, and
`us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax`. Each
issuer context has no dimensions and runs January 1 through December 31.
[Original statement](https://www.sec.gov/Archives/edgar/data/1097149/000109714925000012/algn-20241231.htm#f-54) ·
[Prior original naming review](../align-xylem-naming-followup/)

| Lookup | Original statement evidence | Eligible independent statement evidence | Disposition |
| --- | --- | --- | --- |
| ALGN-2022 | USD 3,734,635 thousand, `c-5`, `f-56`, `8:1001769`. | 2022 current year and 2023 and original 2024 comparatives agree. The 2023 Item 7 introduction names its own FY2023 versus FY2022 management comparison. | Dated amount corroborated. The management comparison and dated statement still need an issuer assignment to the exact consolidated interval under the naming rule. |
| ALGN-2023 | USD 3,862,260 thousand, `c-4`, `f-55`, `8:1000864`. | 2023 current year and original 2024 and 2025 comparatives agree. The 2023 and 2024 Item 7 introductions each include this fiscal-year label. | Dated amount corroborated. An issuer assignment to the exact consolidated interval remains outstanding. |
| ALGN-2024 | USD 3,999,012 thousand, `c-1`, `f-54`, `8:999959`. | Original 2024 current year and 2025 comparative agree. Both Item 7 introductions include this fiscal-year label. | Dated amount corroborated. An issuer assignment to the exact consolidated interval remains outstanding. |

| Form 10-K accession | Statement years and reporting basis | Reopen |
| --- | --- | --- |
| `0001097149-23-000013` | December closes 2020–2022. Consolidated GAAP as reported. Item 7 refers to the fiscal 2022 management comparison; the segment and geographical information notes report dated amounts that agree with the statement. | [Original, Items 7–8 and p. 58](https://www.sec.gov/Archives/edgar/data/1097149/000109714923000013/algn-20221231.htm) · [Tagged statement](https://www.sec.gov/Archives/edgar/data/1097149/000109714923000013/R3.htm) |
| `0001097149-24-000011` | December closes 2021–2023. Consolidated GAAP as reported. The named Item 7 comparison precedes separately dated revenue tables. Segment and geographical information corroborates the 2022 and 2023 consolidated totals. | [Original, Items 7–8 and p. 56](https://www.sec.gov/Archives/edgar/data/1097149/000109714924000011/algn-20231231.htm) · [Tagged net revenue in deferred revenue detail](https://www.sec.gov/Archives/edgar/data/1097149/000109714924000011/R53.htm) |
| `0001097149-25-000012` | Original December closes 2022–2024. Consolidated GAAP as reported. The named comparison at `8:616936` directs the reader to Results of Operations. The dated Table 12 introduction at `8:659790` and the exact segment note totals support amount and scope. | [Original, Table 27 and Item 7](https://www.sec.gov/Archives/edgar/data/1097149/000109714925000012/algn-20241231.htm#f-54) · [Tagged statement](https://www.sec.gov/Archives/edgar/data/1097149/000109714925000012/R3.htm) · [Tagged segment tables](https://www.sec.gov/Archives/edgar/data/1097149/000109714925000012/R43.htm) |
| `0001097149-26-000014` | December closes 2023–2025. Consolidated GAAP as reported. Item 7 names the fiscal 2025 versus 2024 comparisons and refers back to the preceding 10-K for 2024 versus 2023. The 2022 column has dropped out. The consolidated and segment notes repeat the 2023 and 2024 amounts. | [Original, Items 7–8](https://www.sec.gov/Archives/edgar/data/1097149/000109714926000014/algn-20251231.htm) · [Tagged statement](https://www.sec.gov/Archives/edgar/data/1097149/000109714926000014/R3.htm) |

The issuer's FY2022 and FY2023 reports supply the management comparisons
referred to in subsequent filings. They strengthen dated corroboration.
An explicit assignment of the named fiscal year to the consolidated
statement context remains required under the approved naming rule. The reported line agrees
where annual statements overlap, with no consolidated revenue recast
identified for these periods. Raw alternative context checks for the
additional filings remain incomplete. The rendered 2023 statement's
separate Interactive Data view was unavailable, so the tagged amount and
duration were reopened in its deferred revenue detail.

## Xylem Inc. (CIK 0001524472)

The original lookup used the 2024 Form 10-K (accession `0001524472-25-000013`).
In the preserved filing, Table 37's Revenue row uses the US GAAP revenue concept
`us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax` and Inline XBRL
`unitRef=usd` (ISO 4217 USD), `scale=6` and `decimals=-6`. Each context
identifies Xylem and has no segment or other XBRL dimensions. The exact context
dates and source locations follow. The original HTML in runner custody is
`0001524472-25-000013/original.htm`, SHA-256
`e8c2e984780a0d5ffeb25f9a274b51ecba26785f97d6516af28459a596d8dfee`.
[Source filing](https://www.sec.gov/Archives/edgar/data/1524472/000152447225000013/xyl-20241231.htm#f-60)

| Lookup | Consolidated statement observation in original #152 accession | Requested-year and subsequent evidence | Disposition |
| --- | --- | --- | --- |
| XYL-2022 | 2022-01-01 through 2022-12-31, USD 5,522 million, `c-11`, `f-62`, `8:1677846` | 2022 filing p. 63 current column, 2023 filing p. 64 comparative column, and original 2024 filing p. 70 comparative column all report 5,522. The 2025 statement starts at 2023. | Monetary observation corroborated. The source checks found close dates, comparative labels and reported results. An explicit issuer assignment or an applicable naming convention binding FY2022 to the consolidated interval remains outstanding. Raw comparative context review remains incomplete. |
| XYL-2023 | 2023-01-01 through 2023-12-31, USD 7,364 million, `c-10`, `f-61`, `8:1677202` | 2023 filing p. 64 current column, original 2024 filing p. 70 comparative column, and 2025 filing p. 57 comparative column all report 7,364. | Monetary observation corroborated. An explicit issuer assignment or applicable convention for FY2023 remains outstanding. The Evoqua acquisition date and hypothetical combined figures establish different scopes. Raw comparative context review remains incomplete. |
| XYL-2024 | 2024-01-01 through 2024-12-31, USD 8,562 million, `c-1`, `f-60`, `8:1676445` | Original 2024 filing p. 70 current column and 2025 filing p. 57 comparative column both report 8,562. | Monetary observation corroborated. The 2024 focus tag `f-34` shares `c-1`, giving cover/tag corroboration. An issuer assignment or naming convention beyond that evidence remains outstanding. Raw comparative context review remains incomplete. |

| Annual Form 10-K | Eligible statement years and reporting basis | Reopen |
| --- | --- | --- |
| `0001524472-23-000009` | December annual closes 2020–2022. US GAAP as filed, before Evoqua. Note 3's contract and lease amounts are 5,294 and 228 million for the 2022 column. Segment note total corroborates it on the three-segment presentation then in effect. SEC Interactive Data reports 12-month periods and USD millions, with the dated 5,522 printed in the revenue row and the `us-gaap:Revenues` duration concept. | [Original, p. 63 and Note 3](https://www.sec.gov/Archives/edgar/data/1524472/000152447223000009/xyl-20221231.htm) · [SEC tagged statement](https://www.sec.gov/Archives/edgar/data/1524472/000152447223000009/R3.htm) |
| `0001524472-24-000006` | December annual closes 2021–2023. US GAAP including Evoqua from May 24, 2023. Note 3 identifies USD 1,177 million of recognized Evoqua revenue after completion. The separate pro forma table assumes earlier ownership. Note 4 ties 6,963 + 401 to 7,364 for 2023 and 5,294 + 228 to 5,522 for 2022, in USD millions. | [Original, p. 64 and Notes 3–4](https://www.sec.gov/Archives/edgar/data/1524472/000152447224000006/xyl-20231231.htm) · [SEC tagged statement](https://www.sec.gov/Archives/edgar/data/1524472/000152447224000006/R3.htm) |
| `0001524472-25-000013` | December annual closes 2022–2024. Note 1 says the segment change recasts segment amounts while preserving historical consolidated results. Note 4 reconciles contracts and leases in the three columns (5,294 + 228, 6,963 + 401, 8,273 + 289). Note 21's segment presentation gives another view of the same consolidated scope. Note 3's Evoqua pro forma values are 7,329 for 2022 and 8,146 for 2023 in USD millions on hypothetical January 1, 2022 ownership. | [Original, p. 70 and Notes 1, 3, 4 and 21](https://www.sec.gov/Archives/edgar/data/1524472/000152447225000013/xyl-20241231.htm) · [Original tagged cover](https://www.sec.gov/Archives/edgar/data/1524472/000152447225000013/xyl-20241231.htm#f-34) |
| `0001524472-26-000012` | December annual closes 2023–2025. US GAAP comparatives repeat 7,364 and 8,562 in USD millions. Note 1 describes conforming certain prior-year presentation. Notes 3 and 4 address the Idrica step acquisition in December 2024 and tie the same prior-year contract and lease components. The 2025 candidate is outside the requested lookups, and this statement has no 2022 column. | [Original, p. 57 and Notes 1, 3–4](https://www.sec.gov/Archives/edgar/data/1524472/000152447226000012/xyl-20251231.htm) · [SEC tagged statement](https://www.sec.gov/Archives/edgar/data/1524472/000152447226000012/R3.htm) |

The annual covers and Item 7 introductions identify closing dates and dated
comparison years. The 2024 custody cover at `8:336149`, backlog at `8:928259`,
guarantees at `8:3546741`, acquisition pro forma at `8:2172806` and FY2025
restructuring forecast at `8:3724523` leave the naming requirement unmet under
the existing rule. The rendered review covered the issuer's annual covers,
Item 7 comparisons, consolidated income statements, basis of presentation,
acquisition disclosures, revenue disaggregation and segment scope through the
2025 10-K. The later reporting window drops FY2022 in the 2025 statement.
The SEC Interactive Data view confirmed unit, duration, close, and value for
the other accessions. Direct downloads of the raw alternative HTML/XBRL
were unavailable, so exact context IDs and raw dimensions were checked only
in the preserved original. All three original lookups continue to withhold
and the audit records incomplete alternative raw-context checks as blockers.
No change to the original gate or actionable new issuer naming evidence resulted.

## Avnet, Inc. (CIK 0000008858)

The original is accession `0000008858-25-000028`, SHA-256
`b36dfbe514705aff1fc5353d5be29e6b80b05c88fa1c74119f581397d0d00b34`.
Table 43's sales row is USD thousands. Its undimensioned issuer-duration
contexts use `us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax`,
`scale=3`, and `decimals=-3`. Original Note 16 Tables 80–81 use
USD 0.1 million (`decimals=-5`) for the segment and geographic
components. The reviewed components neither attain the statement
precision nor sum to the exact statement values.
[Original, Table 43 and Note 16](https://www.sec.gov/Archives/edgar/data/8858/000000885825000028/avt-20250628x10k.htm) ·
[Original locators and dimensions](../avnet-revenue-breakdown-review/) ·
[Precision review](../breakdown-precision-followup/)

| Lookup | Original consolidated statement | Same-axis breakdown candidates (USD millions) | Eligible filings and disposition |
| --- | --- | --- | --- |
| AVT-2023 | 2022-07-03 through 2023-07-01, USD 26,536,881 thousand, `44:15537`. | Note 16 shows 24,802.6 + 1,734.3 = 26,536.9 by segment and 6,807.7 + 9,229.4 + 10,499.8 = 26,536.9 by region. Both exceed the statement by USD 19,000. | FY2023 current year and FY2024 and original FY2025 comparisons agree at each published precision. Source checks corroborate the value and leave the exact breakdown requirement open. |
| AVT-2024 | 2023-07-02 through 2024-06-29, USD 23,757,129 thousand, `44:14540`. | Note 16 shows 22,160.0 + 1,597.1 = 23,757.1 by segment and 5,919.2 + 8,395.0 + 9,442.9 = 23,757.1 by region. Both fall short by USD 29,000. | FY2024 current year and original FY2025 and FY2026 comparisons agree at each published precision. Exact breakdown remains open. |
| AVT-2025 | 2024-06-30 through 2025-06-28, USD 22,200,754 thousand, `44:13541`. | Note 16 shows 20,755.0 + 1,445.8 = 22,200.8 by segment and 5,300.0 + 6,409.6 + 10,491.2 = 22,200.8 by region. Both exceed the statement by USD 46,000. | Original FY2025 current year and FY2026 comparative agree at each published precision. Exact breakdown remains open. |

| Form 10-K accession | Statement years and reporting basis | Reopen |
| --- | --- | --- |
| `0000008858-23-000029` | Annual closes Jul 3, 2021, Jul 2, 2022, Jul 1, 2023. GAAP consolidated sales. Segment note and geographic area publish the 2023 breakdown to one decimal million; Item 1's EC product shares are approximate and limited to EC. | [Original, Consolidated Statements of Operations and segment note](https://www.sec.gov/Archives/edgar/data/8858/000000885823000029/avt-20230701x10k.htm) · [Indexed tagged sales detail](https://www.sec.gov/Archives/edgar/data/8858/000000885823000029/R76.htm) |
| `0000008858-24-000030` | Annual closes Jul 2, 2022, Jul 1, 2023, Jun 29, 2024. GAAP consolidated sales. The segment, region and country presentations in the notes use one decimal million; the product shares remain approximate. | [Original, Consolidated Statements of Operations and segment note](https://www.sec.gov/Archives/edgar/data/8858/000000885824000030/avt-20240629x10k.htm) · [Tagged statement](https://www.sec.gov/Archives/edgar/data/8858/000000885824000030/R4.htm) |
| `0000008858-25-000028` | Original annual closes Jul 1, 2023, Jun 29, 2024, Jun 28, 2025. GAAP consolidated sales. Note 16 shows segment, region, and domestic/foreign sales separately to one decimal million. The domestic/foreign splits reproduce each rounded result. The 2022 column has dropped out. | [Original, Table 43 and Note 16](https://www.sec.gov/Archives/edgar/data/8858/000000885825000028/avt-20250628x10k.htm) · [Tagged statement](https://www.sec.gov/Archives/edgar/data/8858/000000885825000028/R4.htm) |
| `0001104659-26-096346` | Annual closes Jun 29, 2024, Jun 28, 2025, Jun 27, 2026. GAAP consolidated sales. Note 16 gives the same precision on segment, geography and country axes, plus approximate within-segment product amounts for EC and Farnell. The 2023 column has dropped out. | [Original, Consolidated Statements of Operations and Note 16](https://www.sec.gov/Archives/edgar/data/8858/000110465926096346/avt-20260627x10k.htm) · [Tagged statement](https://www.sec.gov/Archives/edgar/data/8858/000110465926096346/R4.htm) · [Tagged segment and area tables](https://www.sec.gov/Archives/edgar/data/8858/000110465926096346/R45.htm) |

The original recognition note describes principal-versus-agent treatment
and point-in-time recognition. The MD&A includes constant-currency growth,
which is a distinct comparison from reported sales. In each overlapping
filing the as-reported GAAP dollar amount agrees. The product
approximations and individual subsidiary or country details leave the
precision and completeness requirements unmet. The exact alternate raw
component attributes and dimensions remain incomplete, and the 2023 SEC
tagged detail was indexed but unavailable when opened in full. The three
original cases remain withheld.

## Becton, Dickinson and Company (CIK 0000010795)

### BDX-2025

The reporting interval is October 1, 2024 through September 30, 2025. The original
and requested-year accession is `0000010795-25-000099`, SHA-256
`c34265db2857ac314a43b87c893c8600b4b757afbc0f9fd0b15d021dbc24607b`.
Table 39 covers September closes 2023–2025 and reports USD 21,840 million
on the 2025 GAAP consolidated basis. Its undimensioned `c-1` fact
`f-68` at `8:1157028` uses `us-gaap:Revenues`, USD,
`scale=6`, `decimals=-6`. Note 8's FY2025 organizational units and
geographies separately sum to USD 21,839 million. The original geography
cells at `8:1931379`, `8:1933636`, `8:1935514` and `8:1937385`
are 12,790 + 4,729 + 3,093 + 1,227 million. The segment subtotals hit
21,840 million on their operating-segments scope, with a separately
disclosed corporate Other row and a one-million discrepancy inside
Medical's organizational-unit detail.
[Original statement](https://www.sec.gov/Archives/edgar/data/10795/000001079525000099/bdx-20250930.htm#f-68) ·
[Original Note 8 locators](../breakdown-precision-followup/)

The Note 8 corporate Other dash at `8:1731145` is a tagged zero
(`f-667`, `c-249`, `ixt:fixed-zero`, `us-gaap:CorporateNonSegmentMember`).
Table 49's operating-segment aggregate at `8:1756874` is USD 21,840
million (`f-687`, `c-262`, `us-gaap:OperatingSegmentsMember`). Both facts
use the sole `srt:ConsolidationItemsAxis`, the original FY2025 duration,
`us-gaap:Revenues`, USD, scale 6 and decimals -6. The two amounts add to
the undimensioned Table 48 company total at `8:1740458` (`f-676`, `c-1`)
and the income statement total. Table 48's three segment subtotals of
11,456, 5,167, and 5,217 million plus Other also give 21,840 million.
[Operating-segment aggregate](https://www.sec.gov/Archives/edgar/data/10795/000001079525000099/bdx-20250930.htm#f-687) ·
[Corporate Other](https://www.sec.gov/Archives/edgar/data/10795/000001079525000099/bdx-20250930.htm#f-667) ·
[Company total](https://www.sec.gov/Archives/edgar/data/10795/000001079525000099/bdx-20250930.htm#f-676)

This is actionable original-basis corroboration. Table 48's segment
subtotals carry a business-segment dimension in addition to the
consolidation dimension. Table 49 contains the operating aggregate, while
the fixed-zero corporate member and the undimensioned total are in Table
48. The existing verifier requires a complete same-column, single-axis
breakdown in one table, validates the leaf rows, and accepts numeric decimal
tags. The detailed rows still leave a USD 1 million shortfall, and the
cross-table aggregate check remains outside that verifier's evidence rule.

The later Form 10-K, accession `0000010795-26-000039`, presents
comparative September annual closes 2024–2026. The basis changes because
BD completed the separation and combination of its Biosciences and
Diagnostic Solutions business with Waters on February 9, 2026. Note 1
describes the comparative discontinued-operations treatment. Note 2
reports the historical disposed business. Note 8 recasts the segment
structure on a continuing-operations basis. The 2026 filing is the only
later 10-K available in the review window.
[Original, Notes 1–2 and 8](https://www.sec.gov/Archives/edgar/data/10795/000001079526000039/bdx-20260930.htm) ·
[Accession-matched issuer Inline XBRL](https://investors.bd.com/sec-filings/all-sec-filings/content/0000010795-26-000039/bdx-20260930.htm)

| FY2025 observation in the 2026 accession | Inline XBRL and source | Result |
| --- | --- | --- |
| Recast consolidated continuing operations, USD 18,544 million | Income statement `f-69`, undimensioned `c-10`, `us-gaap:Revenues`. Note 8 geographic detail `f-968`, `f-971`, `f-974`, `f-977` uses `srt:StatementGeographicalAxis`. Total `f-980` shares `c-10`. | USD 11,443 + 3,429 + 2,384 + 1,288 million equals 18,544 million at statement precision. This supports the continuing-operations answer on the 2026 filing's basis. [Statement](https://www.sec.gov/Archives/edgar/data/10795/000001079526000039/bdx-20260930.htm#f-69) · [Note 8](https://www.sec.gov/Archives/edgar/data/10795/000001079526000039/bdx-20260930.htm#f-980) |
| Discontinued business, USD 3,296 million | Note 2 `f-405`, `c-37`, `us-gaap:DisposalGroupIncludingDiscontinuedOperationRevenue`; `us-gaap:DisposalGroupClassificationAxis` identifies the spin-off member. | USD 18,544 + 3,296 million equals the earlier 21,840 million. The later pair documents the scope bridge and has no single as-filed total or original-filing breakdown on that axis. [Note 2](https://www.sec.gov/Archives/edgar/data/10795/000001079526000039/bdx-20260930.htm#f-405) |

All of those 2026-accession facts resolve to the same FY2025 duration
and USD unit with `scale=6` and `decimals=-6`. The issuer-hosted
2026 download used for raw tag inspection has SHA-256
`9e7135d7b91d16cb3f0eae80e6f1e370f04014cc18b179b89458c6dfb0a9c550`.
The content preserves Inline XBRL fact/context IDs used above. The
[retained issuer-hosted HTML](originals/0000010795-26-000039.htm.gz) reopens
these facts offline.

**Disposition.** The FY2025 as-filed lookup remains withheld. The strongest
original-scope candidate is the cross-table consolidation-axis bridge.
An eligible complete single-table breakdown remains outstanding. The exact
USD 18,544 million continuing-operations reconciliation and the
continuing/discontinued bridge are actionable evidence under the 2026
accession. The arithmetic bridge combines separate concepts on a later
basis and cannot supply the original filer's missing same-basis tie-out.

## Nine focused answers carried forward from #153

These references use the original cohort filings and the reviewed evidence
retained by #157–#160. They were already verified in the focused run.

| Lookup | Verified USD | Focused source and replay |
| --- | ---: | --- |
| WING-2022 | 357,521,000 | [#157 original Table 55 breakdown](../wingstop-combined-reconciliation/) |
| WING-2023 | 460,055,000 | [#157 original Table 55 breakdown](../wingstop-combined-reconciliation/) |
| BDX-2023 | 19,372,000,000 | [#158 original deductions and obligations](../becton-dickinson-deduction-timing/) |
| J-2023 | 10,851,420,000 | [#159 original consolidated and discontinued-operations scope](../jacobs-revenue-scope-review/) |
| J-2024 | 11,500,941,000 | [#159 original consolidated and discontinued-operations scope](../jacobs-revenue-scope-review/) |
| J-2025 | 12,029,783,000 | [#159 original consolidated and discontinued-operations scope](../jacobs-revenue-scope-review/) |
| HEI-2023 | 2,968,105,000 | [#160 original recognition and acquisition evidence](../heico-reported-revenue-followup/) |
| HEI-2024 | 3,857,669,000 | [#160 original recognition and acquisition evidence](../heico-reported-revenue-followup/) |
| HEI-2025 | 4,485,044,000 | [#160 original recognition and acquisition evidence](../heico-reported-revenue-followup/) |

## Actionable evidence and remaining checks

- `ABBV-2021` and `CDW-2021` now have accession-specific, dated
  as-filed observations supported by both subsequent comparatives and the
  relevant original notes. The original 2024 filing-scoped inventory step
  still needs approved naming evidence for each of its three columns.
- `BDX-2025` has a separate supported USD 18,544 million result on the
  2026 filing's continuing-operations basis, with a documented bridge to
  the 2025 as-filed amount. The 2025 consolidation-axis bridge supplies
  additional original-basis corroboration. The original exact breakdown gate
  still withholds.
- The remaining 15 audited cases retain their exact original statement
  observations and the same issuer-name or breakdown requirements.
  Raw alternative checks are incomplete for those cases. The audit
  makes no exhaustion claim for those filings.

## Verify the audit inventory

From the checkout in PowerShell with the locked Python environment available,
compare the recorded case IDs with the frozen #152 candidate score. The
command also reopens relative record links and checks the retained BD
filings' original bytes and both reporting bases.

```powershell
$python = if (Test-Path .venv/Scripts/python.exe) { '.venv/Scripts/python.exe' } else { '../../.venv/Scripts/python.exe' }
@'
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile

root = Path("artifacts/phase06/annual-lookup-evaluation")
audit = root / "original-10k-audit/README.md"
content = audit.read_text(encoding="utf-8-sig")
audited, references = content.split("## Nine focused answers", 1)
pattern = r"^(?:\| |### )([A-Z]+-20\d{2})(?: \||$)"
audit_ids = re.findall(pattern, audited, re.M)
reference_ids = re.findall(pattern, references, re.M)
with ZipFile(root / "remaining-evidence/captures.zip") as capture:
    cases = json.loads(gzip.decompress(capture.read("score.json.gz")))["cases"]["candidate"]
gaps = {key for key, case in cases.items() if case["outcome"] == "evidence_gap"}
assert (len(audit_ids), len(reference_ids)) == (18, 9)
assert len(set(audit_ids + reference_ids)) == 27
assert set(audit_ids + reference_ids) == gaps
for target in re.findall(r"\]\((\.\./[^)#]+)", content):
    assert (audit.parent / target).exists(), target
print("27 frozen case IDs match (18 audited and 9 focused references). Relative record links resolve.")

def reopen_amount(html, fact_id):
    pattern = rf'<ix:nonfraction\b([^>]*\bid="{fact_id}"[^>]*)>([^<]+)</ix:nonfraction>'
    fact = re.search(pattern, html, re.I)
    assert fact, fact_id
    attributes, value = fact.groups()
    attributes = attributes.lower()
    assert all(attribute in attributes for attribute in ('unitref="usd"', 'scale="6"', 'decimals="-6"'))
    if 'format="ixt:fixed-zero"' in attributes:
        return 0
    return int(value.replace(",", ""))

with ZipFile(root / "custody.zip") as custody:
    with ZipFile(BytesIO(custody.read("runner/inputs.zip"))) as filings:
        original = filings.read("0000010795-25-000099/original.htm")
assert sha256(original).hexdigest() == "c34265db2857ac314a43b87c893c8600b4b757afbc0f9fd0b15d021dbc24607b"
original_html = original.decode("utf-8-sig")
segments = reopen_amount(original_html, "f-687")
other = reopen_amount(original_html, "f-667")
assert (segments, other) == (21840, 0)
assert segments + other == reopen_amount(original_html, "f-676") == reopen_amount(original_html, "f-68")

bd = gzip.decompress((audit.parent / "originals/0000010795-26-000039.htm.gz").read_bytes())
assert sha256(bd).hexdigest() == "9e7135d7b91d16cb3f0eae80e6f1e370f04014cc18b179b89458c6dfb0a9c550"
html = bd.decode("utf-8-sig")
geography = [reopen_amount(html, fact_id) for fact_id in ("f-968", "f-971", "f-974", "f-977")]
assert geography == [11443, 3429, 2384, 1288]
continuing = reopen_amount(html, "f-69")
discontinued = reopen_amount(html, "f-405")
assert sum(geography) == reopen_amount(html, "f-980") == continuing == 18544
assert discontinued == 3296 and continuing + discontinued == 21840
print("Both retained BD filing hashes and the original consolidation and later recast amounts match.")
'@ | & $python -B -
```
