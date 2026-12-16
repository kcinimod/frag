"""Run unified Ask against a frozen SEC transport without reading scoring inputs."""

import argparse
from email.message import Message
import gzip
from hashlib import sha256
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import re
import sys
from time import perf_counter
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.parse import urlsplit
from unittest.mock import patch

from frag import local_model, sec, web
from frag.store import SourceStore


API_PATH = "/api/collection/lookup"
ASK_HEADER = {"X-Frag-Ask": "1"}
CASE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}")
CITATION_PATH = re.compile(r"/api/(?:collection|sources/[^/]+/(?:growth|lookup))/citations/[A-Za-z0-9%:/_.?=&-]+")


def encoded(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value):
    return sha256(value).hexdigest()


def read_inputs(path):
    data = json.loads(path.read_bytes())
    if set(data) != {"cases", "responses"} or not data["cases"]:
        raise ValueError("Candidate inputs require only cases and recorded SEC responses.")
    cold_questions = {}
    seen = set()
    for case in data["cases"]:
        case_id, question, warm_of = case["id"], case["question"], case.get("warm_of")
        if (set(case) - {"id", "question", "warm_of"} or not CASE_ID.fullmatch(case_id)
                or case_id.casefold() in seen or not isinstance(question, str) or not question.strip()):
            raise ValueError(f"Invalid or duplicate candidate case {case_id!r}.")
        if warm_of is None:
            cold_questions[case_id] = question
        elif cold_questions.get(warm_of) != question:
            raise ValueError(f"Warm case {case_id!r} must repeat a preceding cold question verbatim.")
        seen.add(case_id.casefold())
    resources = {}
    for url, item in data["responses"].items():
        parts = urlsplit(url)
        if (parts.scheme != "https" or parts.netloc not in ("www.sec.gov", "data.sec.gov")
                or parts.query or parts.fragment or set(item) - {"file", "content_type", "sha256", "status"}):
            raise ValueError(f"Invalid recorded SEC response for {url}.")
        source = (path.parent / item["file"]).resolve()
        if not source.is_relative_to(path.parent):
            raise ValueError(f"SEC response file is outside the input directory for {url}.")
        body = source.read_bytes()
        if digest(body) != item["sha256"]:
            raise ValueError(f"SEC response hash mismatch for {url}.")
        resources[url] = (item, body)
    return data["cases"], resources


class RecordedResponse(BytesIO):
    def __init__(self, url, body, status, headers):
        super().__init__(body)
        self.url = url
        self.status = status
        self.headers = headers

    def geturl(self):
        return self.url


class SECTransport:
    """Replace the SEC opener while leaving candidate validation and acquisition in place."""

    def __init__(self, resources):
        self.resources = resources
        self.calls = []

    def build_opener(self, *_handlers):
        return self

    def open(self, request, *, timeout):
        url = request.full_url
        item, body = self.resources.get(url, ({}, b""))
        status = item.get("status", 200 if item else 404)
        content_type = item.get("content_type", "text/plain")
        self.calls.append({
            "url": url, "method": request.get_method(), "status": status, "recorded": bool(item),
            "kind": "filing" if urlsplit(url).path.startswith("/Archives/edgar/data/") else "metadata",
            "sha256": digest(body) if item else None, "bytes": len(body), "content_type": content_type,
            "timeout_seconds": timeout,
        })
        headers = Message()
        headers["Content-Type"] = content_type
        headers["Content-Length"] = str(len(body))
        response = RecordedResponse(url, body, status, headers)
        if status != 200:
            detail = "Recorded SEC response" if item else "SEC URL missing from frozen inputs"
            raise HTTPError(url, status, detail, headers, response)
        return response


class ModelTransport:
    """Observe the candidate's native loopback JSON transport, or replay exact requests."""

    def __init__(self, replay):
        self.live = local_model._request_json
        self.stage = "question_intent"
        self.replay = replay
        self.calls = []
        self.errors = []

    def request(self, path, payload=None, **options):
        sent = {"stage": self.stage, "path": path, "payload": payload, "options": options}
        started = perf_counter()
        if self.replay is not None:
            index = len(self.calls)
            if index >= len(self.replay) or sent != self.replay[index]["request"]:
                error = f"Replay model request {index} differs for {self.stage} {path}."
                self.errors.append(error)
                raise ValueError(error)
            saved = self.replay[index]
            self.calls.append(saved | {"seconds": perf_counter() - started})
            if "error" in saved:
                error_types = {kind.__name__: kind for kind in (
                    local_model.ModelUnavailable, local_model.InvalidModelResponse, TimeoutError,
                )}
                raise error_types[saved["error"]["type"]](saved["error"]["message"])
            return saved["response"]
        try:
            response = self.live(path, payload, **options)
        except (local_model.ModelUnavailable, local_model.InvalidModelResponse, TimeoutError) as error:
            self.calls.append({"request": sent, "seconds": perf_counter() - started,
                               "error": {"type": type(error).__name__, "message": str(error)}})
            raise
        self.calls.append({"request": sent, "response": response, "seconds": perf_counter() - started})
        return response

    def summaries(self):
        return [
            {"stage": call["request"]["stage"], "path": call["request"]["path"], "seconds": call["seconds"],
             "request_sha256": digest(encoded(call["request"])),
             **({"error": call["error"]} if "error" in call else {
                 "response_sha256": digest(encoded(call["response"])),
                 **{key: call["response"][key] for key in ("usage", "timings", "model", "system_fingerprint")
                    if key in call["response"]},
             })}
            for call in self.calls
        ]


class Reviewer(local_model.RecognitionReviewer):
    def __init__(self, transport):
        self.transport = transport

    def __call__(self, stage, payload):
        with patch.object(self.transport, "stage", stage):
            return super().__call__(stage, payload)

    def prompt_budget(self, payload):
        with patch.object(self.transport, "stage", "recognition_prompt_budget"):
            return super().prompt_budget(payload)


def paths_to_reopen(value):
    if isinstance(value, dict):
        href = value.get("href")
        if isinstance(href, str) and CITATION_PATH.fullmatch(href):
            yield href
        for item in value.values():
            yield from paths_to_reopen(item)
    elif isinstance(value, list):
        for item in value:
            yield from paths_to_reopen(item)


def reopen_citations(client, body):
    citations = []
    for href in dict.fromkeys(paths_to_reopen(body)):
        started = perf_counter()
        reply = client.get(href)
        citations.append({"href": href, "http_status": reply.status_code, "seconds": perf_counter() - started,
                          "text": reply.get_data(as_text=True)})
    return citations


def sources(client):
    reply = client.get("/api/sources")
    body = reply.get_json()
    if reply.status_code != 200:
        return {"http_status": reply.status_code, "error": body}
    fields = ("source_id", "source_hash", "company", "accession", "form", "filing_date", "source_url", "byte_count")
    return {"http_status": 200, "source_count": body["source_count"],
            "sources": [{key: item.get(key) for key in fields} for item in body["sources"]]}


def run_case(case, *, output, assets, resources, replay):
    store_path = Path("stores") / (case.get("warm_of") or case["id"])
    transport = SECTransport(resources)
    model = ModelTransport(replay)
    sec_request = SimpleNamespace(Request=sec.request.Request, build_opener=transport.build_opener)
    logs = []

    class CaseLog(logging.Handler):
        def emit(self, record):
            logs.append(self.format(record))

    app = web.create_app(SourceStore(output / store_path), assets, recognition_model=Reviewer(model),
                         recognition_model_id=local_model.question_model_alias())
    handler = CaseLog(logging.WARNING)
    app.logger.addHandler(handler)
    request_body = {"question": case["question"], "mode": "auto", "trace": "completed"}
    try:
        with (patch.object(sec, "request", sec_request), patch.object(local_model, "_request_json", model.request),
              app.test_client() as client):
            before = sources(client)
            started = perf_counter()
            reply = client.post(API_PATH, headers=ASK_HEADER, json=request_body)
            seconds = perf_counter() - started
            body = reply.get_json(silent=True)
            sec_requests = transport.calls.copy()
            model_requests = model.summaries()
            citations = reopen_citations(client, body)
            after = sources(client)
    finally:
        app.logger.removeHandler(handler)
    if replay is not None and len(replay) != len(model.calls):
        model.errors.append(f"Replay consumed {len(model.calls)} of {len(replay)} model calls.")
    result = {
        **case, "warm_of": case.get("warm_of"), "store": store_path.as_posix(),
        "request": {"method": "POST", "path": API_PATH, "headers": ASK_HEADER, "json": request_body},
        "http_status": reply.status_code, "response": body, "seconds": seconds,
        "sec_requests": sec_requests, "post_ask_sec_requests": transport.calls[len(sec_requests):],
        "citations": citations, "model_requests": model_requests,
        "sources_before": before, "sources_after": after, "logs": logs,
        "error": body.get("error") if isinstance(body, dict) else reply.get_data(as_text=True),
        "replay_errors": model.errors,
    }
    return result, model.calls


def model_tape(output, case_id):
    return output / "model" / f"{case_id}.json.gz"


def read_rows(journal):
    return [json.loads(line) for line in journal.read_bytes().splitlines()] if journal.exists() else []


def stable_response(value):
    if isinstance(value, dict):
        return {key: stable_response(item) for key, item in value.items()
                if key not in {"run_id", "start_ms", "duration_ms", "total_ms", "original_path", "preserved_at"}}
    if isinstance(value, list):
        return [stable_response(item) for item in value]
    return value


def restrict_network(port):
    """Allow only the selected loopback model endpoint, or no network in replay."""
    def audit(event, arguments):
        if event == "socket.connect":
            address = arguments[1]
            if port is None or address != ("127.0.0.1", port):
                raise PermissionError(f"Unrecorded network connection blocked: {address!r}")
        elif event == "socket.getaddrinfo":
            host, service, *_ = arguments
            if port is None or (host, service) != ("127.0.0.1", port):
                raise PermissionError(f"Unrecorded address resolution blocked: {host!r}:{service!r}")

    sys.addaudithook(audit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True, help="Candidate-only SEC responses and questions.")
    parser.add_argument("--output", type=Path, required=True, help="New or resumable output directory.")
    parser.add_argument("--assets", type=Path, required=True, help="Candidate browser asset root.")
    parser.add_argument("--replay-from", type=Path, help="Completed live run with recorded model responses.")
    args = parser.parse_args()
    inputs, output = args.inputs.resolve(), args.output.resolve()
    cases, resources = read_inputs(inputs)
    journal, receipt, pending = (output / name for name in ("actual.jsonl", "run.json", "in-progress.json"))
    output.mkdir(parents=True, exist_ok=True)
    (output / "model").mkdir(exist_ok=True)
    if args.replay_from:
        replay_root = args.replay_from.resolve()
        baseline = read_rows(replay_root / "actual.jsonl")
        if replay_root == output or [row["id"] for row in baseline] != [case["id"] for case in cases]:
            raise ValueError("Replay requires a completed run at a different output path.")
        live_receipt = json.loads((replay_root / "run.json").read_bytes())
        os.environ["FRAG_QUESTION_MODEL_ALIAS"] = live_receipt["model_alias"]
        os.environ["FRAG_QUESTION_MODEL_PORT"] = live_receipt["model_port"]
        restrict_network(None)
    else:
        model_alias = os.environ.get("FRAG_QUESTION_MODEL_ALIAS")
        model_port = os.environ.get("FRAG_QUESTION_MODEL_PORT")
        if not model_alias or not model_port or not os.environ.get("SEC_USER_AGENT"):
            raise ValueError("Set FRAG_QUESTION_MODEL_ALIAS, FRAG_QUESTION_MODEL_PORT and SEC_USER_AGENT for the live run.")
        port = local_model._question_model_port()
        restrict_network(port)
        props = local_model._request_json("/props", port=port)
        models = local_model._request_json("/v1/models", port=port)
        if (props.get("build_info") != local_model.RUNTIME_FINGERPRINT
                or model_alias not in {item["id"] for item in models["data"]}):
            raise ValueError("Running local model does not have the pinned runtime fingerprint and configured alias.")
    settings = {"version": 1, "inputs_sha256": digest(inputs.read_bytes()),
                "runner_sha256": digest(Path(__file__).read_bytes()), "candidate": str(Path(web.__file__).resolve()),
                "model_alias": os.environ["FRAG_QUESTION_MODEL_ALIAS"],
                "model_port": os.environ["FRAG_QUESTION_MODEL_PORT"], "model_host": local_model.HOST,
                "model_timeout_seconds": local_model.TIMEOUT_SECONDS,
                "model_runtime": local_model.RUNTIME_FINGERPRINT,
                "replay_from": str(args.replay_from.resolve()) if args.replay_from else None}
    if args.replay_from and settings["inputs_sha256"] != live_receipt["inputs_sha256"]:
        raise ValueError("Replay inputs differ from the live run.")
    if receipt.exists():
        if json.loads(receipt.read_bytes()) != settings:
            raise ValueError("Run output belongs to a different candidate configuration.")
    else:
        receipt.write_bytes(encoded(settings) + b"\n")
    completed = read_rows(journal)
    if [row["id"] for row in completed] != [case["id"] for case in cases[:len(completed)]]:
        raise ValueError("Completed cases do not match the frozen run order.")
    if pending.exists():
        incomplete = json.loads(pending.read_bytes())["id"]
        if not completed or incomplete != completed[-1]["id"]:
            raise ValueError(f"Case {incomplete!r} started but its output did not commit. Preserve the interrupted run.")
        pending.unlink()
    os.environ.setdefault("SEC_USER_AGENT", "FRAG offline replay (local recorded SEC responses)")
    for index, case in enumerate(cases[len(completed):], start=len(completed)):
        case_id = case["id"]
        same_store = (output / "stores" / (case.get("warm_of") or case_id))
        if not case.get("warm_of") and same_store.exists():
            raise ValueError(f"Cold case {case_id!r} has a preexisting store.")
        replay = json.loads(gzip.decompress(model_tape(replay_root, case_id).read_bytes())) if args.replay_from else None
        with pending.open("xb") as handle:
            handle.write(encoded({"id": case_id}) + b"\n")
            handle.flush()
            os.fsync(handle.fileno())
        print(f"{case_id} started", flush=True)
        result, model_calls = run_case(case, output=output, assets=args.assets, resources=resources, replay=replay)
        if args.replay_from:
            fields = ("response", "http_status", "sec_requests", "sources_before", "sources_after")
            differences = [field for field in fields if stable_response(result[field]) != stable_response(baseline[index][field])]
            saved_citations = [{key: item[key] for key in ("href", "http_status", "text")} for item in baseline[index]["citations"]]
            actual_citations = [{key: item[key] for key in ("href", "http_status", "text")} for item in result["citations"]]
            if actual_citations != saved_citations:
                differences.append("citations")
            result["replay_differences"] = differences
        tape = gzip.compress(encoded(model_calls), mtime=0)
        model_tape(output, case_id).write_bytes(tape)
        result["model_tape_sha256"] = digest(tape)
        with journal.open("ab") as handle:
            handle.write(encoded(result) + b"\n")
            handle.flush()
            os.fsync(handle.fileno())
        pending.unlink()
        status = (result["response"] or {}).get("status")
        print(f"{case_id} HTTP {result['http_status']} {status} ({result['seconds']:.3f}s)", flush=True)
    print(f"{len(cases)} cases recorded in {journal}", flush=True)
    if args.replay_from:
        return int(any(row["replay_errors"] or row["replay_differences"] for row in read_rows(journal)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
