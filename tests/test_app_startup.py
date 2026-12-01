"""A cold Cloud Run instance serves the PWA shell before any API call, so the app module must
import without the heavy Google SDKs; they load on the first request that needs them."""

import subprocess
import sys

HEAVY_MODULES = ("google.cloud.bigquery", "google.cloud.storage", "google.cloud.run_v2", "pandas")


def test_app_import_leaves_heavy_sdks_unloaded():
    probe = (
        "import sys, finance_tracker.app.main; "
        f"print(','.join(m for m in {HEAVY_MODULES!r} if m in sys.modules))"
    )
    completed = subprocess.run(
        [sys.executable, "-c", probe], capture_output=True, text=True, check=True
    )
    assert completed.stdout.strip() == ""
