"""IR document endpoints used by the dashboard."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..conversion.sql.load_sql import build_load_sql
from ..conversion.sql.mapping import Suggestion
from ..database.models import IRArtifact
from ..intermediate.models.common import ReviewStatus
from ..intermediate.models.document import IRDocument
from ..repositories.ir_repository import IRRepository
from ..storage.artifact_store import LocalArtifactStore
from .deps import get_session, get_store, require_key

router = APIRouter(prefix="/api/documents", dependencies=[Depends(require_key)])


def get_repository(
    session: Annotated[Session, Depends(get_session)],
    store: Annotated[LocalArtifactStore, Depends(get_store)],
) -> IRRepository:
    return IRRepository(session, store)


Repository = Annotated[IRRepository, Depends(get_repository)]


def _latest(repository: IRRepository, ir_id: UUID) -> IRDocument:
    revision = repository.session.scalar(
        select(func.max(IRArtifact.revision)).where(IRArtifact.ir_id == ir_id)
    )
    if revision is None:
        raise HTTPException(404, "document not found")
    return repository.load(ir_id, revision)


@router.get("")
def list_documents(repository: Repository) -> list[dict]:
    """Newest 50 documents, each summarised at its latest revision."""
    rows = repository.session.execute(
        select(IRArtifact.ir_id)
        .group_by(IRArtifact.ir_id)
        .order_by(func.max(IRArtifact.stored_at).desc())
        .limit(50)
    )
    summaries = []
    for (ir_id,) in rows:
        document = _latest(repository, ir_id)
        summaries.append(
            {
                "ir_id": str(ir_id),
                "project": document.project_id,
                "revision": document.document_revision,
                "tables": len(document.tables),
                "pending_mappings": sum(
                    m.review_status is ReviewStatus.PENDING for m in document.mappings
                ),
                "manual_review": sum(c.requires_manual_review for c in document.conversions),
            }
        )
    return summaries


@router.get("/{ir_id}")
def get_document(ir_id: UUID, repository: Repository) -> dict:
    return _latest(repository, ir_id).model_dump(mode="json")


class Review(BaseModel):
    revision: int  # the revision the reviewer was looking at
    approved: list[str]


@router.post("/{ir_id}/review")
def review_mappings(ir_id: UUID, review: Review, repository: Repository) -> dict:
    """Save the decisions as a new revision and return dry-run load SQL."""
    document = _latest(repository, ir_id)
    if review.revision != document.document_revision:
        raise HTTPException(409, "document changed; reload it")
    unknown = set(review.approved) - {m.mapping_id for m in document.mappings}
    if unknown or not review.approved:
        raise HTTPException(422, "select at least one existing mapping")

    structures: dict[str, dict] = {document.source_system_id: {}, document.target_system_id: {}}
    for table in document.tables:
        structures[table.system_id][table.table_id] = {c.name: c.data_type for c in table.columns}
    try:
        sql = build_load_sql(
            [
                Suggestion(
                    m.source.table_id,
                    m.source.column,
                    m.target.table_id,
                    m.target.column,
                    m.confidence,
                )
                for m in document.mappings
                if m.mapping_id in review.approved
            ],
            structures[document.source_system_id],
            structures[document.target_system_id],
            {t.table_id: {k.referenced_table_id for k in t.foreign_keys} for t in document.tables},
        )
    except ValueError as problem:
        raise HTTPException(422, str(problem)) from problem

    mappings = tuple(
        m.model_copy(
            update={
                "review_status": ReviewStatus.APPROVED
                if m.mapping_id in review.approved
                else ReviewStatus.REJECTED
            }
        )
        for m in document.mappings
    )
    updated = IRDocument(
        **{
            **dict(document),
            "document_revision": document.document_revision + 1,
            "mappings": mappings,
        }
    )
    repository.save(updated)
    repository.session.commit()
    return {"revision": updated.document_revision, "sql": sql}
