from fastapi import APIRouter, Depends, HTTPException

from models.schemas import LocationUpdate
from services.auth_service import current_user_id
from services.location_service import clear_location, save_location
from services.rate_limit_service import rate_limit

router = APIRouter()


@router.put("/me/location", dependencies=[Depends(rate_limit("location", 30, 600))])
def update_my_location(body: LocationUpdate, me: str = Depends(current_user_id)):
    result = save_location(me, body.lat, body.lng)
    if result == "no_profile":
        raise HTTPException(
            status_code=404,
            detail="Complete onboarding before sharing your location",
        )
    if result == "paused":
        raise HTTPException(
            status_code=403,
            detail="Location sharing is paused. Turn it back on in Settings.",
        )
    return {"saved": True}


@router.delete("/me/location")
def clear_my_location(me: str = Depends(current_user_id)):
    clear_location(me)
    return {"cleared": True}