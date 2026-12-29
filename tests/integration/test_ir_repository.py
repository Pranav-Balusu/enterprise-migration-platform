"""Repository behaviour on in-memory SQLite. PostgreSQL is checked with Alembic."""

from datetime import UTC, datetime
from uuid import UUID

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.database.models import Base
from backend.app.intermediate.models.document import IRDocument, Provenance
from backend.app.intermediate.models.system import Environment, SystemRef, SystemType
from backend.app.repositories.ir_repository import IRRepository, RevisionConflictError
from backend.app.storage.artifact_store import LocalArtifactStore

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def document(project_id: str = "demo") -> IRDocument:
    systems = tuple(
        SystemRef(
            system_id=name,
            system_type=SystemType.POSTGRESQL,
            name=name,
            environment=Environment.TEST,
        )
        for name in ("erp", "odw")
    )
    return IRDocument(
        ir_id=UUID(int=1),
        project_id=project_id,
        created_at=NOW,
        source_system_id="erp",
        target_system_id="odw",
        systems=systems,
        provenance=Provenance(extractor_name="test", extractor_version="1", extracted_at=NOW),
    )


@pytest.fixture
def repository(tmp_path):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield IRRepository(session, LocalArtifactStore(tmp_path))
    engine.dispose()


def test_save_then_load(repository):
    original = document()
    repository.save(original)
    assert repository.load(original.ir_id, 1) == original


def test_same_revision_cannot_change(repository):
    repository.save(document())
    repository.save(document())  # identical content is accepted
    with pytest.raises(RevisionConflictError):
        repository.save(document(project_id="other"))


def test_missing_artifact(repository):
    with pytest.raises(LookupError):
        repository.load(UUID(int=2), 1)
