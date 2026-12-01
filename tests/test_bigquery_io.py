"""query_rows types each keyword by its value; a bool must never become INT64."""

from datetime import date

from finance_tracker.bigquery_io import query_rows


class _FakeClient:
    def __init__(self, rows):
        self.rows = rows
        self.params = None

    def query(self, sql, job_config):
        self.params = {p.name: (p.type_, p.value) for p in job_config.query_parameters}
        return self

    def result(self):
        return self.rows


def test_parameters_are_typed_by_value():
    bq = _FakeClient([])
    query_rows(
        bq,
        "select 1",
        month=date(2026, 9, 1),
        year=2025,
        user_id="u1",
        flag=True,
    )
    assert bq.params == {
        "month": ("DATE", date(2026, 9, 1)),
        "year": ("INT64", 2025),
        "user_id": ("STRING", "u1"),
        "flag": ("STRING", True),
    }


def test_rows_come_back_as_plain_dicts():
    assert query_rows(_FakeClient([{"a": 1}, {"a": 2}]), "select a") == [{"a": 1}, {"a": 2}]
