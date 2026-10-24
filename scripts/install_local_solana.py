#!/usr/bin/env python3
"""Install the pinned official Linux validator entirely inside this checkout."""

import hashlib
import platform
import tarfile
import urllib.request
from pathlib import Path

VERSION = "v4.3.2"
ASSET = "solana-release-x86_64-unknown-linux-gnu.tar.bz2"
SHA256 = "5c9599d7fa397375df69d58e8d4f550ee45463dd6d1ecad9e5a1f053ce8e0933"


def main():
    if platform.system() != "Linux" or platform.machine() not in ("x86_64", "AMD64"):
        raise SystemExit(
            "This installer targets Linux x86_64; set SOLANA_TEST_VALIDATOR_BIN for another platform"
        )
    directory = Path(__file__).resolve().parents[1] / ".local/tools"
    directory.mkdir(parents=True, exist_ok=True)
    archive = directory / ASSET
    if not archive.exists():
        partial = archive.with_suffix(archive.suffix + ".part")
        urllib.request.urlretrieve(
            f"https://github.com/anza-xyz/agave/releases/download/{VERSION}/{ASSET}",
            partial,
        )
        partial.replace(archive)
    with archive.open("rb") as source:
        actual = hashlib.file_digest(source, "sha256").hexdigest()
    if actual != SHA256:
        raise SystemExit(
            "Agave archive checksum does not match the pinned official release"
        )
    with tarfile.open(archive, "r:bz2") as source:
        source.extractall(directory, filter="data")
    print(directory / "solana-release/bin/solana-test-validator")


if __name__ == "__main__":
    main()
