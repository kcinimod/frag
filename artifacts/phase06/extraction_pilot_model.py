"""Run the two pinned maintenance checkpoints locally with the same llama.cpp settings."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import file_digest
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import socket
import subprocess
from threading import Event, Thread
from time import perf_counter
from typing import Any

from frag.filing_repair_model import RUNTIME, RUNTIME_SHA256, VULKAN_SHA256, _wait_ready
from revenue_extraction_fresh_replay import block_sockets

Record = dict[str, Any]
PINS = {
    "qwen3": (
        "Qwen/Qwen3-14B-GGUF", "530227a7d994db8eca5ab5ced2fb692b614357fd",
        Path("build/repair-model-prototype/Qwen3-14B-Q4_K_M.gguf"),
        "500a8806e85ee9c83f3ae08420295592451379b4f8cf2d0f41c15dffeb6b81f0",
    ),
    "coder": (
        "Qwen/Qwen2.5-Coder-14B-Instruct-GGUF", "d0a692ef765eefbf2fabb130b3cb2e8917e3d225",
        Path("build/issue86-qwen2.5-coder-14b-instruct-q4_k_m.gguf"),
        "c1e659736d89ac1065fb495330fb824d94001974a4bfa78e7270e43476a8d940",
    ),
}
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def local_sockets(event: str, args: tuple[Any, ...]) -> None:
    if event == "socket.__new__":
        return
    if event in {"socket.connect", "socket.bind"} and args[1][0] == "127.0.0.1":
        return
    if event == "socket.getaddrinfo" and args[0] == "127.0.0.1":
        return
    block_sockets(event, args)


def gpu_memory() -> int:
    measured = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        text=True, timeout=5, creationflags=FLAGS,
    )
    return int(measured.splitlines()[0])


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


@dataclass
class LocalCheckpoint:
    port: int
    record: Record

    def generate(self, system: str, evidence: str, *, budget: int, grammar: str | None = None) -> Record:
        payload = {
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": evidence}],
            "temperature": 0, "seed": 42, "max_tokens": budget, "cache_prompt": False,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        if grammar:
            payload["grammar"] = grammar
        started = perf_counter()
        connection = HTTPConnection("127.0.0.1", self.port, timeout=180)
        try:
            connection.request("POST", "/v1/chat/completions", json.dumps(payload),
                               {"Content-Type": "application/json"})
            response = connection.getresponse()
            result = json.loads(response.read())
            if response.status != 200:
                raise RuntimeError(f"llama.cpp returned HTTP {response.status}: {result}")
        finally:
            connection.close()
        choice = result["choices"][0]
        return {"request": payload, "proposal": choice["message"]["content"],
                "finish_reason": choice["finish_reason"], "usage": result["usage"],
                "generation_seconds": round(perf_counter() - started, 3)}


@contextmanager
def checkpoint(label: str, log_path: Path) -> Iterator[LocalCheckpoint]:
    repo, revision, weights, expected = PINS[label]
    runtime = RUNTIME.resolve()
    files = [runtime, *sorted(runtime.parent.glob("*.dll")), weights]
    hashes = {path.name: sha(path) for path in files}
    for path, pin in ((runtime, RUNTIME_SHA256), (runtime.with_name("ggml-vulkan.dll"), VULKAN_SHA256),
                      (weights, expected)):
        if hashes.get(path.name) != pin:
            raise ValueError(f"The pinned local file differs: {path}")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    options = ["--offline", "--host", "127.0.0.1", "--device", "Vulkan1", "-ngl", "28",
               "-c", "8192", "-np", "1", "--jinja", "--reasoning-format", "deepseek",
               "--reasoning-budget", "0", "--threads", "4", "--threads-batch", "4"]
    environment = {key: value for key, value in os.environ.items()
                   if not key.upper().startswith(("LLAMA_", "GGML_"))}
    memory = {"device_baseline_mib": gpu_memory(), "device_peak_sampled_mib": 0,
              "process_peak_working_set_mib": 0}
    stop = Event()
    with log_path.open("xb") as log:
        start = perf_counter()
        process = subprocess.Popen(
            [str(runtime), "--model", str(weights.resolve()), "--port", str(port), *options],
            cwd=runtime.parent, env=environment, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
            creationflags=FLAGS,
        )

        def sample() -> None:
            query = f"(Get-Process -Id {process.pid} -ErrorAction Stop).PeakWorkingSet64"
            while not stop.is_set():
                try:
                    memory["device_peak_sampled_mib"] = max(memory["device_peak_sampled_mib"], gpu_memory())
                    working_set = subprocess.check_output(
                        ["powershell.exe", "-NoProfile", "-Command", query],
                        text=True, stderr=subprocess.DEVNULL, timeout=5, creationflags=FLAGS,
                    )
                    memory["process_peak_working_set_mib"] = max(
                        memory["process_peak_working_set_mib"], round(int(working_set) / 2**20),
                    )
                except (OSError, ValueError, subprocess.SubprocessError):
                    pass
                stop.wait(0.5)

        monitor = Thread(target=sample, daemon=True)
        monitor.start()
        try:
            _wait_ready(process, port)
            yield LocalCheckpoint(port, {
                "repository": repo, "revision": revision, "weights": weights.name, "quantization": "Q4_K_M",
                "backend": "llama.cpp b6500 Vulkan and CPU", "file_sha256": hashes, "options": options,
                "startup_seconds": round(perf_counter() - start, 3), "memory": memory,
            })
        finally:
            stop.set()
            monitor.join()
            process.terminate()
            process.wait(timeout=15)
