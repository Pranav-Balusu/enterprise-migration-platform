"""Write a minimal Power BI Project: semantic model (model.bim) and a blank report page.

Charts and layouts are not recreated, and relationships are left to the user
because QlikView associations do not state cardinality.
"""

import io
import json
import re
import zipfile
from html import escape

DATA_TYPES = {"text": "string", "integer": "int64", "decimal": "double", "date": "dateTime"}


def _review(tables: dict[str, dict], measures: list[dict]) -> dict[str, str]:
    """Static checks and a lineage page. They do not show that Power BI opens it."""
    problems, rows = [], []
    for measure in measures:
        used = re.findall(r"'((?:[^']|'')+)'\[([^\]]+)\]", measure["dax"])
        for table, column in used:
            if column not in tables.get(table.replace("''", "'"), {}).get("columns", {}):
                problems.append(f"{measure['name']}: missing column {table}[{column}]")
        sources = ", ".join(f"{t}[{c}]" for t, c in used)
        rows.append((measure["name"], sources, measure["dax"]))
    body = "".join(
        "<tr>" + "".join(f"<td>{escape(v)}</td>" for v in row) + "</tr>" for row in rows
    )
    page = (
        "<!doctype html><meta charset='utf-8'><title>Lineage</title><h1>Measure lineage</h1>"
        f"<table border='1'><tr><th>Measure</th><th>Columns</th><th>DAX</th></tr>{body}</table>"
    )
    return {
        "review/validation.json": json.dumps({"problems": problems}, indent=2),
        "review/lineage.html": page,
    }


def build_pbip(name: str, tables: dict[str, dict], measures: list[dict]) -> bytes:
    """``tables`` is {name: {"m": query, "columns": {column: type}}}."""
    model_tables = []
    for table, info in tables.items():
        model_tables.append(
            {
                "name": table,
                "columns": [
                    {"name": c, "dataType": DATA_TYPES[t], "sourceColumn": c}
                    for c, t in info["columns"].items()
                ],
                "partitions": [
                    {
                        "name": table,
                        "mode": "import",
                        "source": {"type": "m", "expression": info["m"].splitlines()},
                    }
                ],
                "measures": [
                    {"name": m["name"], "expression": m["dax"]}
                    for m in measures
                    if m["table"] == table
                ],
            }
        )
    page = {
        "name": "ReportSection",
        "displayName": "Page 1",
        "config": "{}",
        "displayOption": 1,
        "width": 1280,
        "height": 720,
        "visualContainers": [],
    }
    model_folder, report_folder = f"{name}.SemanticModel", f"{name}.Report"
    files = {
        f"{name}.pbip": {"version": "1.0", "artifacts": [{"report": {"path": report_folder}}]},
        f"{model_folder}/definition.pbism": {"version": "1.0"},
        f"{model_folder}/model.bim": {
            "compatibilityLevel": 1567,
            "model": {
                "culture": "en-US",
                "defaultPowerBIDataSourceVersion": "powerBI_V3",
                "tables": model_tables,
            },
        },
        f"{report_folder}/definition.pbir": {
            "version": "1.0",
            "datasetReference": {"byPath": {"path": f"../{model_folder}"}},
        },
        f"{report_folder}/report.json": {"layoutOptimization": 0, "sections": [page]},
    }
    review = _review(tables, measures)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, content in files.items():
            archive.writestr(path, json.dumps(content, indent=2))
        for path, text in review.items():
            archive.writestr(path, text)
    return buffer.getvalue()
