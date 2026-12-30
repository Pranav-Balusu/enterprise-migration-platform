"""Read the text files of a QlikView -prj folder (the .qvw itself is not read).

Chart expressions are taken from <Definition> elements in the object XML files.
"""

import csv
import io
import xml.etree.ElementTree as ET
from pathlib import PurePosixPath


def read_project(files: dict[str, str]) -> tuple[str, list[dict[str, str]], list[str]]:
    """Return (load script, measures, problems) from {relative path: text}."""
    script, measures, problems = "", [], []
    seen: set[str] = set()
    names: set[str] = set()

    def add(name: str, expression: str) -> None:
        expression = expression.strip()
        if not expression or expression in seen:
            return
        seen.add(expression)
        unique, number = name[:150], 2
        while unique.lower() in names:
            unique, number = f"{name[:150]} {number}", number + 1
        names.add(unique.lower())
        measures.append({"name": unique, "expression": expression})

    for path in sorted(files):
        file, text = PurePosixPath(path), files[path].lstrip("\ufeff")
        if file.name.lower() == "loadscript.txt":
            script = text
        elif file.name.lower() == "measures.csv":
            for row in csv.DictReader(io.StringIO(text)):
                add(row.get("name") or "Measure", row.get("expression") or "")
        elif file.suffix.lower() == ".xml":
            if "<!DOCTYPE" in text:
                problems.append(f"{path}: skipped (DOCTYPE not allowed)")
                continue
            try:
                root = ET.fromstring(text.encode("utf-8"))
            except ET.ParseError:
                problems.append(f"{path}: not readable XML")
                continue
            for element in root.iter("Definition"):
                add(f"{file.stem} expression", element.findtext("v") or element.text or "")
    if not script:
        problems.append("LoadScript.txt was not found")
    return script, measures, problems
