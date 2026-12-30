from backend.app.conversion.sql.query import convert_query

WORKSPACE = {
    "source_dialect": "tsql",
    "target_dialect": "postgres",
    "default_schema": "dbo",
    "source_ddl": "CREATE TABLE dbo.cust (id INT, nm VARCHAR(50), secret INT);",
    "views_sql": "CREATE VIEW dbo.v_cust AS SELECT id, nm AS name FROM dbo.cust;",
    "procedures_sql": "",
    "mappings": [
        {
            "source_table": "dbo.cust",
            "source_column": a,
            "target_table": "odw.dim_customer",
            "target_column": b,
        }
        for a, b in (("id", "customer_id"), ("nm", "customer_name"))
    ],
}


def test_view_is_expanded_and_names_are_mapped():
    result = convert_query("SELECT name FROM v_cust WHERE id > 5", WORKSPACE)
    assert result["status"] == "converted", result["issues"]
    assert '"dim_customer"' in result["sql"]
    assert '"customer_name"' in result["sql"]
    assert result["views_expanded"] == ["dbo.v_cust"]


def test_unmapped_column_blocks_output():
    result = convert_query("SELECT secret FROM cust", WORKSPACE)
    assert result["sql"] is None
    assert "no approved mapping for column dbo.cust.secret" in result["issues"]


def test_unknown_table_is_reported():
    result = convert_query("SELECT 1 FROM custs", WORKSPACE)
    assert result["sql"] is None
    assert "unknown table" in result["issues"][0]
