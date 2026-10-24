#!/usr/bin/env python3
"""Install official, checksum-pinned CPU inference assets inside this checkout."""

import hashlib
import json
import platform
import tarfile
import urllib.request
from pathlib import Path

RUNTIME_VERSION = "b11856"
RUNTIME_ASSET = "llama-b11856-bin-ubuntu-x64.tar.gz"
RUNTIME_SHA256 = "71b660dd4a90c13db899acdef59862226f7ec8d27907b7c107febc99904c00be"
MODEL_REVISION = "91cad51170dc346986eccefdc2dd33a9da36ead9"
MODEL_FILE = "qwen2.5-1.5b-instruct-q4_k_m.gguf"
MODEL_SHA256 = "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e"


def verified_download(url, path, expected):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        partial = path.with_suffix(path.suffix + ".part")
        print(f"Downloading {path.name}", flush=True)
        urllib.request.urlretrieve(url, partial)
        partial.replace(path)
    with path.open("rb") as source:
        actual = hashlib.file_digest(source, "sha256").hexdigest()
    if actual != expected:
        raise SystemExit(
            f"Checksum mismatch for {path.name}; no unverified assets will be used"
        )


def main():
    if platform.system() != "Linux" or platform.machine() not in ("x86_64", "AMD64"):
        raise SystemExit("The pinned CPU runtime targets Linux x86_64")
    root = Path(__file__).resolve().parents[1]
    archive = root / ".local/downloads" / RUNTIME_ASSET
    runtime = root / ".local/tools/llama.cpp"
    model = root / ".local/models" / MODEL_FILE
    runtime_url = f"https://github.com/ggml-org/llama.cpp/releases/download/{RUNTIME_VERSION}/{RUNTIME_ASSET}"
    model_url = f"https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/{MODEL_REVISION}/{MODEL_FILE}"
    verified_download(runtime_url, archive, RUNTIME_SHA256)
    runtime.mkdir(parents=True, exist_ok=True)
    if not (runtime / f"llama-{RUNTIME_VERSION}/llama-server").exists():
        with tarfile.open(archive) as source:
            source.extractall(runtime, filter="data")
    verified_download(model_url, model, MODEL_SHA256)
    license_path = root / ".local/models/QWEN_APACHE_LICENSE"
    if not license_path.exists():
        urllib.request.urlretrieve(
            f"https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/{MODEL_REVISION}/LICENSE",
            license_path,
        )
    (runtime / "source.json").write_text(
        json.dumps(
            {
                "repository": "ggml-org/llama.cpp",
                "version": RUNTIME_VERSION,
                "asset": RUNTIME_ASSET,
                "url": runtime_url,
                "sha256": RUNTIME_SHA256,
                "license": "MIT",
            },
            indent=2,
        )
        + "\n"
    )
    print(f"Verified local inference assets: {model}")


if __name__ == "__main__":
    main()
