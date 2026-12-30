import io
import json
import zipfile

import pytest

from backend.app.catalog.store import WorkspaceStore
from backend.app.conversion.dax.pbip import build_pbip
from backend.app.extraction.qlik_extractor.project import read_project


def test_workspace_round_trip_and_bad_name(tmp_path):
    store = WorkspaceStore(tmp_path)
    store.save("acme", {"a": 1})
    assert store.load("acme") == {"a": 1}
    assert store.names() == ["acme"]
    with pytest.raises(ValueError):
        store.save("../x", {})


def test_reads_script_and_chart_expressions():
    xml = "<r><Definition><v>Sum(Amount)</v></Definition></r>"
    script, measures, problems = read_project(
        {"A-prj/LoadScript.txt": "LOAD a FROM f.csv;", "A-prj/CH01.xml": xml}
    )
    assert script and not problems
    assert measures == [{"name": "CH01 expression", "expression": "Sum(Amount)"}]


def test_pbip_contains_model_and_measure():
    tables = {"Sales": {"m": "let\n    a = 1\nin\n    a", "columns": {"Amount": "decimal"}}}
    measures = [{"name": "Total", "dax": "SUM('Sales'[Amount])", "table": "Sales"}]
    with zipfile.ZipFile(io.BytesIO(build_pbip("demo", tables, measures))) as archive:
        model = json.loads(archive.read("demo.SemanticModel/model.bim"))
    assert model["model"]["tables"][0]["measures"][0]["name"] == "Total"
