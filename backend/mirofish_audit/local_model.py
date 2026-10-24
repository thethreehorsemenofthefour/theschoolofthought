"""Managed CPU inference using pinned local llama.cpp and Qwen assets."""

import asyncio
import hashlib
import os
import subprocess
import time
from pathlib import Path

import httpx

from .lease import AuditLease
from .solana import PROJECT_ROOT

MANAGED_BASE_URL = "http://127.0.0.1:8081/v1"
MODEL_ALIAS = "local-qwen-1.5b-q4"
MODEL_SIZE = 1_117_320_736
MODEL_SHA256 = "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e"
POLL_SECONDS = 0.25
STARTUP_TIMEOUT = 90


def _http_client():
    return httpx.AsyncClient(timeout=2, trust_env=False)


def _owned_server(pid_path, binary, weight):
    try:
        pid = int(pid_path.read_text())
        arguments = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        return str(binary).encode() in arguments and str(weight).encode() in arguments
    except (OSError, ValueError):
        return False


def _cancelled(stop):
    if stop is not None and stop.is_set():
        raise asyncio.CancelledError


async def _pause(stop, deadline):
    _cancelled(stop)
    if time.monotonic() >= deadline:
        raise RuntimeError(
            "The local model did not become ready; inspect .local/model/server.log"
        )
    await asyncio.sleep(POLL_SECONDS)


def _checksum(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


async def ensure_local_model(settings, workspace=PROJECT_ROOT, stop=None):
    """Start/reuse only the managed endpoint; custom and hosted servers are untouched.

    Assets are installed explicitly with scripts/install_local_model.py. Starting
    inference never downloads anything. Four slots each have 16,384 context tokens.
    """
    if (
        settings.get("provider") != "local"
        or settings.get("llm_base_url", "").rstrip("/") != MANAGED_BASE_URL
    ):
        return None
    _cancelled(stop)
    workspace = Path(workspace).resolve()
    binary = (workspace / ".local/tools/llama.cpp/llama-b11856/llama-server").resolve()
    weight = (workspace / ".local/models/qwen2.5-1.5b-instruct-q4_k_m.gguf").resolve()
    directory = (workspace / ".local/model").resolve()
    if any(not path.is_relative_to(workspace) for path in (binary, weight, directory)):
        raise ValueError("Local model files must stay inside this repository")
    if (
        not binary.is_file()
        or not os.access(binary, os.X_OK)
        or not weight.is_file()
        or weight.stat().st_size != MODEL_SIZE
    ):
        raise RuntimeError(
            "Local model assets are missing; run python scripts/install_local_model.py"
        )
    directory.mkdir(parents=True, exist_ok=True)
    pid_path = directory / "server.pid"
    deadline = time.monotonic() + STARTUP_TIMEOUT
    lease = AuditLease(directory / "startup.lock")
    while True:
        _cancelled(stop)
        try:
            lease.acquire()
            break
        except RuntimeError:
            await _pause(stop, deadline)
    try:
        async with _http_client() as http:

            async def ready():
                try:
                    response = await http.get("http://127.0.0.1:8081/health")
                except (httpx.HTTPError, OSError):
                    return False
                if not _owned_server(pid_path, binary, weight):
                    raise RuntimeError(
                        "An unmanaged service is using local model port 8081"
                    )
                if response.status_code == 503:
                    return False
                if response.status_code != 200 or response.json().get("status") != "ok":
                    raise RuntimeError("The managed local model health check failed")
                models = await http.get(MANAGED_BASE_URL + "/models")
                if models.status_code != 200 or MODEL_ALIAS not in {
                    model.get("id") for model in models.json().get("data", [])
                }:
                    raise RuntimeError(
                        "The managed local server is not serving the configured model"
                    )
                return True

            process = None
            if not await ready() and not _owned_server(pid_path, binary, weight):
                if await asyncio.to_thread(_checksum, weight) != MODEL_SHA256:
                    raise RuntimeError(
                        "Local model checksum does not match the pinned official Qwen weights"
                    )
                _cancelled(stop)
                cache = workspace / ".local/cache/llama"
                temporary = workspace / ".local/tmp"
                cache.mkdir(parents=True, exist_ok=True)
                temporary.mkdir(parents=True, exist_ok=True)
                environment = {
                    key: value
                    for key, value in os.environ.items()
                    if not key.startswith("LLAMA_ARG_")
                }
                environment.update(
                    LLAMA_CACHE=str(cache),
                    TMPDIR=str(temporary),
                    XDG_CACHE_HOME=str(workspace / ".local/cache"),
                    HF_HUB_OFFLINE="1",
                )
                # Flags and JSON support: https://github.com/ggml-org/llama.cpp/blob/b11856/tools/server/README.md
                with (directory / "server.log").open("ab", buffering=0) as output:
                    process = await asyncio.to_thread(
                        subprocess.Popen,
                        [
                            str(binary),
                            "--model",
                            str(weight),
                            "--alias",
                            MODEL_ALIAS,
                            "--host",
                            "127.0.0.1",
                            "--port",
                            "8081",
                            "--parallel",
                            "4",
                            "--ctx-size",
                            "65536",
                            "--threads",
                            str(min(6, os.cpu_count() or 1)),
                            "--threads-batch",
                            str(min(8, os.cpu_count() or 1)),
                            "--gpu-layers",
                            "0",
                            "--offline",
                            "--fit",
                            "off",
                            "--no-context-shift",
                            "--reasoning",
                            "off",
                            "--cors-origins",
                            "localhost",
                            "--no-cors-credentials",
                            "--no-ui",
                        ],
                        cwd=workspace,
                        env=environment,
                        stdin=subprocess.DEVNULL,
                        stdout=output,
                        stderr=subprocess.STDOUT,
                        start_new_session=True,
                    )
                pid_path.write_text(f"{process.pid}\n")
            while not await ready():
                if process is not None and process.poll() is not None:
                    raise RuntimeError(
                        "The local model server stopped; inspect .local/model/server.log"
                    )
                await _pause(stop, deadline)
            _cancelled(stop)
            return {"managed": True, "model": MODEL_ALIAS, "base_url": MANAGED_BASE_URL}
    finally:
        lease.release()
