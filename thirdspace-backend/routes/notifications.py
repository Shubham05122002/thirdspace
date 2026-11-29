from fastapi import APIRouter, Depends

from services.auth_service import current_user_id
from services.notification_service import clear_all, list_for, mark_all_read, unread_count

router = APIRouter()


@router.get("/me/notifications")
def get_notifications(me: str = Depends(current_user_id)):
    return {"notifications": list_for(me), "unread": unread_count(me)}


@router.get("/me/notifications/unread")
def get_unread(me: str = Depends(current_user_id)):
    return {"unread": unread_count(me)}


@router.put("/me/notifications/read")
def read_all(me: str = Depends(current_user_id)):
    mark_all_read(me)
    return {"unread": 0}


@router.delete("/me/notifications")
def clear_notifications(me: str = Depends(current_user_id)):
    clear_all(me)
    return {"cleared": True}