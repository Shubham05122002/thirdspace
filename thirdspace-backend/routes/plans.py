from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query

from db import users_collection
from models.schemas import PlanCreate
from services.auth_service import current_user_id
from services.gemini_service import extract_hobbies
from services.location_service import MAX_RADIUS_M, MIN_RADIUS_M, has_fresh_location
from services.plan_service import (
    MAX_ACTIVE_PER_USER,
    MAX_RESULTS,
    as_utc,
    cancel,
    compute_expiry,
    count_active,
    insert_plan,
    join,
    leave,
    list_plans,
    membership_view,
    public_plan,
    validate_start,
)
from services.rate_limit_service import rate_limit

router = APIRouter()


def _require_username(me: str) -> str:
    profile = users_collection.find_one({"userId": me}, {"_id": 0, "username": 1})
    if not profile or not profile.get("username"):
        raise HTTPException(status_code=403, detail="Choose a username first")
    return profile["username"]


@router.post("/plans", dependencies=[Depends(rate_limit("plan", 5, 86400))])
def create_plan(body: PlanCreate, me: str = Depends(current_user_id)):
    username = _require_username(me)

    if not has_fresh_location(me):
        raise HTTPException(
            status_code=400,
            detail="Share your location first, so people nearby can see your plan",
        )

    now = datetime.now(timezone.utc)
    starts_at = as_utc(body.startsAt)
    if starts_at is not None:
        try:
            validate_start(starts_at, now)
        except ValueError as err:
            raise HTTPException(status_code=422, detail=str(err))

    if count_active(me) >= MAX_ACTIVE_PER_USER:
        raise HTTPException(
            status_code=400,
            detail=f"You can have {MAX_ACTIVE_PER_USER} active plans at a time. Cancel one to post another.",
        )

    tags = extract_hobbies(body.text)
    expires_at = compute_expiry(starts_at, body.duration, now)
    doc = insert_plan(me, body.text, tags, starts_at, expires_at, body.spots)

    return public_plan(doc, me, {me: username}, {}, set())


@router.get("/plans", dependencies=[Depends(rate_limit("plan-search", 120, 600))])
def get_nearby_plans(
    radius: int = Query(1000, ge=MIN_RADIUS_M, le=MAX_RADIUS_M),
    q: str | None = Query(None, max_length=60),
    flexible: bool = False,
    startsFrom: datetime | None = None,
    startsTo: datetime | None = None,
    openOnly: bool = False,
    matchOnly: bool = False,
    excludeMine: bool = False,
    limit: int = Query(MAX_RESULTS, ge=1, le=MAX_RESULTS),
    me: str = Depends(current_user_id),
):
    plans = list_plans(
        me,
        radius,
        q=q,
        flexible=flexible,
        starts_from=startsFrom,
        starts_to=startsTo,
        open_only=openOnly,
        match_only=matchOnly,
        exclude_mine=excludeMine,
        limit=limit,
    )
    if plans is None:
        raise HTTPException(status_code=400, detail="Share your location first")
    return {"plans": plans}


@router.put("/plans/{plan_id}/join", dependencies=[Depends(rate_limit("plan-join", 30, 600))])
def join_plan(plan_id: str, me: str = Depends(current_user_id)):
    _require_username(me)

    status, plan = join(me, plan_id)
    if status == "not_found":
        raise HTTPException(status_code=404, detail="This plan is no longer available")
    if status == "own_plan":
        raise HTTPException(status_code=400, detail="This is your own plan")
    if status == "full":
        raise HTTPException(status_code=409, detail="This plan is full")
    return membership_view(plan, me)


@router.delete("/plans/{plan_id}/join")
def leave_plan(plan_id: str, me: str = Depends(current_user_id)):
    plan = leave(me, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="This plan is no longer available")
    return membership_view(plan, me)


@router.delete("/plans/{plan_id}")
def cancel_plan(plan_id: str, me: str = Depends(current_user_id)):
    if not cancel(me, plan_id):
        raise HTTPException(status_code=404, detail="Plan not found")
    return {"cancelled": True}