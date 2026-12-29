"""Structural metadata: tables, columns, keys and relationships."""

from enum import StrEnum

from pydantic import Field

from .common import Identifier, IRModel


class Column(IRModel):
    name: Identifier
    data_type: Identifier  # as reported by the source; conversion happens later
    nullable: bool
    ordinal: int = Field(ge=1)
    length: int | None = None
    precision: int | None = None
    scale: int | None = None
    description: str | None = None


class ForeignKey(IRModel):
    name: Identifier
    columns: tuple[Identifier, ...] = Field(min_length=1)
    referenced_table_id: Identifier
    referenced_columns: tuple[Identifier, ...] = Field(min_length=1)


class ColumnSet(IRModel):
    """A named group of columns, used for unique constraints and indexes."""

    name: Identifier
    columns: tuple[Identifier, ...] = Field(min_length=1)


class Index(ColumnSet):
    unique: bool = False


class TableKind(StrEnum):
    TABLE = "table"
    VIEW = "view"


class Table(IRModel):
    table_id: Identifier
    system_id: Identifier
    schema_name: str
    name: Identifier
    kind: TableKind = TableKind.TABLE
    columns: tuple[Column, ...]
    primary_key: tuple[Identifier, ...] = ()
    foreign_keys: tuple[ForeignKey, ...] = ()
    unique_constraints: tuple[ColumnSet, ...] = ()
    indexes: tuple[Index, ...] = ()
    description: str | None = None


class ColumnRef(IRModel):
    table_id: Identifier
    column: Identifier


class Cardinality(StrEnum):
    ONE_TO_ONE = "one_to_one"
    ONE_TO_MANY = "one_to_many"
    MANY_TO_MANY = "many_to_many"
    UNKNOWN = "unknown"


class Relationship(IRModel):
    """A logical link that is not a database constraint (e.g. a QlikView association)."""

    relationship_id: Identifier
    from_column: ColumnRef
    to_column: ColumnRef
    cardinality: Cardinality = Cardinality.UNKNOWN
