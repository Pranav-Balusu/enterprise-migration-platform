"""learn: column mappings from load code. compare: SQL that tests old against new."""

import argparse
import csv
from pathlib import Path

from .core import load_knowledge
from .lineage import learn


def compare_sql(erp: str, odw: str) -> str:
    """Oracle SQL. MINUS ignores duplicate rows, so row counts are compared too."""
    a, b = (q.strip().rstrip(";") for q in (erp, odw))
    parts = [
        ("erp_rows", f"(\n{a}\n)"),
        ("odw_rows", f"(\n{b}\n)"),
        ("only_in_erp", f"(SELECT * FROM (\n{a}\n) MINUS SELECT * FROM (\n{b}\n))"),
        ("only_in_odw", f"(SELECT * FROM (\n{b}\n) MINUS SELECT * FROM (\n{a}\n))"),
    ]
    return "\nUNION ALL\n".join(
        f"SELECT '{label}' AS check_name, COUNT(*) AS row_count FROM {source}"
        for label, source in parts
    ) + ";\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["learn", "compare"])
    parser.add_argument("--knowledge", type=Path)
    parser.add_argument("--erp", type=Path)
    parser.add_argument("--odw", type=Path)
    args = parser.parse_args()
    Path("var/assist").mkdir(parents=True, exist_ok=True)
    if args.action == "compare":
        if not args.erp or not args.odw:
            parser.error("compare needs --erp and --odw")
        out = Path("var/assist/compare.sql")
        out.write_text(
            compare_sql(
                args.erp.read_text(encoding="utf-8-sig"), args.odw.read_text(encoding="utf-8-sig")
            ),
            encoding="utf-8",
        )
        print(f"Wrote {out}. Run it in Oracle; the last two counts should be 0.")
        return
    if not args.knowledge:
        parser.error("learn needs --knowledge")
    found, skipped = learn(load_knowledge(args.knowledge)["definitions"])
    out = Path("var/assist/learned_mappings.csv")
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["SOURCE_TABLE_NAME", "SOURCE_COLUMN", "TABLE_NAME", "COLUMN_NAME"])
        writer.writerows(found)
    print(f"{len(found)} suggestions in {out}; review before using them.")
    print("\n".join(skipped))


if __name__ == "__main__":
    main()
