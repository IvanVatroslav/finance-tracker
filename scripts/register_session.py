"""Register the accounts of a saved POST /sessions response in core.accounts.

    uv run python scripts/register_session.py path/to/session.json owner@gmail.com

Used after a manual consent flow; the app's /callback does the same automatically for the
signed-in user. The email is only used to derive the user_id.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from google.cloud import bigquery

from finance_tracker.accounts import register_session
from finance_tracker.app.auth import user_id_for
from finance_tracker.settings import Settings


def main(path: str, email: str) -> None:
    settings = Settings.from_env()
    session = json.loads(Path(path).read_text(encoding="utf-8"))
    bq = bigquery.Client(project=settings.project, location=settings.bq_location)
    for account in register_session(bq, settings.project, session, user_id_for(email)):
        print(
            account.account_id,
            account.currency,
            account.product,
            "valid until",
            account.consent_valid_until,
        )


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
