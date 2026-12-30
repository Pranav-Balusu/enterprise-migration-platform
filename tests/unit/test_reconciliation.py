from backend.app.validation.reconciliation import Check, metric_query


def test_numeric_columns_include_sum():
    names, query = metric_query("odw.fact", 'a"b', "NUMERIC(10, 2)")
    assert names == ["rows", "nulls", "distinct", "sum"]
    assert 'SUM("a""b")' in query and '"odw"."fact"' in query


def test_difference_fails():
    assert not Check("t", "c", "rows", 3, 2).passed
