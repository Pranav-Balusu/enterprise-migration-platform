import json
from datetime import UTC, datetime
from uuid import UUID

import pytest
from pydantic import ValidationError

from backend.app.intermediate.models.document import IRDocument, Provenance
from backend.app.intermediate.models.logic import (
    Conversion,
    ConversionStatus,
    Expression,
    Language,
    Mapping,
    Origin,
)
from backend.app.intermediate.models.schema import Column, ColumnRef, Table
from backend.app.intermediate.models.system import Environment, SystemRef, SystemType
from backend.app.intermediate.serializers.json_serializer import (
    IntegrityError,
    deserialize,
    json_schema,
    serialize,
)

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def system(system_id: str, **extra) -> SystemRef:
    return SystemRef(
        system_id=system_id,
        system_type=SystemType.POSTGRESQL,
        name=system_id,
        environment=Environment.TEST,
        **extra,
    )


def table(table_id: str, system_id: str) -> Table:
    column = Column(name="id", data_type="integer", nullable=False, ordinal=1)
    return Table(
        table_id=table_id,
        system_id=system_id,
        schema_name="public",
        name=table_id,
        columns=(column,),
        primary_key=("id",),
    )


def document(**changes) -> IRDocument:
    fields = {
        "ir_id": UUID(int=1),
        "project_id": "demo",
        "created_at": NOW,
        "source_system_id": "erp",
        "target_system_id": "odw",
        "systems": (system("erp"), system("odw")),
        "provenance": Provenance(extractor_name="test", extractor_version="1", extracted_at=NOW),
        "tables": (table("src", "erp"), table("dst", "odw")),
        "mappings": (
            Mapping(
                mapping_id="m1",
                source=ColumnRef(table_id="src", column="id"),
                target=ColumnRef(table_id="dst", column="id"),
                origin=Origin.USER,
                confidence=1.0,
            ),
        ),
    }
    return IRDocument(**(fields | changes))


def test_round_trip_is_lossless_and_deterministic():
    original = document()
    raw = serialize(original)
    assert deserialize(raw) == original
    assert serialize(deserialize(raw)) == raw


def test_tampering_is_detected():
    envelope = json.loads(serialize(document()))
    envelope["content"]["project_id"] = "changed"
    with pytest.raises(IntegrityError):
        deserialize(json.dumps(envelope).encode())


def test_missing_mapped_column_is_rejected():
    bad = Mapping(
        mapping_id="m2",
        source=ColumnRef(table_id="src", column="nope"),
        target=ColumnRef(table_id="dst", column="id"),
        origin=Origin.RULE,
        confidence=0.5,
    )
    with pytest.raises(ValidationError, match="unknown column"):
        document(mappings=(bad,))


def test_dependency_cycle_is_rejected():
    a = Expression(expression_id="a", language=Language.SQL, source_text="1", depends_on=("b",))
    b = Expression(expression_id="b", language=Language.SQL, source_text="2", depends_on=("a",))
    with pytest.raises(ValidationError, match="cycle"):
        document(expressions=(a, b))


def test_connection_url_is_rejected_and_not_echoed():
    with pytest.raises(ValidationError) as caught:
        system("erp", connection_ref="postgresql://user:hunter2@host/db")
    assert "hunter2" not in str(caught.value)


def test_unsupported_conversion_cannot_carry_output():
    with pytest.raises(ValidationError):
        Conversion(
            conversion_id="c1",
            expression_id="e1",
            target_language=Language.DAX,
            status=ConversionStatus.UNSUPPORTED,
            origin=Origin.RULE,
            confidence=0.0,
            target_text="SUM(x)",
        )


def test_json_schema_lists_core_fields():
    assert {"ir_id", "schema_version", "tables"} <= set(json_schema()["properties"])
