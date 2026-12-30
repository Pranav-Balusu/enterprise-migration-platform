"""prepare: assess a query and write the drafting request. check: verify the result."""

import argparse
from pathlib import Path

from .core import assess, build_prompt, check, load_knowledge


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "check"])
    parser.add_argument("--knowledge", type=Path, required=True)
    parser.add_argument("--sql", type=Path, required=True)
    parser.add_argument("--answers", type=Path)
    args = parser.parse_args()
    knowledge = load_knowledge(args.knowledge)
    sql = args.sql.read_text(encoding="utf-8-sig")

    if args.action == "check":
        issues = check(sql, knowledge)
        for issue in issues:
            print(issue)
        print("VERIFY MANUALLY" if issues else "All checked names exist. Now compare results.")
        raise SystemExit(1 if issues else 0)

    for item in assess(sql, knowledge):
        print(f"{item['confidence']:>6}  {item['source']}  {item['question']}")
    answers = args.answers.read_text(encoding="utf-8-sig") if args.answers else ""
    out = Path("var/assist/prompt.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_prompt(sql, knowledge, answers), encoding="utf-8")
    print(f"Wrote {out}. It contains company metadata; share only where approved.")


if __name__ == "__main__":
    main()
