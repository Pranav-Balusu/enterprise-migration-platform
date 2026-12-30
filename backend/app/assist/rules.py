"""Rewrite a query part without a model when every name is covered by column mappings.

Deliberately strict: anything it cannot account for returns None.
"""

import re

from .core import _TOKEN

_KEYWORDS = set(
    "select distinct from where and or not in is null like between exists case when then else "
    "end as on join left right full inner outer group by order having union all minus "
    "intersect asc desc sysdate dual over partition".split()
)


def rewrite(body: str, knowledge: dict) -> str | None:
    pairs, mappings = knowledge["column_mappings"], knowledge["mappings"]
    found = [m for m in _TOKEN.finditer(body) if not m[0].startswith(("--", "/*"))]
    words = [m[0].lower() for m in found]

    def at(i: int) -> str:
        return words[i] if 0 <= i < len(words) else ""

    def is_name(word: str) -> bool:
        return bool(re.match(r"[a-z_]", word)) and word not in _KEYWORDS

    aliases: dict[str, str] = {}
    edits: list[tuple[int, int, str]] = []
    handled: set[int] = set()
    for i in range(len(words) - 2):
        if words[i : i + 2] != ["apps", "."]:
            continue
        table, alias = words[i + 2], at(i + 3)
        if not is_name(alias) or aliases.get(alias, table) != table:
            return None
        if len(mappings.get(table, ())) != 1:
            return None
        aliases[alias] = table
        edits.append((found[i].start(), found[i + 2].end(), next(iter(mappings[table]))))
        handled |= {i, i + 1, i + 2, i + 3}
    targets = [next(iter(mappings[t])) for t in set(aliases.values())]
    if not aliases or len(targets) != len(set(targets)):
        return None  # two ERP tables in one warehouse table would need a different join

    clause = ""
    for i, word in enumerate(words):
        if word in ("select", "from", "where", "group", "order"):
            clause = word
        if i in handled:
            continue
        if word in aliases and at(i + 1) == ".":
            column = at(i + 2)
            pair = pairs.get((aliases[word], column))
            if not pair or pair[0] != next(iter(mappings[aliases[word]])):
                return None
            new = pair[1]
            listed = at(i - 1) in ("select", ",", "distinct") and at(i + 3) in (",", "from", "")
            if new != column and listed and clause == "select":
                new = f"{new} {column}"  # keep the output name that later parts expect
            edits.append((found[i + 2].start(), found[i + 2].end(), new))
            handled |= {i, i + 1, i + 2}
        elif is_name(word) and at(i - 1) != ":" and at(i + 1) != "(":
            before = at(i - 1)
            is_alias = before in ("as", ")", "''") or is_name(before) or before.isdigit()
            if not is_alias:
                return None
        elif word == "*" and at(i - 1) in ("select", ".", ","):
            return None
    for start, end, new in sorted(edits, reverse=True):
        body = body[:start] + new + body[end:]
    return body
