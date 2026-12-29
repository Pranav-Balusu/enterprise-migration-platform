"""IR schema versions and the explicit upgrade steps between them."""

from collections.abc import Callable, Mapping
from typing import Any

CURRENT_VERSION = "1.0"

# Maps an old version to (next version, upgrade function). Empty while 1.0 is the only one.
Migrations = Mapping[str, tuple[str, Callable[[dict[str, Any]], dict[str, Any]]]]
MIGRATIONS: Migrations = {}


class UnsupportedVersionError(ValueError):
    """Raised when a document cannot be upgraded to the requested version."""


def upgrade(
    content: dict[str, Any],
    target: str = CURRENT_VERSION,
    migrations: Migrations = MIGRATIONS,
) -> dict[str, Any]:
    """Apply upgrade steps one at a time until the content reaches ``target``."""
    result = dict(content)
    seen: set[str] = set()
    while result.get("schema_version") != target:
        version = result.get("schema_version")
        if not isinstance(version, str) or version in seen or version not in migrations:
            raise UnsupportedVersionError(f"cannot upgrade schema version {version!r}")
        seen.add(version)
        next_version, step = migrations[version]
        result = {**step(dict(result)), "schema_version": next_version}
    return result
