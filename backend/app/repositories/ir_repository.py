"""Save and load IR revisions. The caller owns the database transaction.

The file is written before the row is committed, so a rollback can leave an
unreferenced file, but never a row that points to a missing file.
"""

from uuid import UUID

from sqlalchemy.orm import Session

from ..database.models import IRArtifact, Project
from ..intermediate.models.document import IRDocument
from ..intermediate.serializers.json_serializer import deserialize, serialize
from ..storage.artifact_store import LocalArtifactStore


class RevisionConflictError(ValueError):
    """This revision already exists with different content."""


class IRRepository:
    def __init__(self, session: Session, store: LocalArtifactStore) -> None:
        self.session = session
        self.store = store

    def save(self, document: IRDocument) -> IRArtifact:
        digest = self.store.put(serialize(document))
        key = (document.ir_id, document.document_revision)
        existing = self.session.get(IRArtifact, key)
        if existing:
            if existing.artifact_sha256 != digest:
                raise RevisionConflictError("revision exists; increase document_revision")
            return existing

        if not self.session.get(Project, document.project_id):
            self.session.add(Project(project_id=document.project_id))
            self.session.flush()

        record = IRArtifact(
            ir_id=document.ir_id,
            revision=document.document_revision,
            project_id=document.project_id,
            schema_version=document.schema_version,
            artifact_sha256=digest,
        )
        self.session.add(record)
        self.session.flush()
        return record

    def load(self, ir_id: UUID, revision: int) -> IRDocument:
        record = self.session.get(IRArtifact, (ir_id, revision))
        if record is None:
            raise LookupError(f"no IR artifact {ir_id} revision {revision}")
        return deserialize(self.store.get(record.artifact_sha256))
