"""Talk to the pinned llama.cpp server on IPv4 loopback."""

from dataclasses import dataclass
import http.client
import json
import os
from typing import Any

HOST = "127.0.0.1"
PORT = 8087
TIMEOUT_SECONDS = 30
CONTEXT_SIZE = 4096
MODEL_ALIAS = "frag-qwen25-05b-q4km"
RUNTIME_FINGERPRINT = "b6500-a7a98e0f"
MODEL_SETTINGS = {
    "runtime": f"llama.cpp {RUNTIME_FINGERPRINT}",
    "weights": "Qwen/Qwen2.5-0.5B-Instruct-GGUF",
    "revision": "9217f5db79a29953eb74d5343926648285ec7e67",
    "quantization": "Q4_K_M",
    "context_size": CONTEXT_SIZE,
    "threads": 4,
    "gpu_layers": 0,
    "parallel": 1,
    "offline": True,
    "timeout_seconds": TIMEOUT_SECONDS,
}


class ModelUnavailable(Exception):
    pass


class InvalidModelResponse(Exception):
    pass


def question_model_alias() -> str:
    return os.environ.get("FRAG_QUESTION_MODEL_ALIAS", "").strip() or MODEL_ALIAS


def propose_question(payload: dict[str, Any]) -> str:
    """Send question interpretation to the configured local model endpoint."""
    return propose_lookup(payload, expected_model=payload["model"], port=_question_model_port())


def _question_model_port() -> int:
    try:
        port = int(os.environ.get("FRAG_QUESTION_MODEL_PORT", str(PORT)))
    except ValueError as exc:
        raise ModelUnavailable from exc
    if not 1 <= port <= 65535:
        raise ModelUnavailable
    return port


@dataclass(frozen=True)
class PromptBudget:
    prompt_tokens: int
    output_tokens: int
    context_tokens: int

    @property
    def fits(self) -> bool:
        return self.prompt_tokens + self.output_tokens <= self.context_tokens


class RecognitionReviewer:
    def __call__(self, _stage: str, payload: dict[str, Any]) -> str:
        return propose_question(payload | {"model": question_model_alias()})

    def prompt_budget(self, payload: dict[str, Any]) -> PromptBudget:
        """Measure the request exactly as the running chat server formats it."""
        port = _question_model_port()
        request = payload | {"model": question_model_alias()}
        try:
            props = _request_json("/props", port=port)
            context = props["default_generation_settings"]["n_ctx"]
            if props["build_info"] != RUNTIME_FINGERPRINT or type(context) is not int or context <= 0:
                raise ValueError
            prompt = _request_json("/apply-template", request, port=port)["prompt"]
            if not isinstance(prompt, str) or not prompt:
                raise ValueError
            tokens = _request_json("/tokenize", {
                "content": prompt, "add_special": True, "parse_special": True,
            }, port=port)["tokens"]
            if not isinstance(tokens, list) or not tokens or any(type(token) is not int for token in tokens):
                raise ValueError
        except (KeyError, TypeError, ValueError, InvalidModelResponse) as error:
            raise ModelUnavailable("The reviewer did not provide a usable token budget.") from error
        return PromptBudget(len(tokens), payload["max_tokens"], context)


review_recognition = RecognitionReviewer()


def propose_lookup(
    payload: dict[str, Any], *, expected_model: str | None = None, port: int | None = None,
) -> str:
    decoded = _request_json("/v1/chat/completions", payload, port=port, response_limit=64 * 1024)
    try:
        if (decoded["model"] != (expected_model or MODEL_ALIAS)
                or decoded["system_fingerprint"] != RUNTIME_FINGERPRINT):
            raise ModelUnavailable
        choice = decoded["choices"][0]
        proposal = choice["message"]["content"]
        if not isinstance(proposal, str):
            raise ValueError
        return proposal
    except (KeyError, IndexError, TypeError, ValueError, RecursionError) as error:
        raise InvalidModelResponse from error


def _request_json(
    path: str, payload: dict[str, Any] | None = None, *, port: int | None = None,
    response_limit: int = 8 * 1024 * 1024,
) -> dict[str, Any]:
    connection = http.client.HTTPConnection(HOST, PORT if port is None else port, timeout=TIMEOUT_SECONDS)
    try:
        if payload is None:
            connection.request("GET", path)
        else:
            connection.request("POST", path, json.dumps(payload), {"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise ModelUnavailable
        body = response.read(response_limit + 1)
    except TimeoutError:
        raise
    except (OSError, http.client.HTTPException) as error:
        raise ModelUnavailable from error
    finally:
        connection.close()

    try:
        if len(body) > response_limit:
            raise ValueError
        decoded = json.loads(body)
        if not isinstance(decoded, dict):
            raise ValueError
        return decoded
    except (ValueError, RecursionError) as error:
        raise InvalidModelResponse from error
