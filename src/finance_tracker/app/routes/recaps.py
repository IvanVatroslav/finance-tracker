"""Monthly recaps, the Godišnji pregled, the weekly verdict, and writing them on demand."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from finance_tracker.app.auth import Caller
from finance_tracker.app.deps import (
    caller,
    get_settings,
    get_stores,
    parse_month,
    parse_year,
)
from finance_tracker.cloud_run import start_job

router = APIRouter()


@router.get("/api/recaps")
def recaps(identity: Caller = Depends(caller)) -> list[dict]:
    """Every version, newest first within a month."""
    return get_stores().recaps.recaps(identity.user_id)


@router.get("/api/verdict")
def weekly_verdict(identity: Caller = Depends(caller)) -> dict | None:
    """Pregled's "Prošli tjedan" line: the newest weekly verdict, null until one is written."""
    return get_stores().recaps.latest_verdict(identity.user_id)


@router.get("/api/years")
def years(identity: Caller = Depends(caller)) -> list[dict]:
    """Years with spending, newest first, and which already have a Godišnji pregled."""
    return get_stores().recaps.years(identity.user_id)


@router.get("/api/years/{year}")
def year_story(year: int, identity: Caller = Depends(caller)) -> dict:
    """The newest Godišnji pregled for a year; {"story": null} while none is written."""
    return {"story": get_stores().recaps.year_story(identity.user_id, parse_year(year))}


@router.post("/api/years/{year}/story")
def write_year_story(year: int, identity: Caller = Depends(caller)) -> dict:
    """Write the year's story now (the recap job, one user); takes about a minute."""
    settings = get_settings()
    env = {"FT_RECAP_YEAR": str(parse_year(year)), "FT_RECAP_USER": identity.user_id}
    return {"execution": start_job(settings.project, settings.region, "recap", env), "year": year}


@router.post("/api/recaps/{month}/regenerate")
def regenerate_recap(month: str, identity: Caller = Depends(caller)) -> dict:
    """Write a new version of one month's recap for the caller (the recap job, one user)."""
    month_start = parse_month(month)
    settings = get_settings()
    env = {
        "FT_RECAP_MONTH": month_start.strftime("%Y-%m"),
        "FT_RECAP_FORCE": "1",
        "FT_RECAP_USER": identity.user_id,
    }
    execution = start_job(settings.project, settings.region, "recap", env)
    get_stores().core.cache.clear()
    return {"execution": execution, "month": env["FT_RECAP_MONTH"]}
