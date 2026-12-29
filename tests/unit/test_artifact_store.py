import pytest

from backend.app.storage.artifact_store import ArtifactCorruptedError, LocalArtifactStore


def test_put_is_idempotent_and_readable(tmp_path):
    store = LocalArtifactStore(tmp_path)
    digest = store.put(b"data")
    assert store.put(b"data") == digest
    assert store.get(digest) == b"data"
    assert len([p for p in tmp_path.rglob("*") if p.is_file()]) == 1


def test_modified_file_is_detected(tmp_path):
    store = LocalArtifactStore(tmp_path)
    digest = store.put(b"data")
    next(tmp_path.rglob("*.json")).write_bytes(b"changed")
    with pytest.raises(ArtifactCorruptedError):
        store.get(digest)


def test_path_traversal_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        LocalArtifactStore(tmp_path).get("../../secret")
