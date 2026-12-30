"""Convert: python -m backend.app.assist.run --knowledge FOLDER --query FILE"""

import argparse
from pathlib import Path

from .engine import Engine
from .llm import provider_from_env


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--knowledge", type=Path, required=True)
    parser.add_argument("--query", type=Path, required=True)
    parser.add_argument("--answer", action="append", default=[], help="erp_table=odw_table")
    parser.add_argument("--approve", type=Path, help="your verified SQL file")
    args = parser.parse_args()
    engine = Engine(args.knowledge, provider_from_env(), Path("var/assist/cache"))
    if args.answer:
        engine.answer(dict(item.split("=", 1) for item in args.answer))
    query = args.query.read_text(encoding="utf-8-sig")
    if args.approve:
        engine.approve(query, args.approve.read_text(encoding="utf-8-sig"))
        print("Approved. This query will now be answered without the model.")
        return
    result = engine.convert(query)
    print(f"status: {result['status']}  model calls: {result['model_calls']}  "
          f"tokens: {result['tokens']}")
    for question in result["questions"]:
        print(f"  ? {question['question']}")
    for unit in result["units"]:
        print(f"  {unit['name']}: {unit['source']}, {unit['confidence']}")
        for issue in unit["issues"]:
            print(f"      {issue}")
    if result["sql"]:
        out = Path("var/assist/result.sql")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(result["sql"], encoding="utf-8")
        print(f"Draft written to {out}. Verify it before use.")


if __name__ == "__main__":
    main()
