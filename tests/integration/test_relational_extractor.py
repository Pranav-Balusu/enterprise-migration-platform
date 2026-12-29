"""Uses SQLite so the tests need no server; PostgreSQL is checked with the sample."""

import pytest
from sqlalchemy import create_engine, text

from backend.app.extraction.erp_extractor.relational import extract_document


@pytest.fixture
def engine():
    engine = create_engine("sqlite://")
    yield engine
    engine.dispose()


def test_extracts_tables_and_keys(engine):
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT)"))
        connection.execute(
            text(
                "CREATE TABLE orders (id INTEGER PRIMARY KEY, "
                "customer_id INTEGER REFERENCES customers (id))"
            )
        )
    document = extract_document(engine, "main", "demo")
    customers, orders = document.tables
    assert customers.primary_key == ("id",)
    assert [c.name for c in orders.columns] == ["id", "customer_id"]
    assert orders.foreign_keys[0].referenced_table_id == "main.customers"


def test_empty_schema_is_an_error(engine):
    with pytest.raises(ValueError, match="no tables"):
        extract_document(engine, "main", "demo")
