"""FastAPI app: /api/* for the PWA, /callback for Enable Banking, static files for the rest."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from finance_tracker.app.routes import (
    accounts,
    ask,
    categories,
    events,
    goals,
    investments,
    me,
    reads,
    recaps,
    session,
    settlements,
    transactions,
)

STATIC_DIR = Path(os.environ.get("STATIC_DIR", Path(__file__).parent / "static"))

app = FastAPI(title="Financier", docs_url=None, redoc_url=None, openapi_url=None)

for module in (
    session,
    me,
    reads,
    categories,
    goals,
    settlements,
    ask,
    transactions,
    accounts,
    recaps,
    investments,
    events,
):
    app.include_router(module.router)


# ---- static PWA ------------------------------------------------------------------------------

# after every router, so the catch-all never shadows /api or /callback
if STATIC_DIR.is_dir():
    app.mount("/_app", StaticFiles(directory=STATIC_DIR / "_app"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        candidate = STATIC_DIR / path
        if path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(STATIC_DIR / "index.html")
