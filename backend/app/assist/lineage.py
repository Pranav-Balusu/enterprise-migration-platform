"""Suggest column mappings from ODW load code (INSERT INTO ... SELECT).

Only direct column copies are learned; calculations are reported for a person.
"""

from .core import tokens


def _split(words: list[str], start: int, stop: str) -> tuple[list[list[str]], int]:
    """Comma-separated items from start until ``stop`` at the same bracket depth."""
    items, current, depth, i = [], [], 0, start
    while i < len(words):
        word = words[i]
        if depth == 0 and word == stop:
            break
        depth += {"(": 1, ")": -1}.get(word, 0)
        if depth == 0 and word == ",":
            items.append(current)
            current = []
        else:
            current.append(word)
        i += 1
    return [*items, current], i


def learn(definitions: dict[str, str]) -> tuple[list[tuple[str, str, str, str]], list[str]]:
    found: set[tuple[str, str, str, str]] = set()
    skipped: list[str] = []
    for name, text in definitions.items():
        words = tokens(text)
        for i in range(len(words) - 1):
            if words[i : i + 2] != ["insert", "into"]:
                continue
            position = i + 2
            target = words[position]
            if words[position + 1 : position + 2] == ["."]:
                position += 2
                target = words[position]
            if words[position + 1 : position + 2] != ["("]:
                skipped.append(f"{name}: insert into {target} has no column list")
                continue
            columns, position = _split(words, position + 2, ")")
            if words[position + 1 : position + 2] != ["select"]:
                skipped.append(f"{name}: insert into {target} is not from a SELECT")
                continue
            start = position + 2
            if words[start : start + 1] == ["distinct"]:
                start += 1
            values, position = _split(words, start, "from")
            aliases = {}
            for j in range(position, len(words) - 2):
                if words[j] == ";":
                    break
                if words[j : j + 2] == ["apps", "."] and j + 3 < len(words):
                    aliases[words[j + 3]] = words[j + 2]
            if len(columns) != len(values):
                skipped.append(f"{name}: column count differs for {target}")
                continue
            for column, value in zip(columns, values, strict=True):
                if len(value) >= 3 and value[1] == "." and value[0] in aliases and (
                    len(value) == 3 or len(value) == 4 or value[3:4] == ["as"]
                ):
                    found.add((aliases[value[0]], value[2], target, column[0]))
                else:
                    skipped.append(f"{name}: {target}.{column[0]} is calculated or unclear")
    return sorted(found), skipped
