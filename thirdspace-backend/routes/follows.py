from fastapi import APIRouter, Depends, HTTPException, Query

from db import users_collection
from services.auth_service import current_user_id
from services.block_service import blocked_between
from services.chat_service import is_blocked_by
from services.follow_service import (
    MAX_PAGE,
    counts,
    follow,
    is_following,
    list_connections,
    unfollow,
    user_exists,
)
from services.rate_limit_service import rate_limit
from services.user_service import name_of
from services.notification_service import notify

router = APIRouter()


@router.get("/users/{user_id}/public")
def get_public_profile(user_id: str, me: str = Depends(current_user_id)):
    """What anyone may see about a person. No email, scores, or location."""
    profile = users_collection.find_one(
        {"userId": user_id}, {"_id": 0, "username": 1, "bio": 1, "interests": 1}
    )
    # Someone who blocked you looks like they do not exist. (The blocker may still open the
    # profile of the person they blocked, so they can see "isBlocked" and unblock.)
    if not profile or is_blocked_by(user_id, me):
        raise HTTPException(status_code=404, detail="User not found")

    return {
        "userId": user_id,
        "displayName": name_of(profile),
        "bio": profile.get("bio", ""),
        "interests": profile.get("interests", []),
        "isSelf": user_id == me,
        "isFollowing": is_following(me, user_id),
        "followsYou": is_following(user_id, me),
        "isBlocked": is_blocked_by(me, user_id),
        **counts(user_id),
    }


@router.put("/users/{user_id}/follow", dependencies=[Depends(rate_limit("follow", 60, 600))])
def follow_user(user_id: str, me: str = Depends(current_user_id)):
    if user_id == me:
        raise HTTPException(status_code=400, detail="You cannot follow yourself")
    if not user_exists(me):
        raise HTTPException(status_code=403, detail="Complete onboarding first")
    if not user_exists(user_id) or blocked_between(me, [user_id]):
        raise HTTPException(status_code=404, detail="User not found")

    follow(me, user_id)
    notify(user_id, "follow", me)
    return {"isFollowing": True, **counts(user_id)}

@router.delete("/users/{user_id}/follow")
def unfollow_user(user_id: str, me: str = Depends(current_user_id)):
    unfollow(me, user_id)
    return {"isFollowing": False, **counts(user_id)}


@router.get("/users/{user_id}/followers")
def get_followers(
    user_id: str,
    limit: int = Query(MAX_PAGE, ge=1, le=MAX_PAGE),
    skip: int = Query(0, ge=0),
    me: str = Depends(current_user_id),
):
    if is_blocked_by(user_id, me):
        raise HTTPException(status_code=404, detail="User not found")
    return {"users": list_connections(user_id, "followers", me, limit, skip)}


@router.get("/users/{user_id}/following")
def get_following(
    user_id: str,
    limit: int = Query(MAX_PAGE, ge=1, le=MAX_PAGE),
    skip: int = Query(0, ge=0),
    me: str = Depends(current_user_id),
):
    if is_blocked_by(user_id, me):
        raise HTTPException(status_code=404, detail="User not found")
    return {"users": list_connections(user_id, "following", me, limit, skip)}