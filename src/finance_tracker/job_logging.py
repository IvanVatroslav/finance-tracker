"""Logging for the Cloud Run jobs: one JSON object per line on Cloud Run, plain text elsewhere.

Cloud Run parses a JSON line on stdout into jsonPayload; `severity` becomes the entry's severity
and `message` its display text (https://docs.cloud.google.com/run/docs/logging, "Write structured
logs"). A traceback goes into `stack_trace`, which Error Reporting reads first
(https://docs.cloud.google.com/error-reporting/docs/formatting-error-messages). Fields passed
with `extra=` (account_id, reason, status, provider_code, duration_ms) land next to the message,
so an alert or a query can filter on jsonPayload.reason. CLOUD_RUN_JOB is set by Cloud Run in
every job container (https://docs.cloud.google.com/run/docs/container-contract#jobs-env-vars).
"""

from __future__ import annotations

import json
import logging
import os
import sys

PLAIN_FORMAT = "%(levelname)s %(name)s %(message)s"
# what every LogRecord carries; anything else on a record came in through extra=
_RECORD_FIELDS = set(logging.makeLogRecord({}).__dict__) | {"message", "asctime", "taskName"}


class CloudRunFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "severity": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
        }
        entry.update({k: v for k, v in record.__dict__.items() if k not in _RECORD_FIELDS})
        if record.exc_info:
            entry["stack_trace"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False, default=str)


def _log_uncaught(exc_type, exc, traceback) -> None:
    """An exception that ends the job is one ERROR entry with its traceback, not stderr text."""
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc, traceback)
        return
    logging.getLogger("job").critical("job crashed", exc_info=(exc_type, exc, traceback))


def configure_job_logging() -> None:
    """Called first in every job's main()."""
    if not os.environ.get("CLOUD_RUN_JOB"):
        logging.basicConfig(level=logging.INFO, format=PLAIN_FORMAT)
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(CloudRunFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    sys.excepthook = _log_uncaught
