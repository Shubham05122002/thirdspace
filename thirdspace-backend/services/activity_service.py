import logging
from datetime import datetime, timedelta, timezone

from fastapi import Depends

from db import users_collection
from services.auth_service import current_user_id

log = logging.getLogger(__name__)

THROTTLE = timedelta(minutes=5)


def touch_active(user_id: str) -> None:
    """Record that this user is around. Skips the write if it was done in the last 5 minutes.
    No upsert: someone without a profile must not get a bare document."""
    now = datetime.now(timezone.utc)
    users_collection.update_one(
        {
            "userId": user_id,
            "$or": [
                {"lastActiveAt": {"$lt": now - THROTTLE}},
                {"lastActiveAt": {"$exists": False}},
            ],
        },
        {"$set": {"lastActiveAt": now}},
    )


def mark_active(me: str = Depends(current_user_id)) -> None:
    """Route dependency. A presence update must never break the request it rides on."""
    try:
        touch_active(me)
    except Exception:
        log.exception("Could not record activity for %s", me)


def activity_label(profile) -> str | None:
    """A deliberately coarse hint, or None. Returns None if the person turned it off."""
    if not profile:
        return None
    if (profile.get("settings") or {}).get("showActivity") is False:
        return None

    seen = profile.get("lastActiveAt")
    if not seen:
        return None
    if seen.tzinfo is None:
        seen = seen.replace(tzinfo=timezone.utc)

    age = datetime.now(timezone.utc) - seen
    if age < timedelta(hours=24):
        return "Active today"
    if age < timedelta(days=7):
        return "Active this week"
    return None