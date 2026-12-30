"""One saved workspace per organisation or system: schemas, views, procedures, mappings.

Entered once and reused for every query. This is stored metadata, not model training.
"""

import json
import os
import re
from pathlib import Path

_NAME = re.compile(r"[a-z0-9_-]{1,50}")


class WorkspaceStore:
    def __init__(self, root: Path | str = "var/workspaces") -> None:
        self.root = Path(root)

    def _path(self, name: str) -> Path:
        if not _NAME.fullmatch(name):
            raise ValueError("use 1-50 lowercase letters, digits, - or _")
        return self.root / f"{name}.json"

    def save(self, name: str, data: dict) -> None:
        path = self._path(name)
        self.root.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(temp, path)  # never leaves a half-written workspace

    def load(self, name: str) -> dict:
        path = self._path(name)
        if not path.exists():
            raise LookupError(f"workspace {name!r} not found")
        return json.loads(path.read_text(encoding="utf-8"))

    def names(self) -> list[str]:
        return sorted(p.stem for p in self.root.glob("*.json"))
