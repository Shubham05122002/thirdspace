from fastapi import APIRouter, Depends, HTTPException, Query

from db import users_collection
from services.activity_service import activity_label
from services.auth_service import current_user_id
from services.hide_service import hidden_ids
from services.location_service import MAX_RADIUS_M, MIN_RADIUS_M
from services.matching_service import recommend

router = APIRouter()

RESULT_LIMIT = 20
OVERFETCH = 3  # rank extra people so hiding a few doesn't leave the list short


@router.get("/me/recommendations")
def get_my_recommendations(
    radius: int = Query(1000, ge=MIN_RADIUS_M, le=MAX_RADIUS_M),
    me: str = Depends(current_user_id),
):
    results = recommend(me, radius, limit=RESULT_LIMIT * OVERFETCH)
    if results is None:
        raise HTTPException(status_code=400, detail="Share your location first")

    hidden = hidden_ids(me)
    results = [r for r in results if r["userId"] not in hidden][:RESULT_LIMIT]

    profiles = {
        u["userId"]: u
        for u in users_collection.find(
            {"userId": {"$in": [r["userId"] for r in results]}},
            {"_id": 0, "userId": 1, "lastActiveAt": 1, "settings": 1},
        )
    }
    for r in results:
        r["activity"] = activity_label(profiles.get(r["userId"]))

    return {"radius": radius, "recommendations": results}