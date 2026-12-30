import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.app.api.deps import get_session, get_store
from backend.app.database.models import Base
from backend.app.main import app
from backend.app.storage.artifact_store import LocalArtifactStore

KEY = "test-key-0123456789"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_API_KEY", KEY)
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)

    def session():
        with Session(engine) as current:
            yield current

    app.dependency_overrides[get_session] = session
    app.dependency_overrides[get_store] = lambda: LocalArtifactStore(tmp_path)
    yield TestClient(app)
    app.dependency_overrides.clear()
    engine.dispose()


def test_key_is_required(client):
    assert client.get("/api/documents").status_code == 401
    assert client.get("/api/documents", headers={"X-API-Key": "wrong"}).status_code == 401


def test_empty_list_with_key(client):
    response = client.get("/api/documents", headers={"X-API-Key": KEY})
    assert response.status_code == 200
    assert response.json() == []


def test_dashboard_has_security_policy(client):
    response = client.get("/dashboard")
    assert response.status_code == 200
    assert response.headers["content-security-policy"] == "default-src 'self'"
