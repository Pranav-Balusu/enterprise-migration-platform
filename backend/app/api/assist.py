"""Web access to the conversion engine."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..assist.engine import Engine
from ..assist.llm import ProviderError, provider_from_env
from .deps import require_key

router = APIRouter(prefix="/api/assist", dependencies=[Depends(require_key)])
KNOWLEDGE = Path("var/knowledge")
Name = Annotated[str, Field(pattern=r"^[a-z0-9_-]{1,50}$")]
Text = Annotated[str, Field(max_length=5_000_000)]
FileName = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.-]{1,100}\.sql$")]


class Knowledge(BaseModel):
    name: Name
    mappings_csv: Text
    columns_csv: Text
    definitions: dict[FileName, Text] = Field(default_factory=dict, max_length=200)


class Request(BaseModel):
    name: Name
    query: Text
    answers: dict[str, str] = Field(default_factory=dict)
    final_sql: Text = ""


def _engine(name: str) -> Engine:
    if not (KNOWLEDGE / name / "mappings.csv").exists():
        raise HTTPException(404, "load the knowledge files first")
    try:
        return Engine(KNOWLEDGE / name, provider_from_env(), Path("var/assist/cache", name))
    except (ProviderError, ValueError, KeyError) as problem:
        raise HTTPException(422, f"knowledge or settings are invalid: {problem}") from problem


@router.put("/knowledge")
def save_knowledge(body: Knowledge) -> dict:
    folder = KNOWLEDGE / body.name
    (folder / "definitions").mkdir(parents=True, exist_ok=True)
    (folder / "mappings.csv").write_text(body.mappings_csv, encoding="utf-8")
    (folder / "columns.csv").write_text(body.columns_csv, encoding="utf-8")
    for filename, text in body.definitions.items():
        (folder / "definitions" / filename).write_text(text, encoding="utf-8")
    knowledge = _engine(body.name).knowledge
    return {"mappings": len(knowledge["mappings"]), "tables": len(knowledge["columns"]),
            "definitions": len(knowledge["definitions"])}


@router.post("/convert")
def convert(body: Request) -> dict:
    engine = _engine(body.name)
    try:
        engine.answer(body.answers)
        return engine.convert(body.query)
    except ValueError as problem:
        raise HTTPException(422, str(problem)) from problem


@router.post("/approve")
def approve(body: Request) -> dict:
    try:
        _engine(body.name).approve(body.query, body.final_sql)
    except ValueError as problem:
        raise HTTPException(422, str(problem)) from problem
    return {"approved": True}
