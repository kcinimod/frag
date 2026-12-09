# AbbVie and CDW FY2021 absence recheck (#139)

The normal annual revenue lookup found three exact intervals in each
filing. Both FY2021 questions still have a naming evidence gap. The
frozen questions each ask for one issuer's FY2021 revenue and require
no companion observation.

| Question | Original annual intervals | Frozen #134 / recheck | Remaining evidence |
| --- | --- | --- | --- |
| AbbVie FY2021 | January 1 through December 31 of 2022, 2023, and 2024 | Evidence gap / evidence gap | The Table 94 stub and year cells establish all three intervals. The cover and management discussion describe fiscal-year end dates. The lookup found no original passage establishing the issuer names for the three intervals. |
| CDW FY2021 | January 1 through December 31 of 2022, 2023, and 2024 | Evidence gap / evidence gap | Note 1 states that the company's consolidated statements follow a fiscal year ending December 31. The policy leaves the name assigned to each interval unestablished. |
| Avnet FY2022 | FY2023 through FY2025 | Grounded abstention / grounded abstention | Complete inventory and issuer naming citations reopened. |
| Sprouts FY2021 | FY2022 through FY2024 | Grounded abstention / grounded abstention | Complete inventory and issuer naming citations reopened, including FY2022 ending January 1, 2023. |

AbbVie's governing caption reopens at HTML line 8, character 1519310.
CDW's closing policy reopens at line 8, characters 1266376 through
1266938. CDW's retained `period-names-2` reply also failed naming-reference
validation. The recheck replays that failure with sockets blocked, so the
outcome reflects the issuer evidence established by the available replies.
The frozen scorer's failure counter covers live calls.
Each withheld lookup returned all three dated revenue cells
and their interval evidence. The production lookup's existing evidence
gates withheld both abstentions.

The frozen scorer reopened all 17 citations emitted across the four
original lookups. For AbbVie and CDW, the frozen references list no
required fiscal-calendar disclosure, so `reviewed_fiscal_naming_cited`
is true by the scorer's definition. The assigned names and reopened
naming passages show that both cases remain unresolved.

A synthetic control makes the scoped header-chain
reply unavailable for Sprouts. That lookup withholds the abstention,
identifies the missing headers, and reopens all three dated cells. The
existing wrong-column, missing-name, and conflicting-calendar controls
exercise incomplete inventories at the same lookup boundary.

[Frozen scorer output, interval checks, and reopened naming evidence](score.json.gz)

## Source custody and replay

The unchanged [custody archive](../custody.zip) contains the four original
filings, question texts, and frozen scoring references. The lookup receives
only its original filing and question. The scorer uses the references
after lookup. The two target source hashes are:

| Filing | Original SHA-256 |
| --- | --- |
| AbbVie | `f265393d0958ddc30790a2a4a8e8eded27e8ddd51fd44f91ea7ca5f30a346bf2` |
| CDW | `c4bae12ace05c34ae9e668f08092c4156959a1cc88a503b9dca418b73e8b288d` |

The recheck uses exact-request replies from the [#134 capture](../combined-gap-recovery/captures.zip)
and [#137 scoped interval captures](../annual-interval-recovery/live/).
CDW keeps its accepted #134 interval chain and runs with #138's naming
logic. Where later monetary or disclosure requests lack a matching reply,
the replay records their unavailability. These questions have no monetary
or disclosure requirement beyond the evidence needed to ground absence.
The run used zero live model calls.

Run from the repository root in Windows PowerShell with Python 3.12.14 and
zlib 1.3.2. The command reproduces the four original lookup records, the
synthetic control, and the frozen-reference score byte for byte with
sockets blocked.

```powershell
$replay = Join-Path build ('period-absence-recheck-' + [guid]::NewGuid())
& .venv/Scripts/python.exe scripts/recheck_annual_period_absence.py $replay --verify
if ($LASTEXITCODE -ne 0) { throw 'Annual period absence replay failed.' }
& .venv/Scripts/python.exe -m pytest tests/test_model_periods.py -q -k opened_absence -p no:cacheprovider
```
