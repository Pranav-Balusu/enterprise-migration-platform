"""Read simple LOAD statements from an exported QlikView load script (.qvs).

Every statement is returned, either parsed or with the reason it was not.
"""

import re
from dataclasses import dataclass, field


@dataclass
class LoadStatement:
    text: str
    table: str | None = None
    fields: list[tuple[str, str]] = field(default_factory=list)  # (source, alias)
    path: str | None = None
    where: str | None = None
    problem: str | None = None


_PIECE = re.compile(r"'[^']*'|\[[^\]]*\]|\"[^\"]*\"|//[^\n]*|/\*.*?\*/|;|.", re.DOTALL)
_LOAD = re.compile(
    r"^(?:(?P<label>\[[^\]]+\]|\w+)\s*:\s*)?LOAD\s+(?P<fields>.+?)\s+FROM\s+"
    r"(?P<path>\[[^\]]+\]|'[^']+'|[^\s(;]+)\s*(?P<format>\([^)]*\))?"
    r"(?:\s+WHERE\s+(?P<where>.+))?$",
    re.IGNORECASE | re.DOTALL,
)
_NAME = r"(\[[^\]]+\]|\"[^\"]+\"|\w+)"
_FIELD = re.compile(rf"^{_NAME}(?:\s+AS\s+{_NAME})?$", re.IGNORECASE)


def split_statements(script: str) -> list[str]:
    """Split on semicolons that are not inside quotes, brackets or comments."""
    statements, current = [], []
    for piece in _PIECE.findall(script):
        if piece.startswith(("//", "/*")):
            current.append(" ")
        elif piece == ";":
            statements.append("".join(current).strip())
            current = []
        else:
            current.append(piece)
    statements.append("".join(current).strip())
    return [s for s in statements if s]


def _bare(name: str) -> str:
    return name.strip('[]"\'')


def parse_statement(text: str) -> LoadStatement:
    match = _LOAD.match(text)
    if not match:
        return LoadStatement(text, problem="only LOAD ... FROM statements are supported")
    path = _bare(match["path"])
    if not path.lower().endswith(".csv"):
        return LoadStatement(text, problem="only CSV sources are supported")
    fields = []
    for part in match["fields"].split(","):
        found = _FIELD.match(part.strip())
        if not found:
            return LoadStatement(text, problem=f"unsupported field: {part.strip()}")
        fields.append((_bare(found[1]), _bare(found[2] or found[1])))
    table = _bare(match["label"]) if match["label"] else path.split("/")[-1].rsplit(".", 1)[0]
    return LoadStatement(text, table, fields, path, match["where"])


def parse_script(script: str) -> list[LoadStatement]:
    return [parse_statement(s) for s in split_statements(script)]
