import gzip
import json
from pathlib import Path

from pytest import CaptureFixture, MonkeyPatch

from frag.cli import main

ROOT = Path(__file__).resolve().parents[1]
ANCHOR = ROOT / "artifacts/phase01/originals/msft-20230630.htm.gz"
PRIOR = ROOT / "artifacts/phase03/originals/msft-10k_20220630.htm.gz"
GROWTH_QUESTION = "What was Microsoft's reported consolidated revenue growth from FY2022 to FY2023?"


def test_collection_growth_cli_uses_selected_verified_pair(tmp_path: Path) -> None:
    from test_source_workflow import invoke, success

    filing = tmp_path / "filing.html"
    filing.write_bytes(gzip.decompress(ANCHOR.read_bytes()))
    store_args = ("--store", str(tmp_path / "store"))
    source = success("ingest", str(filing), "--provenance", "local_original", *store_args)
    filing.unlink()
    record = tmp_path / "growth.json"
    result = success("ask-collection", GROWTH_QUESTION, "--record", str(record), *store_args)
    assert result["status"] == "calculated"
    assert result["percent"] == {"unit": "percent", "value": "6.88"}
    assert result["trace"][0]["result"] == "13645000000"
    assert [citation["locator"]["line"] for citation in result["citations"][:2]] == [4403, 4399]
    assert result["scope_caveats"]
    assert all(citation["source_hash"] == source["source_hash"] for citation in result["citations"])
    assert result == success("replay-collection", str(record), *store_args)
    validation = json.loads(record.read_bytes())
    assert set(validation["selected_evidence_ids"]) == {fact["fact_id"] for fact in result["operands"]}
    assert "note-8" in {item["id"] for item in validation["selected_context"]}
    validation["search_version"] = "annual-revenue-search-v1"
    record.write_text(json.dumps(validation), encoding="utf-8")
    rejected = invoke("replay-collection", str(record), *store_args)
    assert rejected.returncode == 1
    assert "does not match the replayed run" in rejected.stderr


def test_collection_growth_reports_context_missing_from_actual_selection(tmp_path: Path) -> None:
    from test_source_workflow import success

    filing = tmp_path / "filing.html"
    filing.write_bytes(gzip.decompress(ANCHOR.read_bytes()))
    store_args = ("--store", str(tmp_path / "store"))
    success("ingest", str(filing), "--provenance", "local_original", *store_args)
    result = success("ask-collection", GROWTH_QUESTION, "--context-limit", "2", *store_args)
    assert result["status"] == "evidence_unavailable"
    assert result["percent"] is None
    assert result["stop_reason"] == "missing_context"
    assert "note-8" in result["issues"][0]["requirements"]
    assert {item["fact"]["normalized_amount"] for item in result["observations"]} == {
        "198270000000", "211915000000",
    }
    partial = success("ask-collection", GROWTH_QUESTION, "--context-limit", "8", *store_args)
    comparison, = partial["comparisons"]
    assert comparison["basis"] is None
    assert any("Nuance was consolidated" in caveat for caveat in comparison["scope_caveats"])
    assert "note-8" in {citation["id"] for citation in partial["citations"]}


def test_collection_cli_returns_verified_reporting_periods(
    tmp_path: Path, capsys: CaptureFixture[str], monkeypatch: MonkeyPatch,
) -> None:
    store_args = ["--store", str(tmp_path / "store")]

    def invoke(*args: str) -> dict[str, object]:
        assert main([*args, *store_args], intent_model=None) == 0
        output: dict[str, object] = json.loads(capsys.readouterr().out)
        return output

    anchor = tmp_path / "msft-20230630.htm"
    anchor.write_bytes(gzip.decompress(ANCHOR.read_bytes()))
    anchor_args = ("ingest", str(anchor), "--provenance", "local_original", "--filing-date", "2023-07-27")
    anchor_source = invoke(*anchor_args)
    prior = tmp_path / "msft-20220630.htm"
    prior.write_bytes(gzip.decompress(PRIOR.read_bytes()))
    prior_source = invoke("ingest", str(prior), "--provenance", "local_original",
                          "--accession", "0001564590-22-026876", "--filing-date", "2022-07-28")
    synthetic_source = invoke("ingest", str(ROOT / "tests/fixtures/synthetic_income.html"),
                              "--company", "Synthetic Example", "--provenance", "synthetic")
    before = invoke("index-collection")
    invoke(*anchor_args)
    assert before == invoke("index-collection")

    for ambiguous in ("FY2023 revenue", "Microsoft revenue", "Microsoft FY2022 or FY2023 revenue",
                      "Microsoft and Synthetic Example FY2022 revenue", "Microsoft FY2022 segment revenue",
                      "Microsoft FY2023 revenue guidance"):
        assert invoke("ask-collection", ambiguous)["status"] == "clarify"
    assert invoke("ask-collection", "Microsoft FY2021 revenue")["status"] == "evidence_unavailable"
    assert invoke("ask-collection", "Synthetic Example FY2023 revenue")["status"] == "evidence_unavailable"
    for phrasing in ("What was FY2023 revenue for Microsoft?", "Microsoft Corporation (MSFT) FY2023 revenue"):
        assert invoke("ask-collection", phrasing)["status"] == "answered"

    record = tmp_path / "lookup.json"
    answer = invoke("ask-collection", "What was Microsoft's revenue in FY2022?", "--record", str(record))
    run = json.loads(record.read_bytes())
    assert run["outcome"] == answer
    assert run["snapshot"] == before
    assert run["selected_evidence_ids"] == [run["outcome"]["fact"]["fact_id"]]
    assert run["outcome"]["fact"]["normalized_amount"] == "198270000000"
    assert run["outcome"]["fact"]["filing_date"] == "2023-07-27"
    assert run["outcome"]["citations"][0]["locator"]["line"] == 4403
    assert run["outcome"]["citations"][0]["source_id"] == anchor_source["source_id"]
    candidates = {(item["source_id"], item["reporting_period"]["fiscal_year"]): item["exclusions"]
                  for item in run["ranked_candidates"]}
    assert "unverified" in candidates[(prior_source["source_id"], 2022)]
    assert "different_reporting_period" in candidates[(anchor_source["source_id"], 2023)]
    assert "different_company" in candidates[(synthetic_source["source_id"], 2022)]
    assert len(candidates) == 6

    # Replay pins the original inputs even after a new source is preserved.
    invoke("ingest", str(ROOT / "tests/fixtures/synthetic.html"), "--provenance", "synthetic")
    expanded = invoke("index-collection")
    assert before != expanded
    assert invoke("replay-collection", str(record)) == answer
    run["snapshot"]["extraction_version"] = "different-parser-version"
    altered = tmp_path / "altered.json"
    altered.write_text(json.dumps(run), encoding="utf-8")
    assert main(["replay-collection", str(altered), *store_args]) == 1
    assert "saved collection snapshot does not match" in capsys.readouterr().err

    # A newer evidence version bypasses the older cached extraction.
    monkeypatch.setattr("frag.verification.EVIDENCE_VERSION", "updated-evidence")
    monkeypatch.setattr("frag.store.RESULT_VERSION", "updated-extraction")
    refreshed = invoke("index-collection")
    assert refreshed["snapshot_id"] != expanded["snapshot_id"]
    assert refreshed["fact_ids"] == expanded["fact_ids"]
    assert refreshed["parents"] == expanded["parents"]
    updated = invoke("ask-collection", "MSFT FY2022 revenue")
    assert updated["citations"] != answer["citations"]
    assert updated["fact"] == (run["outcome"]["fact"] | {"evidence_version": "updated-evidence"})


def test_collection_browser_api_opens_original_cell(tmp_path: Path) -> None:
    from frag.store import SourceStore
    from frag.web import create_app

    store = SourceStore(tmp_path / "store")
    original = gzip.decompress(ANCHOR.read_bytes())
    source = store.ingest_bytes(original, provenance="local_original")
    client = create_app(store, tmp_path, intent_model=None).test_client()
    path = "/api/collection/lookup"
    question = {"question": "What was Microsoft FY2023 revenue?"}
    assert client.post(path, json=question).status_code == 403
    answer = client.post(path, json=question, headers={"X-Frag-Ask": "1"})
    assert answer.status_code == 200
    assert answer.headers["Cache-Control"] == "no-store"
    data = answer.get_json()
    assert data["fact"]["normalized_amount"] == "211915000000"
    href = data["citations"][0]["href"]
    excerpt = client.get(href)
    assert excerpt.status_code == 200
    assert excerpt.mimetype == "text/plain"
    body = excerpt.get_data(as_text=True)
    assert source["source_hash"] in body
    assert body.endswith("Total revenue\n2023\n(In millions, except per share amounts)\n211,915\n")
    note = next(citation for citation in data["citations"] if citation["id"] == "note-8")
    assert "On March 4, 2022" in client.get(note["href"]).text
    assert client.get(href.rsplit("/", 1)[0] + "/stale-version").status_code == 404

    growth = client.post(path, json={"question": GROWTH_QUESTION}, headers={"X-Frag-Ask": "1"}).get_json()
    assert growth["percent"]["value"] == "6.88"
    for citation in growth["citations"]:
        excerpt = client.get(citation["href"])
        assert excerpt.status_code == 200
        assert source["source_hash"] in excerpt.text
        if citation["id"] == "note-8":
            assert "On March 4, 2022" in excerpt.text
            assert client.get(citation["href"].rsplit("/", 1)[0] + "/stale-disclosure").status_code == 404


def test_collection_live_trace_ranks_verified_and_excluded_observations(tmp_path: Path) -> None:
    from frag.store import SourceMetadata, SourceStore
    from frag.web import create_app

    store = SourceStore(tmp_path / "store")
    anchor = store.ingest_bytes(gzip.decompress(ANCHOR.read_bytes()), provenance="local_original")
    prior = store.ingest_bytes(
        gzip.decompress(PRIOR.read_bytes()), provenance="local_original",
        metadata=SourceMetadata(accession="0001564590-22-026876", filing_date="2022-07-28"),
    )
    client = create_app(store, tmp_path, intent_model=None).test_client()
    path = "/api/collection/lookup"
    headers = {"X-Frag-Ask": "1"}
    request = {"question": "What was Microsoft's revenue in FY2022?"}
    answer = client.post(path, json=request, headers=headers).get_json()
    response = client.post(path, json=request | {"trace": "stream"}, headers=headers)
    assert response.mimetype == "application/x-ndjson"
    assert response.headers["Cache-Control"] == "no-store"
    events = [json.loads(line) for line in response.data.splitlines()]
    assert events[-1]["outcome"] == answer
    stages = {event["stage"]["kind"]: event["stage"] for event in events if event["type"] == "stage-finish"}
    assert "propose_plan" not in {event.get("stage", {}).get("kind") for event in events}
    assert stages["load_scope"]["output"]["snapshot_id"] == answer["snapshot_id"]
    assert stages["load_scope"]["output"]["source_count"] == 2
    assert stages["resolve_request"]["output"]["request"]["fiscal_year"] == 2022
    retrieval = stages["retrieve_evidence"]["output"]
    assert retrieval["total_candidates"] == 4
    assert not retrieval["truncated"]
    assert retrieval["ranked_candidates"][0]["source_id"] == anchor["source_id"]
    assert retrieval["ranked_candidates"][0]["keyword_score"] > 0
    assert retrieval["ranked_candidates"][0]["exclusions"] == []
    assert retrieval["ranked_candidates"][0]["normalized_amount"] == answer["fact"]["normalized_amount"]
    assert retrieval["ranked_candidates"][0]["period_locators"]["year_header"] == answer["fact"]["locators"]["year_header"]
    assert any(row["source_id"] == prior["source_id"] and "unverified" in row["exclusions"]
               for row in retrieval["ranked_candidates"])
    fact_id = answer["fact"]["fact_id"]
    assert retrieval["selected_evidence_ids"] == [fact_id]
    evidence, = retrieval["selected_evidence"]
    assert evidence["citation"]["href"] == answer["citations"][0]["href"]
    assert evidence["currency"] == "USD"
    assert evidence["basis"] == answer["fact"]["basis"]
    reviews = retrieval["disclosure_evidence"]["observation_reviews"]
    verified = next(review for review in reviews if review["fact_id"] == fact_id)
    assert verified["applicability"] == "verified"
    assert verified["candidates_considered"] == verified["verified_applicable_notes"]
    assert verified["source_id"] == anchor["source_id"]
    assert all(row["locator"] for row in verified["verified_applicable_notes"])
    provisional = next(review for review in reviews if review["source_id"] == prior["source_id"])
    assert provisional["applicability"] == "unresolved"
    assert provisional["verified_applicable_notes"] == []
    assert fact_id in stages["check_evidence"]["evidence_refs"]
    assert "note-8" in stages["check_evidence"]["output"]["note_ids"]


def test_collection_trace_omits_private_source_url(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    from frag.store import SourceMetadata, SourceStore
    from frag.verification import REFERENCE
    from frag.web import create_app

    store = SourceStore(tmp_path / "store")
    url = "https://synthetic:private@example.invalid/report?token=private"
    monkeypatch.setitem(REFERENCE["identity"], "reviewed_copy_url", url)
    store.ingest_bytes(gzip.decompress(ANCHOR.read_bytes()), provenance="local_original",
                       metadata=SourceMetadata(source_url=url))
    client = create_app(store, tmp_path, intent_model=None).test_client()
    response = client.post("/api/collection/lookup", headers={"X-Frag-Ask": "1"}, json={
        "question": "What was Microsoft's revenue in FY2023?", "trace": "completed",
    })
    assert response.status_code == 200
    body = response.get_json()
    assert body["source"]["source_url"] == url
    trace = body["explorer_trace"]
    assert "token=private" not in json.dumps(trace)
    assert trace["events"][-1]["outcome"]["source"]["source_url"] is None


def test_collection_live_trace_preserves_calculation_and_partial_observations(tmp_path: Path) -> None:
    from frag.store import SourceMetadata, SourceStore
    from frag.web import create_app

    store = SourceStore(tmp_path / "store")
    store.ingest_bytes(gzip.decompress(ANCHOR.read_bytes()), provenance="local_original")
    synthetic = (ROOT / "tests/fixtures/synthetic_income.html").read_bytes()
    for variant in range(8):
        store.ingest_bytes(synthetic + f"\n<!-- Synthetic observation {variant} -->".encode(),
                           provenance="synthetic", metadata=SourceMetadata(company="Synthetic Example"))
    client = create_app(store, tmp_path, intent_model=None).test_client()
    path = "/api/collection/lookup"
    headers = {"X-Frag-Ask": "1"}

    for question in (GROWTH_QUESTION, GROWTH_QUESTION.replace("FY2022", "FY2021")):
        request = {"question": question}
        baseline = client.post(path, json=request, headers=headers).get_json()
        response = client.post(path, json=request | {"trace": "stream"}, headers=headers)
        events = [json.loads(line) for line in response.data.splitlines()]
        assert events[-1]["outcome"] == baseline
        finished = {event["stage"]["kind"]: event["stage"] for event in events if event["type"] == "stage-finish"}
        retrieval = finished["retrieve_evidence"]["output"]
        assert retrieval["truncated"]
        assert retrieval["omitted_candidates"] == retrieval["total_candidates"] - len(retrieval["ranked_candidates"])
        for evidence in retrieval["selected_evidence"]:
            assert evidence["reporting_period"]["fiscal_year"] in (2022, 2023)
            assert evidence["scale"] == 1_000_000
            assert client.get(evidence["citation"]["href"]).status_code == 200
        checks = finished["check_evidence"]
        if question == GROWTH_QUESTION:
            assert baseline["status"] == "calculated"
            assert baseline["percent"]["value"] == "6.88"
            calculation = finished["validate_execute"]
            assert calculation["parent_id"] == checks["id"]
            assert set(calculation["evidence_refs"]) == set(retrieval["selected_evidence_ids"])
            assert {operand["role"] for operand in calculation["output"]["operands"]} == {"prior", "current"}
            assert checks["output"]["preserved_comparisons"][0]["status"] == "compatible"
        else:
            assert baseline["status"] == "evidence_unavailable"
            observation, = baseline["observations"]
            assert observation["fact"]["normalized_amount"] == "211915000000"
            assert checks["output"]["issues"][0]["fiscal_year"] == 2021
            assert checks["output"]["used_evidence_ids"] == [observation["fact"]["fact_id"]]
            assert any(event["type"] == "stage-skip" and event["stage"]["kind"] == "validate_execute"
                       for event in events)
