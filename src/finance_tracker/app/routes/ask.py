"""Pitaj svoje podatke: a question answered by one fixed query over the caller's rows."""

from __future__ import annotations

import json
import logging
import os

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from finance_tracker.app.auth import Caller
from finance_tracker.app.deps import caller, get_settings, get_stores
from finance_tracker.clock import today_in_zagreb

log = logging.getLogger("app")

router = APIRouter()


class AskBody(BaseModel):
    question: str = Field(min_length=3, max_length=200)


@router.post("/api/ask")
def ask(body: AskBody, identity: Caller = Depends(caller)) -> dict:
    """Pitaj svoje podatke: the model picks one fixed query, the app runs it on the caller's
    rows. {"plan": null} means no query fits ("ne znam")."""
    import httpx

    from finance_tracker import llm
    from finance_tracker.ask import questions

    stores = get_stores()
    model = os.environ.get("ASK_MODEL", questions.DEFAULT_MODEL)

    def complete(system: str, user: str) -> str:
        return llm.generate(
            get_settings().project,
            llm.Prompt(system, user, questions.SCHEMA),
            llm.ModelOptions(model, max_tokens=1024, timeout=30),
        )

    try:
        out, version = questions.ask(
            body.question,
            stores.snapshots.snapshot(identity.user_id).txns,
            stores.categories.categories(identity.user_id),
            today_in_zagreb(),
            complete,
        )
    except (httpx.HTTPError, RuntimeError, json.JSONDecodeError) as exc:
        log.exception("ask: the model did not answer")
        raise HTTPException(status_code=502, detail="the model did not answer") from exc
    # the question itself is never logged: it is the user's own words
    log.info("ask: %s (prompt %s)", (out["plan"] or {}).get("query", "none"), version)
    return out
