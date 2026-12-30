"""Request dependencies: access key, database session and artifact store."""

import os
import secrets
from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import Header, HTTPException
from sqlalchemy.orm import Session

from ..database.session import session_factory
from ..storage.artifact_store import LocalArtifactStore

_cached_factory = lru_cache(maxsize=1)(session_factory)


def require_key(x_api_key: Annotated[str, Header()] = "") -> None:
    """One shared key. Fails closed when the server has no usable key."""
    expected = os.environ.get("APP_API_KEY", "")
    if len(expected) < 16:
        raise HTTPException(503, "APP_API_KEY is not set (at least 16 characters)")
    if not secrets.compare_digest(x_api_key.encode(), expected.encode()):
        raise HTTPException(401, "invalid access key")


def get_session() -> Iterator[Session]:
    with _cached_factory()() as session:
        yield session


def get_store() -> LocalArtifactStore:
    return LocalArtifactStore("var/artifacts")
