import pytest

from backend.app.intermediate.canonical import canonical_bytes, sha256_hex, strict_loads
from backend.app.intermediate.versioning import UnsupportedVersionError, upgrade


def test_key_order_does_not_change_bytes():
    assert canonical_bytes({"b": 1, "a": 2}) == canonical_bytes({"a": 2, "b": 1})


def test_changed_value_changes_digest():
    assert sha256_hex({"a": 1}) != sha256_hex({"a": 2})


def test_nan_is_rejected():
    with pytest.raises(ValueError):
        canonical_bytes({"a": float("nan")})


def test_duplicate_keys_are_rejected():
    with pytest.raises(ValueError):
        strict_loads('{"a": 1, "a": 2}')


def test_upgrade_applies_steps_without_mutating_input():
    old = {"schema_version": "0.1", "title": "x"}
    steps = {"0.1": ("0.2", lambda c: {**c, "added": True})}
    assert upgrade(old, "0.2", steps) == {"schema_version": "0.2", "title": "x", "added": True}
    assert old == {"schema_version": "0.1", "title": "x"}


def test_unknown_version_is_rejected():
    with pytest.raises(UnsupportedVersionError):
        upgrade({"schema_version": "9.9"})
