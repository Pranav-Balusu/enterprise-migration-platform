"""Write-once, content-addressed file storage for IR artifacts.

A file is named by the SHA-256 of its bytes, so identical content is stored
once and any later change to a file is detectable on read. This class never
overwrites; it cannot stop other processes with disk access from doing so.
"""

import hashlib
import os
import re
import tempfile
from pathlib import Path

_DIGEST = re.compile(r"[0-9a-f]{64}")


class ArtifactCorruptedError(RuntimeError):
    """The stored bytes no longer match the digest they are filed under."""


class LocalArtifactStore:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)

    def _path(self, digest: str) -> Path:
        # Validating the digest also blocks path traversal.
        if not _DIGEST.fullmatch(digest):
            raise ValueError("invalid SHA-256 digest")
        return self.root / digest[:2] / f"{digest}.json"

    def put(self, data: bytes) -> str:
        """Store ``data`` and return its digest. Safe to call repeatedly."""
        digest = hashlib.sha256(data).hexdigest()
        path = self._path(digest)
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, temp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(handle, "wb") as temp:
                temp.write(data)
                temp.flush()
                os.fsync(temp.fileno())
            try:
                # A hard link publishes the complete file atomically and fails if it exists.
                os.link(temp_name, path)
            except FileExistsError:
                self.get(digest)
        finally:
            os.unlink(temp_name)
        return digest

    def get(self, digest: str) -> bytes:
        data = self._path(digest).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ArtifactCorruptedError(f"artifact {digest} is corrupted")
        return data
