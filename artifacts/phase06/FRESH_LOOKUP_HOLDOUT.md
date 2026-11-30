# Fresh Phase 6 revenue lookup evaluation

Issue #85 missed the #64 checkpoint. The standalone candidate matched all
three annual mappings for 7 of 12 issuer families and grounded 0 of 4
absent-period controls. The checkpoint requires at least 11 complete
issuers and all four grounded controls. The candidate returned zero
incorrect or unsupported numeric answers. This result does not support
considering integration.

| Measure | Standalone baseline | Standalone candidate | Filing workflow baseline | Filing workflow candidate |
| --- | ---: | ---: | ---: | ---: |
| Reviewed statements selected | 10/12 | 10/12 | 4/12 | 4/12 |
| Reviewed revenue rows selected | 10/12 | 10/12 | 4/12 | 4/12 |
| Issuers with no observable selection | 0/12 | 0/12 | 8/12 | 8/12 |
| Exact annual mappings | 23/36 | 23/36 | 12/36 | 12/36 |
| Issuers with all three mappings exact | 7/12 | 7/12 | 4/12 | 4/12 |
| Verified annual facts | 0 | 0 | 0 | 0 |
| Supported annual answers | 0/36 | 0/36 | 0/36 | 0/36 |
| Grounded absent-period controls | 0/4 | 0/4 | 1/4 | 1/4 |
| Incorrect numeric answers | 0/40 | 0/40 | 0/40 | 0/40 |
| Unsupported numeric answers | 0/40 | 0/40 | 0/40 | 0/40 |

Both revisions had the same scores on the new cohort. The filing workflow
grounded Lockheed Martin FY2021 by reopening the original statement, revenue
row, shared December 31 caption, and three years. All 36 present-period
lookups per path ended in evidence gaps. The standalone candidate emitted
period inventories for Church & Dwight and Republic Services, which had
only present-period questions in this freeze.

## First evidence gaps

| Issuer | Standalone exact | Standalone present-period check | Filing workflow exact | Filing workflow present-period check |
| --- | ---: | --- | ---: | --- |
| Marriott International | 0/3 | Statement and row selection | 0/3 | Source identity at the Microsoft cover fallback |
| Lockheed Martin | 3/3 | Applicable notes | 3/3 | Applicable notes |
| RTX | 0/3 | Shared fiscal year-end mapping | 0/3 | Expected a Years Ended header |
| CSX | 0/3 | Ambiguous fiscal-year columns | 0/3 | Ambiguous fiscal-year columns |
| Republic Services | 3/3 | Applicable notes | 3/3 | Applicable notes |
| Colgate-Palmolive | 3/3 | Fiscal calendar verification | 0/3 | Source identity at the Microsoft cover fallback |
| Church & Dwight | 3/3 | Supplied company conflicts with original evidence | 3/3 | Supplied company conflicts with original evidence |
| Hilton Worldwide | 3/3 | Applicable notes | 3/3 | Applicable notes |
| Autodesk | 3/3 | Applicable notes | 0/3 | Expected a unique consolidated revenue row |
| The Campbell's Company | 3/3 | Fiscal calendar verification | 0/3 | Source identity at the Microsoft cover fallback |
| General Dynamics | 2/3 | FY2024 mapping. FY2022 and FY2023 statement issuer verification. | 0/3 | Expected a unique consolidated revenue row |
| Northrop Grumman | 0/3 | Statement and row selection | 0/3 | Source identity at the Microsoft cover fallback |

| FY2021 control | Standalone first gap | Filing workflow first gap or result |
| --- | --- | --- |
| Marriott International | Statement and row selection | Source identity at the Microsoft cover fallback |
| Lockheed Martin | Complete citable statement period inventory | Grounded abstention |
| RTX | Complete citable statement period inventory after the shared fiscal year-end check | Expected a Years Ended header |
| CSX | Complete citable statement period inventory after the ambiguous fiscal columns check | Ambiguous fiscal-year columns |

The per-case score preserves each reviewed mapping, fact status, answer
outcome, and first applicable diagnostic. The complete run preserves
the underlying evidence and reopened citation text. A filing workflow
selection is unobserved when the workflow emits neither a statement
period locator nor a fact with a row locator.
[Per-case score](fresh-lookup/score.json) · [Complete run](fresh-lookup/run.json.gz)

## Freeze and custody

The order and protocol were committed in `6ad19c9` before retrieval.
Clorox's primary 10-K incorporates the audited statements from Exhibit 99.1.
General Mills presents the audited statement as positioned HTML without
physical table cells. General Dynamics and Northrop Grumman entered in the
prespecified reserve order. The cohort has ten calendar-year issuers,
one fixed noncalendar year-end issuer, and one 52/53-week issuer.
Marriott and General Dynamics have unlabeled revenue totals whose row
context and component sums are recorded in the independent review.

Original fiscal headings, value cells, and reporting intervals were
reviewed independently of FRAG. SEC Company Facts corroborated all
36 amounts and intervals by accession. The disjointness audit found zero
family, CIK, accession, and original SHA-256 overlaps against 44 earlier
originals, 12 #65 development originals, 12 #65 holdout originals, and
12 #77 originals. The freeze lists each original URL and SHA-256.
[Protocol](FRESH_LOOKUP_PROTOCOL.md) · [Freeze and original hashes](fresh-lookup/freeze.json)

The final evaluator was committed in `8041cd3`, and the freeze and sealed
archives were committed in `4791993` before the first candidate run. The
pinned #77 candidate and #85 candidate received identical runner inputs
in separate processes. The candidate's normal standalone selector was
called with its period-inventory option. Both standalone scores use the
selector's returned evidence. The historical #77 worker also forwarded
period inventory from an internal inspection call. The filing workflow
used the existing inspection, answer, and citation functions. The fixed lookup
adapter exercised plan validation locally. Scorer references were held
in a separate archive, and the worker received originals, submissions,
and questions. The earlier #77 freeze, run, and score are retained as
the historical evaluation on that separate cohort.
[Runner archive](fresh-lookup/runner/inputs.zip) · [Scorer archive](fresh-lookup/scorer/expected.zip) · [Historical #77 record](FRESH_VERIFICATION_HOLDOUT.md)

## Offline reproduction

Use Windows PowerShell from the repository root with the project's locked
virtual environment on Python 3.12.14 and both pinned revisions in Git
history. Both workers and the scorer block sockets.

```powershell
$evaluator = 'artifacts/phase06/fresh_lookup_holdout.py'
$published = 'artifacts/phase06/fresh-lookup'
New-Item -ItemType Directory -Force build | Out-Null
$replay = "build/issue85-replay-$([guid]::NewGuid().ToString('N'))"
.venv/Scripts/python.exe $evaluator run $published $replay
if ($LASTEXITCODE -ne 0) { throw 'Fresh lookup replay failed.' }
foreach ($name in 'run.json.gz', 'score.json') {
    if ((Get-FileHash "$replay/$name").Hash -ne (Get-FileHash "$published/$name").Hash) {
        throw "Fresh lookup replay differs for $name."
    }
    Get-FileHash "$replay/$name"
}
```

Both runs reproduced the complete outputs byte for byte.

| Artifact | SHA-256 |
| --- | --- |
| Runner archive | `ce3df81ca92723c1323f309ffd5f9ca7681938db48a1bbfd615011804a4d9407` |
| Scorer archive | `ba70f836953228e6fac722ec9f0a18bdbc03a0cf5b5dc9a9fca8a77b4138f0d0` |
| Canonical freeze | `e1dade6e7486b34e73b38167a7c41f922fd25616c9dca0fffe4b3964ba78f070` |
| `run.json.gz` | `42b54fd3430e3230cba717509245243ae81f1188dd6c6e55603841547bbb0796` |
| `score.json` | `46d8dfd1ebbecd8ff496f4f94443f23024e7e8aa9189173ea28d52fc834a8077` |
