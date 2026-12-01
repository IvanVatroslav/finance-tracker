"""Savings goals measured from the net worth."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from finance_tracker.app.auth import Caller
from finance_tracker.app.deps import caller, get_stores
from finance_tracker.clock import today_in_zagreb

router = APIRouter()


@router.get("/api/goals")
def goals(identity: Caller = Depends(caller)) -> dict:
    """Savings goals with progress, the net worth (bank + broker) and the 3-month pace."""
    return get_stores().goals.goals(identity.user_id, today_in_zagreb())


class GoalBody(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    target_amount: float = Field(gt=0, lt=10_000_000)
    deadline: date


def _goal_body(body: GoalBody) -> GoalBody:
    if body.deadline < today_in_zagreb():
        raise HTTPException(status_code=422, detail="deadline is in the past")
    return body.model_copy(update={"name": body.name.strip() or "Cilj"})


@router.post("/api/goals")
def add_goal(body: GoalBody, identity: Caller = Depends(caller)) -> dict:
    """A goal measured from today's net worth: "5.000 more than now, by June"."""
    checked_goal = _goal_body(body)
    stores = get_stores()
    if len(stores.snapshots.snapshot(identity.user_id).goals) >= 20:
        raise HTTPException(status_code=409, detail="at most 20 goals")
    goal_id = stores.goals.add_goal(
        identity.user_id, checked_goal.name, checked_goal.target_amount, checked_goal.deadline
    )
    if goal_id is None:
        raise HTTPException(status_code=409, detail="no bank balance yet to measure from")
    return stores.goals.goals(identity.user_id, today_in_zagreb())


@router.put("/api/goals/{goal_id}")
def update_goal(goal_id: str, body: GoalBody, identity: Caller = Depends(caller)) -> dict:
    checked_goal = _goal_body(body)
    stores = get_stores()
    if not stores.goals.update_goal(
        identity.user_id,
        goal_id,
        checked_goal.name,
        checked_goal.target_amount,
        checked_goal.deadline,
    ):
        raise HTTPException(status_code=404, detail="no such goal")
    return stores.goals.goals(identity.user_id, today_in_zagreb())


@router.delete("/api/goals/{goal_id}")
def delete_goal(goal_id: str, identity: Caller = Depends(caller)) -> dict:
    stores = get_stores()
    if not stores.goals.delete_goal(identity.user_id, goal_id):
        raise HTTPException(status_code=404, detail="no such goal")
    return stores.goals.goals(identity.user_id, today_in_zagreb())
