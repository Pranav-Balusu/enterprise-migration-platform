"""Write and read IR artifacts: {"content": ..., "integrity": ...}.

The digest sits outside the content it covers. It detects corruption and
accidental edits; it is not a signature, so it cannot stop someone who can
rewrite both parts.
"""

from typing import Any

from ..canonical import canonical_bytes, sha256_hex, strict_loads
from ..models.document import IRDocument
from ..versioning import upgrade


class IntegrityError(ValueError):
    """The artifact is malformed or its content does not match its digest."""


def serialize(document: IRDocument) -> bytes:
    content = document.model_dump(mode="json")
    integrity = {"algorithm": "sha-256", "digest": sha256_hex(content)}
    return canonical_bytes({"content": content, "integrity": integrity})


def deserialize(raw: bytes) -> IRDocument:
    """Verify the stored digest, then upgrade, then validate."""
    envelope = strict_loads(raw)
    try:
        content = envelope["content"]
        integrity = envelope["integrity"]
        algorithm, digest = integrity["algorithm"], integrity["digest"]
    except (KeyError, TypeError) as exc:
        raise IntegrityError("artifact envelope is incomplete") from exc
    if not isinstance(content, dict) or algorithm != "sha-256":
        raise IntegrityError("unsupported artifact envelope")
    if sha256_hex(content) != digest:
        raise IntegrityError("content does not match its digest")
    # JSON mode lets strict models accept UUIDs, dates, enums and arrays from text.
    return IRDocument.model_validate_json(canonical_bytes(upgrade(content)))


def json_schema() -> dict[str, Any]:
    return IRDocument.model_json_schema()
