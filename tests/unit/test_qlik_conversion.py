import pytest

from backend.app.conversion.dax.converter import to_dax
from backend.app.conversion.dax.parser import Unsupported
from backend.app.conversion.power_query.converter import to_m
from backend.app.extraction.qlik_extractor.script import parse_script

MODEL = {"Sales": ["Amount", "Qty", "Year", "Id"], "Customers": ["Id", "Region"]}


def test_simple_and_distinct_aggregations():
    assert to_dax("=Sum(Amount)", MODEL).dax == "SUM('Sales'[Amount])"
    result = to_dax("Count(DISTINCT Qty)", MODEL)
    assert result.dax == "DISTINCTCOUNTNOBLANK('Sales'[Qty])"


def test_expression_inside_aggregation_uses_iterator():
    assert to_dax("Sum(Amount * Qty)", MODEL).dax == (
        "SUMX('Sales', 'Sales'[Amount] * 'Sales'[Qty])"
    )


def test_division_and_precedence():
    result = to_dax("Sum(Amount) / (Sum(Qty) + 1)", MODEL)
    assert result.dax == "DIVIDE(SUM('Sales'[Amount]), (SUM('Sales'[Qty]) + 1))"


def test_set_analysis_is_only_partial():
    result = to_dax("Sum({<Year={2025}>} Amount)", MODEL)
    assert result.status == "partial"
    assert result.dax == "CALCULATE(SUM('Sales'[Amount]), 'Sales'[Year] IN {2025})"
    assert result.warnings


@pytest.mark.parametrize(
    "expression",
    ["Sum(Amount) - $(v)", "Aggr(Sum(Amount), Id)", "Sum(Id)", "Sum(Nope)", "Amount", "Sum("],
)
def test_unsupported_is_reported_without_output(expression):
    result = to_dax(expression, MODEL)
    assert result.status == "unsupported"
    assert result.dax is None
    assert result.unsupported


def test_load_script_to_m():
    script = "// c\nT:\nLOAD a, b AS c FROM [lib://x/f.csv] WHERE a > 1;\nSET v = 1;"
    load, other = parse_script(script)
    query = to_m(load)
    assert 'File.Contents("lib://x/f.csv")' in query
    assert 'Number.From(Record.Field(_, "a")) > 1' in query
    assert '{"b", "c"}' in query
    with pytest.raises(Unsupported):
        to_m(other)


def test_complex_filter_is_not_dropped():
    (load,) = parse_script("LOAD a FROM f.csv WHERE Len(a) > 1;")
    with pytest.raises(Unsupported):
        to_m(load)
