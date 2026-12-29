"""Deterministic JSON encoding and hashing (standard library only).

The same content must always produce the same bytes, otherwise a SHA-256
digest cannot be used to check an artifact.
"""

import hashlib
import json
from typing import Any


def canonical_bytes(data: Any) -> bytes:
    """Encode JSON-compatible data with sorted keys and no extra whitespace."""
    return json.dumps(
        data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def sha256_hex(data: Any) -> str:
    """Return the SHA-256 digest of the canonical encoding."""
    return hashlib.sha256(canonical_bytes(data)).hexdigest()


def _reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key in JSON object")
    return result


def strict_loads(raw: bytes | str) -> Any:
    """Parse JSON, refusing duplicate keys (the default parser keeps the last one)."""
    return json.loads(raw, object_pairs_hook=_reject_duplicates)
