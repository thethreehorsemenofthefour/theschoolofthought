"""Lossless record batches in small ASCII Memo instructions.

Text is on chain (zlib + base64), not just a commitment to an off-chain object.
The batch hash authenticates the decompressed canonical JSON byte-for-byte.
"""

import base64
import hashlib
import json
import zlib

from .records import canonical

PREFIX = "MFA1"
MEMO_BYTES = 400
MAX_BATCH_BYTES = 64 * 1024


def encode_batch(records: list[dict]) -> tuple[str, list[str]]:
    raw = canonical(records)
    batch_id = hashlib.sha256(raw).hexdigest()
    encoded = base64.b64encode(zlib.compress(raw)).decode("ascii")
    # Fixed-width part numbers keep the chunk capacity independent of count.
    header_size = len(f"{PREFIX}:{batch_id}:00000000:00000000:")
    capacity = MEMO_BYTES - header_size
    parts = [encoded[i : i + capacity] for i in range(0, len(encoded), capacity)]
    return batch_id, [
        f"{PREFIX}:{batch_id}:{i:08x}:{len(parts):08x}:{part}"
        for i, part in enumerate(parts)
    ]


def decode_batch(memos: list[str], *, max_bytes: int = 8 * 1024 * 1024) -> list[dict]:
    chunks = {}
    batch_id = None
    count = None
    for memo in memos:
        marker, identity, index_text, count_text, chunk = memo.split(":", 4)
        index, size = int(index_text, 16), int(count_text, 16)
        if marker != PREFIX or len(identity) != 64 or not 0 <= index < size:
            raise ValueError("invalid memo header")
        if batch_id is not None and (identity != batch_id or size != count):
            raise ValueError("mixed batches")
        if index in chunks and chunks[index] != chunk:
            raise ValueError("conflicting memo chunk")
        batch_id, count = identity, size
        chunks[index] = chunk
    if not chunks or len(chunks) != count:
        raise ValueError("missing memo chunks")
    compressed = base64.b64decode(
        "".join(chunks[i] for i in range(count)), validate=True
    )
    inflater = zlib.decompressobj()
    try:
        raw = inflater.decompress(compressed, max_bytes + 1)
    except zlib.error as exc:
        raise ValueError("corrupt memo batch") from exc
    if len(raw) > max_bytes or not inflater.eof or inflater.unused_data:
        raise ValueError("invalid or oversized memo batch")
    if hashlib.sha256(raw).hexdigest() != batch_id:
        raise ValueError("batch content mismatch")
    records = json.loads(raw)
    if not isinstance(records, list):
        raise TypeError("batch must be an array")
    return records
