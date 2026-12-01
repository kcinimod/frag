"""Launch the pinned Windows Qwen3 pilot only when a repair needs inference."""

from hashlib import file_digest
from http.client import HTTPConnection, HTTPException
import os
from pathlib import Path
import subprocess
from time import monotonic, perf_counter, sleep
from typing import Any
from uuid import uuid4

from frag.filing_repair import EXAMPLE_SYSTEM_PROMPT, RepairModelUnavailable, SYSTEM_PROMPT
from frag.local_model import InvalidModelResponse, ModelUnavailable, RUNTIME_FINGERPRINT, propose_lookup

RUNTIME = Path("build/llama-b6500-vulkan/llama-server.exe")
WEIGHTS = Path(".frag-model/challengers/Qwen3-4B-Instruct-2507-Q4_K_M.gguf")
WEIGHTS_SHA256 = "3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597"
RUNTIME_SHA256 = "62e6a5fec588ff3ea6d26a507db4373e56c850db19b39239bd30f5e7d87751cd"
VULKAN_SHA256 = "6bc9d8ab3e6b9c6366b993db59834e18254cda9ed1b99fa9e002747ba899cf82"
DEVICE = "Vulkan1"
GENERATION = {"max_tokens": 256, "temperature": 0, "seed": 0, "cache_prompt": False}
GRAMMAR = r'''
root ::= "null" | "{" ws "\"table\"" sep n "," ws "\"heading\"" sep n "," ws "\"row\"" sep n "," ws "\"annual\"" sep "\"a-" cell "," ws "\"periods\"" sep "[" ws period ("," ws period)+ ws "]" ws "}"
period ::= "[" ws "\"d-" cell "," ws "\"v-" cell ws "]"
cell ::= "r" n "c" n "\""
sep ::= ws ":" ws
n ::= [1-9] [0-9]{0,3}
ws ::= [ \n\t]*
'''.strip()
EXAMPLE_GRAMMAR = r'''
root ::= "null" | "{" ws "\"table\"" sep n "," ws "\"row\"" sep n "," ws "\"cells\"" sep "[" ws "]" ws "}"
sep ::= ws ":" ws
n ::= [1-9] [0-9]{0,3}
ws ::= [ \n\t]*
'''.strip()


def _check_digest(path: Path, expected: str) -> None:
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != expected:
            raise RepairModelUnavailable(f"The cached {path.name} differs from the pinned pilot file.")


def _wait_ready(process: subprocess.Popen[bytes], port: int) -> None:
    deadline = monotonic() + 60
    while process.poll() is None and monotonic() < deadline:
        connection = HTTPConnection("127.0.0.1", port, timeout=1)
        try:
            connection.request("GET", "/health")
            response = connection.getresponse()
            if response.status == 200:
                return
        except (OSError, HTTPException):
            pass
        finally:
            connection.close()
        sleep(0.2)
    raise RepairModelUnavailable("The pinned llama.cpp Vulkan server did not become ready.")


def propose_filing_locators(
    evidence: str, *, runtime: Path, weights: Path, port: int, reviewed_examples: bool = False,
) -> tuple[str, dict[str, Any]]:
    runtime, weights = runtime.resolve(), weights.resolve()
    alias = f"frag-filing-repair-{uuid4().hex}"
    options = ["--offline", "--host", "127.0.0.1", "--port", str(port), "--threads", "4",
               "--threads-batch", "4", "--n-gpu-layers", "99", "--device", DEVICE,
               "--ctx-size", "8192", "--parallel", "1"]
    environment = {key: value for key, value in os.environ.items()
                   if not key.upper().startswith(("LLAMA_", "GGML_"))}
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    system_prompt, grammar = (EXAMPLE_SYSTEM_PROMPT, EXAMPLE_GRAMMAR) if reviewed_examples else (SYSTEM_PROMPT, GRAMMAR)
    try:
        _check_digest(runtime, RUNTIME_SHA256)
        _check_digest(runtime.with_name("ggml-vulkan.dll"), VULKAN_SHA256)
        _check_digest(weights, WEIGHTS_SHA256)
        devices = subprocess.run(
            [str(runtime), "--list-devices"], cwd=runtime.parent, env=environment,
            capture_output=True, encoding="utf-8", errors="replace", check=True,
            timeout=15, creationflags=flags,
        ).stdout.splitlines()
        gpu = next((line.strip() for line in devices if line.strip().startswith(f"{DEVICE}:")
                    and "RTX 5060" in line), None)
        if gpu is None:
            raise RepairModelUnavailable("Vulkan1 did not identify the RTX 5060.")
        gpu = gpu.partition(" (")[0]
        started = perf_counter()
        process = subprocess.Popen(
            [str(runtime), "--model", str(weights), "--alias", alias, *options],
            cwd=runtime.parent, env=environment, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags,
        )
        try:
            _wait_ready(process, port)
            startup_ms = round((perf_counter() - started) * 1000, 3)
            requested = perf_counter()
            proposal = propose_lookup(
                {"model": alias, "messages": [{"role": "system", "content": system_prompt},
                                               {"role": "user", "content": evidence}],
                 "grammar": grammar, **GENERATION},
                expected_model=alias, port=port,
            )
            generation_ms = round((perf_counter() - requested) * 1000, 3)
        finally:
            process.kill()
            process.wait(timeout=5)
    except (OSError, subprocess.SubprocessError, ModelUnavailable, InvalidModelResponse) as exc:
        detail = str(exc) or type(exc).__name__
        raise RepairModelUnavailable(f"The local repair model is unavailable ({detail}).") from exc
    return proposal, {
        "model": "Qwen3-4B-Instruct-2507", "revision": "2507", "weights": weights.name,
        "weights_sha256": WEIGHTS_SHA256, "runtime": f"llama.cpp {RUNTIME_FINGERPRINT}",
        "runtime_sha256": RUNTIME_SHA256, "vulkan_sha256": VULKAN_SHA256, "device": gpu,
        "runtime_options": options, "generation": {**GENERATION, "grammar": grammar},
        "system_prompt": system_prompt, "startup_ms": startup_ms, "generation_ms": generation_ms,
    }
