from backend.app.assist.core import assess, build_prompt, check

KNOWLEDGE = {
    "mappings": {"wip_entities": {"job_dim"}},
    "columns": {"job_dim": {"job_no": "varchar2"}},
    "definitions": {"v.sql": "create view v as select job_no from job_dim"},
}
QUERY = "SELECT we.wip_entity_name FROM apps.wip_entities we, apps.cst_cost_types c"


def test_unmapped_table_becomes_a_question():
    report = {i["source"]: i for i in assess(QUERY, KNOWLEDGE)}
    assert report["wip_entities"]["confidence"] == "high"
    assert report["cst_cost_types"]["confidence"] == "none"
    assert report["cst_cost_types"]["question"]


def test_prompt_includes_related_code():
    assert "### v.sql" in build_prompt(QUERY, KNOWLEDGE)


def test_check_accepts_known_names_and_ctes():
    sql = "WITH a AS (SELECT j.job_no FROM job_dim j) SELECT a.job_no FROM a"
    assert check(sql, KNOWLEDGE) == []


def test_check_finds_invented_names():
    issues = check("SELECT j.colour FROM job_dim j, ghost g -- from nothing", KNOWLEDGE)
    assert issues == ["unknown ODW table or view: ghost", "unknown column: j.colour"]
