import shutil
from pathlib import Path

import pytest

from backend.app.assist.engine import Engine, split_units
from backend.app.assist.llm import ManualProvider

EXAMPLES = Path("examples/assist")
QUERY = (EXAMPLES / "demo.sql").read_text()
GOOD = (
    "SELECT d.wip_entity_id, d.job_no FROM demo_job_dim d "
    "WHERE d.job_no = NVL(:p_job_number, d.job_no)"
)


class Fake:
    name, context = "fake", 8192

    def __init__(self, *replies):
        self.replies = list(replies)

    def complete(self, system, prompt):
        return self.replies.pop(0), 100


def engine(tmp_path, provider):
    folder = tmp_path / "knowledge"
    if not folder.exists():
        shutil.copytree(EXAMPLES, folder)
        (folder / "column_mappings.csv").unlink()  # force the model path
    return Engine(folder, provider, tmp_path / "cache")


def test_only_units_with_erp_tables_call_the_model(tmp_path):
    result = engine(tmp_path, Fake(GOOD)).convert(QUERY)
    assert result["model_calls"] == 1
    assert [u["source"] for u in result["units"]] == ["fake", "unchanged"]
    assert result["status"] == "review_required"


def test_second_run_uses_the_cache(tmp_path):
    engine(tmp_path, Fake(GOOD)).convert(QUERY)
    again = engine(tmp_path, Fake()).convert(QUERY)
    assert again["model_calls"] == 0
    assert again["units"][0]["source"] == "cache"


def test_bad_draft_gets_one_repair(tmp_path):
    bad = "SELECT x.a FROM invented x"
    result = engine(tmp_path, Fake(bad, GOOD)).convert(QUERY)
    assert result["model_calls"] == 2
    assert not result["units"][0]["issues"]


def test_unmapped_table_asks_without_calling_the_model(tmp_path):
    result = engine(tmp_path, Fake()).convert("SELECT 1 FROM apps.unknown_t")
    assert result["status"] == "needs_input"
    assert result["model_calls"] == 0


def test_approved_query_is_reused(tmp_path):
    first = engine(tmp_path, Fake(GOOD))
    first.approve(QUERY, first.convert(QUERY)["sql"].replace("WITH", "WITH", 1))
    assert engine(tmp_path, Fake()).convert(QUERY)["status"] == "approved"


def test_manual_provider_waits_for_the_reply(tmp_path):
    result = engine(tmp_path, ManualProvider(tmp_path / "manual")).convert(QUERY)
    assert result["status"] == "failed_checks"
    assert list((tmp_path / "manual").glob("*.prompt.md"))


def test_two_statements_are_refused():
    with pytest.raises(ValueError):
        split_units("SELECT 1 FROM dual; DELETE FROM x")
