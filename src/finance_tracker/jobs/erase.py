"""erase job: delete one user's data everywhere (GDPR art. 17, BACKLOG security 4).

Its own job because the app is deliberately read-only on staging and the marts; the app starts
it with FT_ERASE_USER (the caller's own user_id, after the app checked the typed e-mail) and the
job deletes rows and the recap objects. Logs counts only, never an e-mail or an id.
"""

from __future__ import annotations

import json
import logging
import os

from google.cloud import bigquery

from finance_tracker.app.erase import erase
from finance_tracker.job_logging import configure_job_logging
from finance_tracker.settings import Settings

log = logging.getLogger("erase")


def main() -> None:
    configure_job_logging()
    user_id = os.environ.get("FT_ERASE_USER")
    if not user_id:
        raise SystemExit("FT_ERASE_USER is required")
    settings = Settings.from_env()
    bq = bigquery.Client(project=settings.project, location=settings.bq_location)
    deleted = erase(bq, settings.project, user_id, settings.landing_bucket)
    log.info("erase %s", json.dumps({"tables": len(deleted), "rows": sum(deleted.values())}))


if __name__ == "__main__":
    main()
