"""Replay Jacobs' archived reviews through the active Ask endpoint."""

import argparse
from contextlib import contextmanager
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from shutil import rmtree
import sys
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

from frag import annual_statement_claims
from frag.citations import citation_text
from frag.filing_claims import position_reference
from frag.local_model import InvalidModelResponse, ModelUnavailable, PromptBudget, RecognitionReviewer
from frag.store import SourceMetadata, SourceStore
from frag.web import create_app


PHASE = Path(__file__).resolve().parent
BUDGET_ARCHIVE_SHA = "395e7c5edd6f0c0ae51fe793f145681f9adbd6ef5c71fe04adf2433bcac05607"
FIRST_PASS_ARCHIVE_SHA = "783ac561820d3d452045677283a1e972da5c9a484108c6819b6a59d8257b46f1"
DIGEST = "cbb21faf54f364811fab9177040ccea907fbf69b82168ef685832539e64d401e"
OBSERVATIONS = {
    2023: ("2022-10-01", "2023-09-29", "10,851,420", "10851420000", "8:1435493"),
    2024: ("2023-09-30", "2024-09-27", "11,500,941", "11500941000", "8:1434588"),
    2025: ("2024-09-28", "2025-09-26", "12,029,783", "12029783000", "8:1433683"),
}
COMPARATIVE_PERIOD_REF = "8:1432689"
NOTE14 = {
    "8:3081765": "Discontinued Operations",
    "8:3086815": "earnings from discontinued operations, net of tax",
    "8:3117069": "prior year operating results of the SpinCo Business",
}
SCOPE_CONTEXT = "8:1824186"
OMITTED = {"8:1937963", "8:3251438"}
MISSING_REVIEW = "The model left nominated original disclosures without an applicability decision."


def original_from_custody():
    with ZipFile(PHASE / "annual-lookup-evaluation/custody.zip") as custody:
        runner = custody.read("runner/inputs.zip")
    with ZipFile(BytesIO(runner)) as inputs:
        manifest = json.loads(inputs.read("manifest.json"))
        filing, = [item for item in manifest["sources"] if item["ticker"] == "J"]
        original = inputs.read(filing["path"])
    assert sha256(original).hexdigest() == DIGEST == filing["file_sha256"]["original.htm"]
    return filing, original


def archived_runs():
    archive = (PHASE / "recognition-coverage-budget-captures.zip").read_bytes()
    first_pass = (PHASE / "step-3-disclosure-recovery-captures.zip").read_bytes()
    assert sha256(archive).hexdigest() == BUDGET_ARCHIVE_SHA
    assert sha256(first_pass).hexdigest() == FIRST_PASS_ARCHIVE_SHA
    with ZipFile(BytesIO(archive)) as captures, ZipFile(BytesIO(first_pass)) as earlier:
        for year in OBSERVATIONS:
            case = json.loads(gzip.decompress(captures.read(f"J-{year}.json.gz")))
            coverage = json.loads(captures.read(f"J-{year}-coverage.json"))
            control = json.loads(gzip.decompress(earlier.read(f"corrected/targets/control/J-{year}.json.gz")))
            assert case["stages"] == control["stages"] + [row["stage"] for row in coverage["requests"]]
            assert case["calls"] == control["calls"] + [
                {key: row[key] for key in ("request", "reply")} for row in coverage["requests"]
            ]
            yield year, case, coverage


def check_request(stage, saved, request):
    # The archive records the experiment server alias at the transport boundary.
    before = {key: value for key, value in saved.items() if key != "model"}
    after = {key: value for key, value in request.items() if key != "model"}
    assert before == after, f"{stage} differs from #208: {[key for key in before if before[key] != after.get(key)]}"


@contextmanager
def replay_workspace(parent):
    directory = parent / f"jacobs-scope-{uuid4().hex}"
    directory.mkdir()
    try:
        yield directory
    finally:
        if directory.resolve().parent == parent:
            rmtree(directory)


class ReplayReviewer(RecognitionReviewer):
    def __init__(self, archived, coverage, control, live, saved_scope):
        self.archive = dict(zip(archived["stages"], archived["calls"], strict=True))
        self.coverage = {receipt["stage"]: receipt for receipt in coverage["requests"]}
        self.used = []
        self.control = control
        self.live = live
        self.saved_scope = saved_scope

    def prompt_budget(self, payload):
        match = next((receipt for receipt in self.coverage.values()
                      if receipt["request"]["messages"] == payload["messages"]), None)
        if match is not None:
            check_request(match["stage"], match["request"], payload)
            return PromptBudget(match["prompt_tokens_before_inference"],
                                match["output_reservation"], match["context_tokens"])
        assert "scope" in json.dumps(payload["messages"][0]).lower(), "Unexpected budget probe"
        if self.saved_scope is not None:
            saved, = (receipt for receipt in self.saved_scope.values() if receipt["request"] == payload)
            if saved.get("status") == "reviewer_unavailable":
                raise ModelUnavailable
            if saved.get("budget_attempts"):
                return PromptBudget(**saved["budget_attempts"][0])
        return super().prompt_budget(payload) if self.live else PromptBudget(2000, payload["max_tokens"], 8192)

    def __call__(self, stage, request):
        if stage.startswith("notes-scope-"):
            if self.saved_scope is not None:
                saved = self.saved_scope[stage]
                assert saved["request"] == request, f"The captured scope request changed at {stage}."
                if saved.get("reply") is None:
                    error = {"ModelUnavailable": ModelUnavailable, "TimeoutError": TimeoutError,
                             "InvalidModelResponse": InvalidModelResponse}[saved["status"]]
                    raise error
                return saved["reply"]
            return super().__call__(stage, request) if self.live else self.scope_reply(request)
        self.used.append(stage)
        call = self.archive[stage]
        check_request(stage, call["request"], request)
        if call["reply"]["finish_reason"] == "length":
            raise InvalidModelResponse("The local model ran out of output tokens.")
        assert call["reply"]["finish_reason"] == "stop", stage
        return call["reply"]["content"]

    def scope_reply(self, request):
        evidence = json.loads(request["messages"][1]["content"])
        note, = evidence["candidate"]["sources"]
        statement = evidence["statement"]
        year = evidence["observation"]["reporting_period"]["fiscal_year"]
        if note not in NOTE14:
            claim = dict(relationship="unresolved", reason="The original scope relationship remains uncertain.")
        else:
            assert SCOPE_CONTEXT in evidence["scope_context"], evidence["scope_context"]
            claim = dict(relationship="explains_exclusion",
                         reason="The filing reports the separated businesses as discontinued operations for the periods presented.")
        claim.update(fiscal_year=year, statement_amount=statement["amount"], statement_period=statement["period"],
                     disclosure=note, scope_evidence=SCOPE_CONTEXT)
        if note in NOTE14 and self.control == "wrong-period":
            assert year == 2025
            claim["statement_period"] = COMPARATIVE_PERIOD_REF
        if note in NOTE14 and self.control == "missing":
            del claim["scope_evidence"]
        if note in NOTE14 and self.control == "conflict":
            claim.update(relationship="same_scope_conflict", reason="Controlled same-scope conflict reply.")
        return json.dumps({"claims": [claim]})


def inspect_run(filing, original, year, archived, coverage, *, control, live, workdir, disable_scope=False,
                saved_scope=None):
    reviewer = ReplayReviewer(archived, coverage, control, live, saved_scope)
    actual = annual_statement_claims.interpret_statement
    captured = {}

    def capture(*args, **options):
        # Preserve the archived statement-review protocol and naming allowance.
        options["naming_nomination_max_tokens"] = 200
        options["semantic_statement_review"] = False
        if disable_scope and "adjudicate_disclosure_scope" in options:
            options["adjudicate_disclosure_scope"] = False
        result = actual(*args, **options)
        captured.update(result)
        return result

    def intent(_):
        return json.dumps({"operation": "lookup", "issuer": "Jacobs", "years": [year],
                           "equal_length": False, "clarification": None})

    with replay_workspace(workdir) as temporary:
        store = SourceStore(Path(temporary) / "store")
        source = store.ingest_bytes(original, provenance="local_original", metadata=SourceMetadata(
            company=filing["issuer"], accession=filing["accession"], form=filing["form"],
            filing_date=filing["filing_date"], source_url=filing["source_url"],
        ))

        def preserved_filing(active_store, issuer, fiscal_year, **_):
            assert (issuer, fiscal_year) == ("Jacobs", year)
            return active_store.inspect(source["source_id"])

        with patch.object(annual_statement_claims, "interpret_statement", capture), \
                patch("frag.web.acquire_annual_filing", preserved_filing):
            app = create_app(store, Path(temporary), intent_model=intent, recognition_model=reviewer,
                             recognition_model_id="archived-208-jacobs")
            app.testing = True
            client = app.test_client()
            response = client.post("/api/collection/lookup",
                                   json={"question": f"What was Jacobs revenue in FY{year}?"},
                                   headers={"X-Frag-Ask": "1"})
            assert response.status_code == 200, response.get_json()
            answer = response.get_json()
            answer_citations = {}
            for citation in answer.get("citations", []):
                if "href" in citation:
                    reopened = client.get(citation["href"])
                    assert reopened.status_code == 200, (citation["href"], reopened.status_code)
                    answer_citations[citation["id"]] = reopened.get_data(as_text=True)

    assert reviewer.used == archived["stages"], reviewer.used
    fact, = [row for row in captured["observations"] if row["reporting_period"]["fiscal_year"] == year]
    assert (fact["reporting_period"]["start"], fact["reporting_period"]["end"], fact["raw_amount"],
            fact["normalized_amount"], position_reference(fact["locators"]["value"])) == OBSERVATIONS[year]
    assert fact["currency"] == "USD" and fact["scale"] == 1000
    assert fact["locators"] == archived["case"]["lookup"]["fact"]["locators"]
    assert captured["period_interpretation"]["dated_observations"] == archived["case"]["period_interpretation"]["dated_observations"]
    assert fact["recognition_coverage"] == archived["case"]["lookup"]["fact"]["recognition_coverage"]
    assert fact["status"] == "provisional" and "applicable_notes" in fact["unresolved_requirements"]
    assert answer["status"] == "evidence_unavailable" and "fact" not in answer
    assert "invalid naming references at period-names-3" in answer["message"]
    assert MISSING_REVIEW in answer["message"]
    start, end, raw, _, _ = OBSERVATIONS[year]
    assert all(fragment in answer_citations["revenue"] for fragment in (start, end, raw, "iso4217:USD"))
    notes = captured["notes_interpretation"]
    outcome = notes["outcomes"][fact["fact_id"]]
    scope_calls = {stage: receipt for stage, receipt in notes["calls"].items() if stage.startswith("notes-scope-")}
    assert MISSING_REVIEW in outcome["gaps"], outcome["gaps"]

    decisions = {source: decision for decision in outcome["decisions"] for source in decision["sources"]}
    archived_outcome, = archived["case"]["notes_interpretation"]["outcomes"].values()
    archived_decisions = {source: decision for decision in archived_outcome["decisions"]
                          for source in decision["sources"]}
    assert {ref: decisions.get(ref) for ref in OMITTED} == {
        ref: archived_decisions.get(ref) for ref in OMITTED
    }
    note_status = {ref: decisions[ref]["status"] for ref in NOTE14}
    expected = "conflicting" if disable_scope or control != "positive" else "supported"
    controlled = not live and saved_scope is None
    if controlled:
        assert set(note_status.values()) == {expected}, note_status
        assert bool(scope_calls) is not disable_scope
    assert decisions["8:2426759"] == archived_decisions["8:2426759"]
    reopened = {}
    for note in fact["applicable_notes"]:
        locator = note["locator"]
        ref = position_reference(locator["start"] if "start" in locator else locator)
        if ref in NOTE14:
            excerpt = citation_text(original, DIGEST, note)
            assert NOTE14[ref] in excerpt
            reopened[ref] = excerpt
        elif ref == SCOPE_CONTEXT and ref in decisions:
            reopened[ref] = citation_text(original, DIGEST, note)
    assert NOTE14.keys() <= reopened.keys()
    assert all(amount in reopened["8:3086815"] for amount in ("(3,200)", "5,472,979", "5,500,994"))
    assert all(answer_citations[f"disclosure-{ref.replace(':', '-')}"] == excerpt
               for ref, excerpt in reopened.items())
    if controlled and expected == "supported":
        assert "as discontinued operations for all periods presented" in reopened[SCOPE_CONTEXT]
        assert outcome["gaps"] == [MISSING_REVIEW]
    elif controlled:
        assert outcome["gaps"] == archived_outcome["gaps"]
    return {
        "original_sha256": DIGEST, "observation": fact, "answer": answer, "answer_citations": answer_citations,
        "scope_calls": scope_calls, "scope_note_status": note_status, "scope_citations": reopened,
        "other_omitted_candidates": sorted(OMITTED - archived_decisions.keys()), "gaps": outcome["gaps"],
    }


def block_network(event, _):
    if event.startswith("socket."):
        raise RuntimeError(f"Network unavailable in archived replay ({event}).")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live-scope", action="store_true")
    mode.add_argument("--baseline", action="store_true")
    mode.add_argument("--replay-scope", type=Path)
    arguments = parser.parse_args()
    if not arguments.live_scope:
        sys.addaudithook(block_network)
    saved = json.loads(arguments.replay_scope.read_text(encoding="utf-8")) if arguments.replay_scope else None
    filing, original = original_from_custody()
    results = {}
    for year, archived, coverage in archived_runs():
        label = str(year)
        results[label] = inspect_run(filing, original, year, archived, coverage, control="positive",
                                     live=arguments.live_scope, disable_scope=arguments.baseline,
                                     workdir=arguments.output.parent.resolve(),
                                     saved_scope=saved[label]["scope_calls"] if saved else None)
        if saved:
            assert results[label] == saved[label], f"The archived scope result changed in FY{year}."
        if year == 2025 and not (arguments.baseline or arguments.live_scope or saved):
            for control in ("wrong-period", "missing", "conflict"):
                results[control] = inspect_run(filing, original, year, archived, coverage, control=control,
                                               live=False, workdir=arguments.output.parent.resolve())
    with arguments.output.open("x", encoding="utf-8", newline="\n") as receipt:
        json.dump(results, receipt, ensure_ascii=False, indent=2, sort_keys=True)
        receipt.write("\n")
    for label, result in results.items():
        print(label, result["observation"]["normalized_amount"], result["scope_note_status"], result["answer"]["status"])


if __name__ == "__main__":
    main()
