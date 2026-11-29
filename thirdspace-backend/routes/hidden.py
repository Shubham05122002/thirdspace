from fastapi import APIRouter, Depends, HTTPException

from services.auth_service import current_user_id
from services.follow_service import user_exists
from services.hide_service import hide, list_hidden, unhide
from services.rate_limit_service import rate_limit

router = APIRouter()


@router.get("/me/hidden")
def get_hidden(me: str = Depends(current_user_id)):
    return {"hidden": list_hidden(me)}


@router.put("/me/hidden/{user_id}", dependencies=[Depends(rate_limit("hide", 60, 600))])
def hide_user(user_id: str, me: str = Depends(current_user_id)):
    if user_id == me:
        raise HTTPException(status_code=400, detail="You cannot hide yourself")
    if not user_exists(me):
        raise HTTPException(status_code=403, detail="Complete onboarding first")
    if not user_exists(user_id):
        raise HTTPException(status_code=404, detail="User not found")
    if not hide(me, user_id):
        raise HTTPException(
            status_code=400,
            detail="You’ve hidden the maximum number of people. Unhide someone first.",
        )
    return {"hidden": True}


@router.delete("/me/hidden/{user_id}")
def unhide_user(user_id: str, me: str = Depends(current_user_id)):
    unhide(me, user_id)
    return {"hidden": False}