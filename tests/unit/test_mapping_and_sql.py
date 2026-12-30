import pytest

from backend.app.conversion.sql.load_sql import build_load_sql
from backend.app.conversion.sql.mapping import Suggestion, suggest

SOURCE = {"public.orders": {"order_id": "INTEGER", "total": "NUMERIC(12, 2)"}}
TARGET = {"odw.fact_order": {"order_id": "INTEGER", "order_total": "NUMERIC(10, 2)"}}


def test_suggests_table_and_columns():
    found = {(s.source_column, s.target_column) for s in suggest(SOURCE, TARGET)}
    assert found == {("order_id", "order_id"), ("total", "order_total")}


def test_sql_casts_changed_types_and_rolls_back():
    sql = build_load_sql(suggest(SOURCE, TARGET), SOURCE, TARGET, {})
    assert 'CAST("total" AS NUMERIC(10, 2))' in sql
    assert sql.strip().endswith("ROLLBACK;")


def test_unknown_column_is_rejected():
    bad = Suggestion("public.orders", "x; DROP TABLE y", "odw.fact_order", "order_id", 1.0)
    with pytest.raises(ValueError, match="unknown source column"):
        build_load_sql([bad], SOURCE, TARGET, {})
