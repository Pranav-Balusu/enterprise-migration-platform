"""The IR document: the contract between extraction, conversion and validation."""

from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from ..validators.references import find_reference_errors
from .common import Identifier, IRModel
from .logic import Conversion, Expression, Mapping, ValidationResult
from .schema import Relationship, Table
from .system import SystemRef


class SourceArtifact(IRModel):
    artifact_id: Identifier
    uri: Identifier
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class Provenance(IRModel):
    extractor_name: Identifier
    extractor_version: Identifier
    extracted_at: AwareDatetime
    source_artifacts: tuple[SourceArtifact, ...] = ()


class IRDocument(IRModel):
    """One immutable snapshot. Job status lives in the metadata database, not here."""

    ir_id: UUID
    schema_version: Literal["1.0"] = "1.0"
    document_revision: int = Field(default=1, ge=1)
    project_id: Identifier
    created_at: AwareDatetime
    source_system_id: Identifier
    target_system_id: Identifier
    systems: tuple[SystemRef, ...]
    provenance: Provenance
    tables: tuple[Table, ...] = ()
    relationships: tuple[Relationship, ...] = ()
    expressions: tuple[Expression, ...] = ()
    conversions: tuple[Conversion, ...] = ()
    mappings: tuple[Mapping, ...] = ()
    validation_results: tuple[ValidationResult, ...] = ()

    @model_validator(mode="after")
    def check_references(self) -> "IRDocument":
        errors = find_reference_errors(self)
        if errors:
            raise ValueError("; ".join(errors))
        return self
