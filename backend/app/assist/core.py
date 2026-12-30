"""Prepare and verify an ERP-to-ODW query conversion (standard library only).

The organisation's knowledge folder is loaded for every query:
  mappings.csv      SOURCE_TABLE_NAME, TABLE_NAME
  columns.csv       TABLE_NAME, COLUMN_NAME, DATA_TYPE  (ODW tables and views)
  definitions/*.sql view and procedure code
The rewrite itself is drafted outside this module and then checked here.
The checks prove that names exist, not that results are correct.
"""

import csv
import re
from pathlib import Path

_TOKEN = re.compile(
    r"--[^\n]*|/\*.*?\*/|'(?:[^']|'')*'|\"[^\"]*\"|[A-Za-z_][\w$#]*|\S", re.DOTALL
)


def tokens(sql: str) -> list[str]:
    """Lower-cased tokens without comments; string literals become a placeholder."""
    result = []
    for token in _TOKEN.findall(sql):
        if token.startswith(("--", "/*")):
            continue
        result.append("''" if token.startswith("'") else token.strip('"').lower())
    return result


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return [
            {k.strip().lower(): (v or "").strip().lower() for k, v in row.items()}
            for row in csv.DictReader(handle)
        ]


def load_knowledge(folder: Path | str) -> dict:
    folder = Path(folder)
    mappings: dict[str, set[str]] = {}
    for row in _rows(folder / "mappings.csv"):
        mappings.setdefault(row["source_table_name"], set()).add(row["table_name"])
    columns: dict[str, dict[str, str]] = {}
    for row in _rows(folder / "columns.csv"):
        columns.setdefault(row["table_name"], {})[row["column_name"]] = row.get("data_type", "")
    definitions = {
        p.name: p.read_text(encoding="utf-8-sig")
        for p in sorted((folder / "definitions").glob("*.sql"))
    }
    pairs: dict[tuple[str, str], tuple[str, str]] = {}
    path = folder / "column_mappings.csv"
    if path.exists():
        for row in _rows(path):
            source = (row["source_table_name"], row["source_column"])
            pairs[source] = (row["table_name"], row["column_name"])
    return {"mappings": mappings, "columns": columns, "definitions": definitions,
            "column_mappings": pairs}


def source_tables(query: str, knowledge: dict) -> list[str]:
    """Tables written as apps.name, plus any other known source table named."""
    words = tokens(query)
    found = {words[i + 2] for i in range(len(words) - 2) if words[i : i + 2] == ["apps", "."]}
    found |= set(words) & set(knowledge["mappings"])
    return sorted(found)


def assess(query: str, knowledge: dict) -> list[dict]:
    """Confidence in the table mapping only: one target high, several medium, none zero."""
    report = []
    for table in source_tables(query, knowledge):
        targets = sorted(knowledge["mappings"].get(table, ()))
        missing = [t for t in targets if t not in knowledge["columns"]]
        if not targets:
            level, question = "none", f"Which ODW table or view replaces {table}?"
        elif len(targets) > 1:
            level, question = "medium", f"Which of these replaces {table}: {', '.join(targets)}?"
        elif missing:
            level, question = "low", f"Columns of {targets[0]} are not loaded. Please add them."
        else:
            level, question = "high", ""
        report.append(
            {"source": table, "targets": targets, "confidence": level, "question": question}
        )
    return report


def build_prompt(query: str, knowledge: dict, answers: str = "") -> str:
    """Collect only the knowledge relevant to this query."""
    report = assess(query, knowledge)
    targets = sorted({t for item in report for t in item["targets"]})
    names = set(targets) | {item["source"] for item in report}
    lines = [
        "Rewrite the Oracle ERP query as an Oracle query on the data warehouse (ODW).",
        "Use only the ODW objects and columns listed below. Never invent a name.",
        "Keep the output columns, filters, grain and NULL handling of the original.",
        "If something cannot be determined, ask a question instead of guessing.",
        "Return: the SQL; then each output column with its origin and a confidence",
        "(high, medium or low); then the points a person must verify.",
        "",
        "## ERP query",
        query.strip(),
        "",
        "## Table mappings",
        *(f"{i['source']} -> {', '.join(i['targets']) or 'UNKNOWN'}" for i in report),
        "",
        "## ODW columns",
    ]
    for table in targets:
        columns = knowledge["columns"].get(table, {})
        lines.append(f"{table}: {', '.join(f'{c} {t}' for c, t in columns.items())}")
    lines += ["", "## Related view and procedure code"]
    for name, text in knowledge["definitions"].items():
        if names & set(tokens(text)):
            lines += [f"### {name}", text.strip()]
    if answers.strip():
        lines += ["", "## Answers from the engineer", answers.strip()]
    return "\n".join(lines) + "\n"


_CLAUSE = set("where group order having union minus intersect on join left right full inner "
              "cross select connect start fetch model pivot unpivot".split())


def check(sql: str, knowledge: dict, allowed: tuple[str, ...] = ()) -> list[str]:
    """Report tables and alias.column names that are not in the ODW knowledge."""
    words = tokens(sql)
    known = knowledge["columns"]
    ctes = set(allowed) | {
        words[i]
        for i in range(len(words) - 2)
        if words[i + 1 : i + 3] == ["as", "("] and i and words[i - 1] in ("with", ",")
    }
    issues, aliases, functions = set(), {}, []

    def at(i: int) -> str:
        return words[i] if i < len(words) else ""

    for index, word in enumerate(words):
        if word == "(":
            functions.append(words[index - 1] if index else "")
        elif word == ")" and functions:
            functions.pop()
        if word not in ("from", "join"):
            continue
        if functions and functions[-1] in ("extract", "trim"):
            continue
        position = index + 1
        while at(position) and at(position) != "(":
            name = at(position)
            position += 1
            if at(position) == ".":
                name = at(position + 1)
                position += 2
            if name not in known and name not in ctes and name != "dual":
                issues.add(f"unknown ODW table or view: {name}")
            alias = at(position)
            if re.match(r"[a-z_]", alias) and alias not in _CLAUSE:
                aliases.setdefault(alias, set()).add(name)
                position += 1
            aliases.setdefault(name, set()).add(name)
            if at(position) != ",":
                break
            position += 1

    for i in range(len(words) - 2):
        owner, dot, column = words[i : i + 3]
        tables = aliases.get(owner, set()) & set(known)
        if dot == "." and tables and column != "*":
            if not any(column in known[t] for t in tables):
                issues.add(f"unknown column: {owner}.{column}")
    return sorted(issues)
