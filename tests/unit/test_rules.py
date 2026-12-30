from pathlib import Path

from backend.app.assist.core import load_knowledge
from backend.app.assist.engine import Engine
from backend.app.assist.lineage import learn
from backend.app.assist.rules import rewrite
from backend.app.assist.tools import compare_sql

EXAMPLES = Path("examples/assist")


class NoModel:
    name, context = "none", 8192

    def complete(self, system, prompt):
        raise AssertionError("the model must not be called")


def test_demo_converts_without_the_model(tmp_path):
    result = Engine(EXAMPLES, NoModel(), tmp_path).convert((EXAMPLES / "demo.sql").read_text())
    assert result["model_calls"] == 0
    assert result["units"][0]["source"] == "rules"
    assert "d.job_no" not in result["sql"]
    assert "we.job_no job_no" in result["sql"]
    assert "apps." not in result["sql"]


def test_renamed_output_keeps_its_old_name():
    knowledge = load_knowledge(EXAMPLES)
    sql = rewrite("SELECT we.wip_entity_name FROM apps.wip_entities we", knowledge)
    assert sql == "SELECT we.job_no wip_entity_name FROM demo_job_dim we"


def test_uncovered_names_are_left_to_the_model():
    knowledge = load_knowledge(EXAMPLES)
    assert rewrite("SELECT we.status FROM apps.wip_entities we", knowledge) is None
    assert rewrite("SELECT status FROM apps.wip_entities we", knowledge) is None


def test_learns_direct_copies_only():
    code = {"p.sql": "INSERT INTO t (a, b) SELECT x.c, NVL(x.d, 0) FROM apps.src x;"}
    found, skipped = learn(code)
    assert found == [("src", "c", "t", "a")]
    assert "t.b is calculated" in skipped[0]


def test_compare_sql_checks_both_directions():
    sql = compare_sql("SELECT 1 FROM dual;", "SELECT 2 FROM dual")
    assert sql.count("MINUS") == 2 and "only_in_odw" in sql
