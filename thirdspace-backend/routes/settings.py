from fastapi import APIRouter, Depends, HTTPException

from db import users_collection
from models.schemas import SettingsUpdate
from services.account_service import delete_account_data
from services.auth_service import current_user_id
from services.rate_limit_service import rate_limit

router = APIRouter()

DEFAULTS = {"locationPaused": False, "messagePolicy": "everyone", "showActivity": True}


def _read_settings(user_id: str) -> dict:
    profile = users_collection.find_one({"userId": user_id}, {"settings": 1})
    if profile is None:
        raise HTTPException(status_code=404, detail="Complete onboarding first")
    stored = profile.get("settings") or {}
    return {key: stored.get(key, default) for key, default in DEFAULTS.items()}


@router.get("/me/settings")
def get_my_settings(me: str = Depends(current_user_id)):
    return _read_settings(me)


@router.put("/me/settings", dependencies=[Depends(rate_limit("settings", 30, 600))])
def update_my_settings(body: SettingsUpdate, me: str = Depends(current_user_id)):
    changes = body.model_dump(exclude_none=True)

    if changes:
        update = {"$set": {f"settings.{key}": value for key, value in changes.items()}}
        if changes.get("locationPaused") is True:
            # Pausing removes your stored position, so you can't be found while paused
            update["$unset"] = {"location": "", "locationUpdatedAt": ""}

        result = users_collection.update_one({"userId": me}, update)
        if result.matched_count == 0:
            raise HTTPException(status_code=404, detail="Complete onboarding first")

    return _read_settings(me)


@router.delete("/me/account", dependencies=[Depends(rate_limit("delete-account", 3, 3600))])
def delete_my_account(me: str = Depends(current_user_id)):
    delete_account_data(me)
    return {"deleted": True}