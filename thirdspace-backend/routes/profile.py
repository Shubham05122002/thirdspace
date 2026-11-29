from datetime import datetime, timezone
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pymongo.errors import DuplicateKeyError

from db import users_collection
from models.schemas import BioUpdate, InterestsUpdate, ProfileCreate, UsernameSet
from services.auth_service import CurrentUser, current_user, current_user_id
from services.personality_service import score_bfi10
from services.rate_limit_service import rate_limit
from services.similarity_service import refresh_user_vector_safe
from services.tags_service import normalize_tags
from services.user_service import validate_username
from services.bio_service import refresh_bio_tags_safe
from services.activity_service import mark_active

router = APIRouter()

MIN_INTERESTS = 3


def _clean_interests(raw: list[str]) -> list[str]:
    cleaned = sorted(normalize_tags(raw))
    if len(cleaned) < MIN_INTERESTS:
        raise HTTPException(
            status_code=422,
            detail=f"Pick at least {MIN_INTERESTS} different interests",
        )
    return cleaned


@router.get("/me/profile", dependencies=[Depends(mark_active)])
def get_my_profile(me: str = Depends(current_user_id)):
    profile = users_collection.find_one({"userId": me})
    if not profile:
        return {"onboarded": False}
    return {
        "onboarded": True,
        "username": profile.get("username"),
        "bio": profile.get("bio", ""),
        "scores": profile.get("scores"),
        "interests": profile.get("interests", []),
    }


@router.post("/me/profile")
def save_my_profile(
    body: ProfileCreate,
    background_tasks: BackgroundTasks,
    user: CurrentUser = Depends(current_user),
):
    scores = score_bfi10(body.answers)
    interests = _clean_interests(body.interests)

    users_collection.update_one(
        {"userId": user.uid},
        {"$set": {
            "userId": user.uid,
            "email": user.email or "",
            "answers": body.answers,
            "scores": scores,
            "interests": interests,
            "onboardedAt": datetime.now(timezone.utc),
        }},
        upsert=True,
    )

    background_tasks.add_task(refresh_user_vector_safe, user.uid)
    return {"onboarded": True, "scores": scores, "interests": interests}


@router.put("/me/interests")
def update_my_interests(
    body: InterestsUpdate,
    background_tasks: BackgroundTasks,
    me: str = Depends(current_user_id),
):
    interests = _clean_interests(body.interests)

    # No upsert: a bare document would make /me/profile report onboarded=True
    result = users_collection.update_one({"userId": me}, {"$set": {"interests": interests}})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Complete onboarding first")

    background_tasks.add_task(refresh_user_vector_safe, me)
    return {"interests": interests}


@router.put("/me/username", dependencies=[Depends(rate_limit("username", 5, 86400))])
def set_my_username(body: UsernameSet, me: str = Depends(current_user_id)):
    try:
        username = validate_username(body.username)
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err))

    try:
        result = users_collection.update_one({"userId": me}, {"$set": {"username": username}})
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="That username is taken")

    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Complete onboarding first")
    return {"username": username}


@router.put("/me/bio", dependencies=[Depends(rate_limit("bio", 10, 3600))])
def set_my_bio(
    body: BioUpdate,
    background_tasks: BackgroundTasks,
    me: str = Depends(current_user_id),
):
    result = users_collection.update_one({"userId": me}, {"$set": {"bio": body.bio}})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Complete onboarding first")

    background_tasks.add_task(refresh_bio_tags_safe, me, body.bio)
    return {"bio": body.bio}