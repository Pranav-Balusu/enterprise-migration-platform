"""Conversion studio: saved ERP workspaces and QlikView project conversion."""

import csv
import tempfile
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from ..catalog.store import WorkspaceStore
from ..conversion.dax.pbip import build_pbip
from ..conversion.power_query.converter import to_m
from ..conversion.sql.mapping import suggest
from ..conversion.sql.query import convert_query, parse_tables, parse_views
from ..extraction.qlik_extractor.project import read_project
from ..extraction.qlik_extractor.script import parse_statement
from ..intermediate.models.logic import Language
from ..migration.qlik_cli import build
from .deps import require_key
from .documents import Repository

router = APIRouter(prefix="/api/studio", dependencies=[Depends(require_key)])
MAX_TEXT = 5_000_000
Text = Annotated[str, Field(max_length=MAX_TEXT)]
Dialect = Literal["tsql", "oracle", "mysql", "postgres", "snowflake", "bigquery"]


def get_workspaces() -> WorkspaceStore:
    return WorkspaceStore()


Workspaces = Annotated[WorkspaceStore, Depends(get_workspaces)]


class Mapping(BaseModel):
    source_table: str
    source_column: str
    target_table: str
    target_column: str


class Setup(BaseModel):
    source_dialect: Dialect
    target_dialect: Dialect
    default_schema: str = "dbo"
    target_default_schema: str = "public"
    source_ddl: Text
    target_ddl: Text
    views_sql: Text = ""
    procedures_sql: Text = ""


class Query(BaseModel):
    query: Text


def _load(store: WorkspaceStore, name: str) -> dict:
    try:
        return store.load(name)
    except LookupError as problem:
        raise HTTPException(404, str(problem)) from problem
    except ValueError as problem:
        raise HTTPException(422, str(problem)) from problem


@router.get("/workspaces")
def list_workspaces(store: Workspaces) -> list[str]:
    return store.names()


@router.get("/workspaces/{name}")
def get_workspace(name: str, store: Workspaces) -> dict:
    return _load(store, name)


@router.put("/workspaces/{name}")
def save_workspace(name: str, setup: Setup, store: Workspaces) -> dict:
    """Parse once, suggest mappings for review and store everything."""
    try:
        source = parse_tables(setup.source_ddl, setup.source_dialect, setup.default_schema)
        target = parse_tables(
            setup.target_ddl, setup.target_dialect, setup.target_default_schema
        )
        views = parse_views(setup.views_sql, setup.source_dialect, setup.default_schema)
        if not source or not target:
            raise ValueError("no CREATE TABLE statements found in source or target")
        mappings = [
            {k: getattr(s, k) for k in Mapping.model_fields} for s in suggest(source, target)
        ]
        store.save(name, {**setup.model_dump(), "mappings": mappings})
    except Exception as problem:  # parser errors are shown to the user
        raise HTTPException(422, str(problem)[:500]) from problem
    return {"tables": len(source), "views": len(views), "mappings": mappings}


@router.put("/workspaces/{name}/mappings")
def save_mappings(name: str, mappings: list[Mapping], store: Workspaces) -> dict:
    data = _load(store, name)
    data["mappings"] = [m.model_dump() for m in mappings]
    store.save(name, data)
    return {"saved": len(mappings)}


@router.post("/workspaces/{name}/convert")
def convert(name: str, body: Query, store: Workspaces) -> dict:
    return convert_query(body.query, _load(store, name))


class Project(BaseModel):
    name: str = Field(pattern=r"^[A-Za-z0-9_-]{1,50}$")
    files: dict[str, Text] = Field(max_length=500)


@router.post("/qlik/analyze")
def analyze(project: Project, repository: Repository) -> dict:
    """Turn a -prj folder into a saved IR document (the intermediate JSON)."""
    if sum(map(len, project.files.values())) > MAX_TEXT:
        raise HTTPException(413, "project text is too large")
    script, measures, problems = read_project(project.files)
    if not script:
        raise HTTPException(422, "; ".join(problems))
    with tempfile.TemporaryDirectory() as folder:
        script_path, measures_path = Path(folder, "LoadScript.txt"), Path(folder, "measures.csv")
        script_path.write_text(script, encoding="utf-8")
        with measures_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=["name", "expression"])
            writer.writeheader()
            writer.writerows(measures)
        try:
            document, generated = build(script_path, measures_path, project.name)
        except ValueError as problem:
            raise HTTPException(422, str(problem)[:500]) from problem
    repository.save(document)
    repository.session.commit()

    numeric = {
        (ref.table_id, ref.column)
        for e in document.expressions
        if e.language is Language.QLIK_EXPRESSION and e.source_text.lstrip("= ").lower()
        .startswith(("sum", "avg"))
        for ref in e.inputs
    }
    columns = {
        t.name: {c.name: "decimal" if (t.name, c.name) in numeric else "text" for c in t.columns}
        for t in document.tables
    }
    return {
        "ir_id": str(document.ir_id),
        "ir": document.model_dump(mode="json"),
        "report": generated["review.md"],
        "columns": columns,
        "problems": problems,
    }


class Approval(BaseModel):
    approved: Literal[True]  # the user's explicit permission to generate
    data_folder: str = Field(min_length=1, max_length=260)
    columns: dict[str, dict[str, Literal["text", "integer", "decimal", "date"]]]


@router.post("/qlik/{ir_id}/powerbi")
def generate_powerbi(ir_id: UUID, approval: Approval, repository: Repository) -> Response:
    try:
        document = repository.load(ir_id, 1)
    except LookupError as problem:
        raise HTTPException(404, str(problem)) from problem
    sources = {e.expression_id: e for e in document.expressions}
    names = {t.name: [c.name for c in t.columns] for t in document.tables}
    tables, measures = {}, []
    for conversion in document.conversions:
        expression = sources[conversion.expression_id]
        if not conversion.target_text:
            continue
        if conversion.target_language is Language.POWER_QUERY_M:
            load = parse_statement(expression.source_text)
            chosen = approval.columns.get(load.table, {})
            types = {c: chosen.get(c, "text") for c in names[load.table]}
            tables[load.table] = {
                "m": to_m(load, types, approval.data_folder),
                "columns": types,
            }
        elif expression.inputs:
            measures.append(
                {
                    "name": expression.expression_id.removeprefix("measure:"),
                    "dax": conversion.target_text,
                    "table": expression.inputs[0].table_id,
                }
            )
    if not tables:
        raise HTTPException(422, "no table could be converted")
    project = document.project_id
    return Response(
        build_pbip(project, tables, measures),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{project}-powerbi.zip"'},
    )
