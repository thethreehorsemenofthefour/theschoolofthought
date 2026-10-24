"""Binary Merkle trees over event ids, anchored as one small Memo per batch.

Leaves and inner nodes use different prefixes (as in RFC 6962), so a leaf can
never be passed off as an inner node. An odd node at the end of a level is
promoted unchanged instead of being duplicated.
"""

import hashlib

PREFIX = "GOT1"


def _leaf(event_id: str) -> bytes:
    return hashlib.sha256(b"\x00" + bytes.fromhex(event_id)).digest()


def _node(left: bytes, right: bytes) -> bytes:
    return hashlib.sha256(b"\x01" + left + right).digest()


def levels(event_ids: list[str]) -> list[list[bytes]]:
    """Every level of the tree, leaves first and the root last."""
    if not event_ids:
        raise ValueError("A Merkle tree needs at least one event")
    level = [_leaf(event_id) for event_id in event_ids]
    tree = [level]
    while len(level) > 1:
        level = [_node(level[i], level[i + 1]) if i + 1 < len(level) else level[i]
                 for i in range(0, len(level), 2)]
        tree.append(level)
    return tree


def root(event_ids: list[str]) -> str:
    return levels(event_ids)[-1][0].hex()


def proof(event_ids: list[str], index: int) -> list[dict]:
    """Sibling hashes from the leaf at ``index`` up to the root."""
    if not 0 <= index < len(event_ids):
        raise IndexError("event is not in this tree")
    steps = []
    for level in levels(event_ids)[:-1]:
        sibling = index ^ 1
        if sibling < len(level):
            steps.append({"side": "left" if sibling < index else "right",
                          "hash": level[sibling].hex()})
        index //= 2
    return steps


def verify(event_id: str, steps: list[dict], expected_root: str) -> bool:
    current = _leaf(event_id)
    for step in steps:
        sibling = bytes.fromhex(step["hash"])
        current = _node(sibling, current) if step["side"] == "left" else _node(current, sibling)
    return current.hex() == expected_root


def tree_hex(event_ids: list[str]) -> list[list[str]]:
    """The whole tree as hex strings, for display."""
    return [[node.hex() for node in level] for level in levels(event_ids)]


def memo(root_hex: str, count: int, first_sequence: int, last_sequence: int) -> str:
    return f"{PREFIX}:{root_hex}:{count:08x}:{first_sequence:08x}:{last_sequence:08x}"


def parse_memo(text: str) -> dict:
    marker, root_hex, count, first, last = text.split(":")
    if marker != PREFIX or len(root_hex) != 64:
        raise ValueError("not a Merkle anchor memo")
    return {"root": root_hex, "count": int(count, 16),
            "first_sequence": int(first, 16), "last_sequence": int(last, 16)}
