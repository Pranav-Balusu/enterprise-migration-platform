"""Rewrite a source SELECT for the warehouse using a workspace's metadata.

Views are expanded into subqueries, columns are resolved to base tables, then
renamed through the approved mappings. Any unresolved item means no SQL output.
Identifiers are treated as case-insensitive.
"""

import re
from difflib import get_close_matches

import sqlglot
from sqlglot import exp
from sqlglot.errors import ErrorLevel, SqlglotError
from sqlglot.optimizer.qualify import qualify
from sqlglot.optimizer.scope import traverse_scope

_PROC_NAME = re.compile(r"\bproc(?:edure)?\s+([\[\]\"\w.]+)", re.IGNORECASE)
_PROC_CALL = re.compile(r"^\s*(?:exec|execute|call)\s+([\[\]\"\w.]+)", re.IGNORECASE)


def _clean(name: str) -> str:
    return re.sub(r'[\[\]"]', "", name).lower()


def _lower(tree: exp.Expression) -> exp.Expression:
    for node in tree.find_all(exp.Identifier):
        node.set("this", node.this.lower())
    return tree


def _parse(sql: str, dialect: str) -> list[exp.Expression]:
    return [_lower(s) for s in sqlglot.parse(sql, read=dialect) if s is not None]


def _batches(sql: str) -> str:
    """SQL Server scripts separate statements with GO lines."""
    return re.sub(r"(?im)^\s*go\s*$", ";", sql)


def _table_id(table: exp.Table, default: str) -> str:
    return f"{table.db or default}.{table.name}"


def parse_tables(ddl: str, dialect: str, default: str) -> dict[str, dict[str, str]]:
    tables = {}
    for statement in _parse(_batches(ddl), dialect):
        if isinstance(statement, exp.Create) and statement.kind == "TABLE":
            schema = statement.this
            tables[_table_id(schema.this, default)] = {
                c.name: c.args["kind"].sql(dialect)
                for c in schema.expressions
                if isinstance(c, exp.ColumnDef) and c.args.get("kind")
            }
    return tables


def parse_views(sql: str, dialect: str, default: str) -> dict[str, exp.Expression]:
    views = {}
    for statement in _parse(_batches(sql), dialect):
        if isinstance(statement, exp.Create) and statement.kind == "VIEW":
            if not isinstance(statement.this, exp.Table):
                raise ValueError("views with an explicit column list are not supported")
            views[_table_id(statement.this, default)] = statement.expression
    return views


def parse_procedures(sql: str) -> dict[str, str]:
    """Keep definitions as text (split on GO); they are analysed, not converted."""
    found = {}
    for block in re.split(r"(?im)^\s*go\s*$", sql):
        match = _PROC_NAME.search(block)
        if match:
            found[_clean(match[1]).split(".")[-1]] = block.strip()
    return found


def _expand_views(tree, views, default, used, stack=()):
    ctes = {c.alias_or_name for c in tree.find_all(exp.CTE)}
    for table in list(tree.find_all(exp.Table)):
        name = _table_id(table, default)
        if (not table.db and table.name in ctes) or name not in views:
            continue
        if name in stack:
            raise ValueError(f"views refer to each other: {name}")
        used.append(name)
        body = _expand_views(views[name].copy(), views, default, used, (*stack, name))
        table.replace(body.subquery(table.alias_or_name))
    return tree


def _source_of(scope, alias: str):
    while scope is not None:
        if alias in scope.sources:
            return scope.sources[alias]
        scope = scope.parent
    return None


def _result(issues, sql=None, views=(), notes=()):
    return {
        "status": "converted" if sql else "needs_attention",
        "sql": sql,
        "issues": sorted(set(issues)),
        "views_expanded": sorted(set(views)),
        "notes": list(notes),
    }


def convert_query(query: str, workspace: dict) -> dict:
    dialect, default = workspace["source_dialect"], workspace["default_schema"]
    procedures = parse_procedures(workspace["procedures_sql"])
    call = _PROC_CALL.match(query)
    try:
        source = parse_tables(workspace["source_ddl"], dialect, default)
        if call:
            body = procedures.get(_clean(call[1]).split(".")[-1])
            if body is None:
                return _result([f"procedure {call[1]} is not in the workspace"])
            touched = [
                t for t in source if re.search(rf"\b{re.escape(t.split('.')[-1])}\b", body, re.I)
            ]
            return _result(
                ["stored procedures are not converted automatically"],
                notes=[f"Tables mentioned: {', '.join(touched) or 'none found'}", body],
            )

        statements = _parse(query, dialect)
        if len(statements) != 1 or not isinstance(statements[0], (exp.Select, exp.Union)):
            return _result(["only a single SELECT query is supported"])
        used_views: list[str] = []
        views = parse_views(workspace["views_sql"], dialect, default)
        tree = _expand_views(statements[0], views, default, used_views)

        ctes = {c.alias_or_name for c in tree.find_all(exp.CTE)}
        unknown = []
        for table in tree.find_all(exp.Table):
            name = _table_id(table, default)
            if name not in source and not (not table.db and table.name in ctes):
                close = get_close_matches(name, list(source) + list(views), 1)
                hint = f"; did you mean {close[0]}?" if close else ""
                unknown.append(f"unknown table or view {name}{hint}")
        if unknown:
            return _result(unknown, views=used_views)

        nested: dict = {}
        for table_id, columns in source.items():
            schema, name = table_id.split(".", 1)
            nested.setdefault(schema, {})[name] = columns
        tree = qualify(
            tree, dialect=dialect, db=default, schema=nested, validate_qualify_columns=False
        )

        columns = {
            (m["source_table"], m["source_column"]): (m["target_table"], m["target_column"])
            for m in workspace["mappings"]
        }
        table_map: dict[str, set[str]] = {}
        for (source_table, _), (target_table, _) in columns.items():
            table_map.setdefault(source_table, set()).add(target_table)

        issues: list[str] = []
        tables, renames = {}, {}
        for scope in traverse_scope(tree):
            for item in scope.sources.values():
                if isinstance(item, exp.Table):
                    tables[id(item)] = item
            for column in scope.columns:
                if not column.table:
                    if column.name not in scope.expression.named_selects:
                        issues.append(f"cannot resolve column {column.name}")
                    continue
                item = _source_of(scope, column.table)
                if not isinstance(item, exp.Table):
                    continue
                name = _table_id(item, default)
                key = (name, column.name)
                if column.name not in source.get(name, {}):
                    issues.append(f"column {name}.{column.name} does not exist")
                elif key not in columns:
                    issues.append(f"no approved mapping for column {name}.{column.name}")
                else:
                    renames[id(column)] = (column, columns[key][1])

        new_tables = []
        for item in tables.values():
            name = _table_id(item, default)
            targets = table_map.get(name, set())
            if len(targets) != 1:
                issues.append(f"table {name} needs exactly one target table, has {len(targets)}")
            else:
                new_tables.append((item, next(iter(targets))))
        if issues:
            return _result(issues, views=used_views)

        for column, target in renames.values():
            column.set("this", exp.to_identifier(target, quoted=True))
        for item, target in new_tables:
            schema, name = target.split(".", 1)
            item.set("db", exp.to_identifier(schema, quoted=True))
            item.set("this", exp.to_identifier(name, quoted=True))

        notes = ["Not yet validated: compare results on test data before use."]
        custom = sorted({f.name for f in tree.find_all(exp.Anonymous)})
        if custom:
            notes.append(f"Check these functions exist in the target: {', '.join(custom)}")
        sql = tree.sql(
            dialect=workspace["target_dialect"], pretty=True, unsupported_level=ErrorLevel.RAISE
        )
        return _result([], sql, used_views, notes)
    except (SqlglotError, ValueError) as problem:
        return _result([str(problem)])
