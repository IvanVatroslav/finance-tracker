"""Job logs: one JSON object per line on Cloud Run (severity, message, extra fields, stack_trace),
plain text elsewhere."""

import json
import logging
import sys

import pytest

from finance_tracker.job_logging import CloudRunFormatter, configure_job_logging


def _record(level, message, *args, extra=None, exc_info=None):
    logger = logging.getLogger("ingest")
    record = logger.makeRecord("ingest", level, __file__, 1, message, args, exc_info, extra=extra)
    return CloudRunFormatter().format(record)


def test_a_line_is_one_json_object_with_severity_message_and_extra_fields():
    line = _record(
        logging.ERROR,
        "bank sync failed for %s",
        "pbz-7015",
        extra={"account_id": "pbz-7015", "reason": "bank_unavailable", "status": 500},
    )
    assert "\n" not in line
    entry = json.loads(line)
    assert entry["severity"] == "ERROR"
    assert entry["message"] == "bank sync failed for pbz-7015"
    assert entry["logger"] == "ingest"
    assert entry["reason"] == "bank_unavailable"
    assert entry["status"] == 500
    assert "args" not in entry and "levelno" not in entry  # record internals stay out


def test_an_exception_keeps_its_traceback_in_stack_trace():
    try:
        raise ValueError("transaction without entry_reference")
    except ValueError:
        line = _record(logging.ERROR, "ingest failed", exc_info=sys.exc_info())
    entry = json.loads(line)
    assert entry["message"] == "ingest failed"
    assert entry["stack_trace"].startswith("Traceback (most recent call last):")
    assert "ValueError: transaction without entry_reference" in entry["stack_trace"]


def test_values_json_cannot_hold_are_written_as_text():
    from datetime import date

    entry = json.loads(_record(logging.INFO, "since", extra={"since": date(2026, 9, 24)}))
    assert entry["since"] == "2026-09-24"


@pytest.fixture
def restored_logging():
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    root.handlers[:] = handlers
    root.setLevel(level)


def test_on_cloud_run_jobs_log_json_to_stdout(monkeypatch, capsys, restored_logging):
    monkeypatch.setenv("CLOUD_RUN_JOB", "ingest")
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)  # configure replaces it; undone after
    configure_job_logging()
    logging.getLogger("ingest").warning("consent expiring", extra={"account_id": "pbz-7015"})
    entry = json.loads(capsys.readouterr().out.strip())
    assert entry == {
        "severity": "WARNING",
        "message": "consent expiring",
        "logger": "ingest",
        "account_id": "pbz-7015",
    }


def test_elsewhere_the_format_stays_plain(monkeypatch, restored_logging):
    monkeypatch.delenv("CLOUD_RUN_JOB", raising=False)
    logging.getLogger().handlers.clear()
    configure_job_logging()
    [handler] = logging.getLogger().handlers
    assert not isinstance(handler.formatter, CloudRunFormatter)
    assert handler.formatter._fmt == "%(levelname)s %(name)s %(message)s"
