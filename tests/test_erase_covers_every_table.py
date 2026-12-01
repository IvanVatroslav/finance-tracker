"""GDPR art. 17: every table that stores a user's rows must be in the erase job.

The terraform files are the source of truth for what exists, so this reads them instead of a
hand-kept list: add a table with a user_id and this fails until erase deletes from it.
"""

import re
from pathlib import Path

from finance_tracker.app.erase import erase

TERRAFORM = Path(__file__).resolve().parents[1] / "infra" / "terraform"

# rows shared by every user by design (the seeded taxonomy and the merchant classifications)
SHARED = {"core.categories", "core.merchants", "core.merchant_rules"}
# no user_id column: the rows are reached through core.accounts or through the payload
BY_OTHER_KEY = {"raw.eb_transactions", "raw.eb_balances", "raw.csv_transactions"}


def _terraform_text() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(TERRAFORM.glob("*.tf")))


def _schema_locals(text: str) -> dict[str, str]:
    return {
        name: body
        for name, body in re.findall(
            r"(\w+_schema)\s*=\s*jsonencode\(\[(.*?)\n  \]\)", text, re.DOTALL
        )
    }


def _tables(text: str) -> dict[str, str]:
    """{"core.accounts": "<schema text>"} for every google_bigquery_table in the config."""
    locals_ = _schema_locals(text)
    out = {}
    for block in re.split(r'\nresource\s+"', text):
        if not block.startswith("google_bigquery_table"):
            continue
        dataset = re.search(r'ds\["(\w+)"\]', block)
        table = re.search(r'table_id\s*=\s*"([\w-]+)"', block)
        if not dataset or not table:
            continue
        inline = re.search(r"schema\s*=\s*jsonencode\(\[(.*?)\n  \]\)", block, re.DOTALL)
        ref = re.search(r"schema\s*=\s*local\.(\w+_schema)", block)
        schema = inline.group(1) if inline else locals_.get(ref.group(1), "") if ref else ""
        out[f"{dataset.group(1)}.{table.group(1)}"] = schema
    return out


class _Job:
    num_dml_affected_rows = 0

    def result(self):
        return []


class _CollectingBQ:
    def __init__(self):
        self.sql = []

    def query(self, sql, job_config=None):
        self.sql.append(sql)
        return _Job()


def _erase_targets(monkeypatch) -> str:
    """Every statement erase() runs; the key lives in Secret Manager, not in a table."""
    monkeypatch.setattr("finance_tracker.brokers.forget_key", lambda project, user_id: None)
    bq = _CollectingBQ()
    erase(bq, "p", "u1", landing_bucket=None)
    return "\n".join(bq.sql)


def test_the_terraform_config_is_readable():
    tables = _tables(_terraform_text())
    assert "core.accounts" in tables and "user_id" in tables["core.accounts"]
    assert len(tables) >= 15, tables.keys()


def test_every_table_with_a_user_id_is_erased(monkeypatch):
    deleted = _erase_targets(monkeypatch)
    missing = [
        name
        for name, schema in _tables(_terraform_text()).items()
        if '"user_id"' in schema and name not in SHARED and f".{name}`" not in deleted
    ]
    assert missing == [], f"erase does not delete from {missing}"


def test_the_tables_keyed_by_something_else_are_erased_too(monkeypatch):
    deleted = _erase_targets(monkeypatch)
    for name in BY_OTHER_KEY:
        assert f".{name}`" in deleted, f"erase does not delete from {name}"
