import logging
from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from db import chat_links_collection, notifications_collection
from services.user_service import FALLBACK_NAME, display_names

log = logging.getLogger(__name__)

MAX_LIST = 50


def _iso(dt):
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def _blocked_either_way(me: str, others: list) -> set:
    """People I blocked, plus people who blocked me."""
    i_blocked = {
        row["senderId"]
        for row in chat_links_collection.find(
            {"recipientId": me, "senderId": {"$in": others}, "status": "blocked"},
            {"senderId": 1},
        )
    }
    blocked_me = {
        row["recipientId"]
        for row in chat_links_collection.find(
            {"recipientId": {"$in": others}, "senderId": me, "status": "blocked"},
            {"recipientId": 1},
        )
    }
    return i_blocked | blocked_me


def notify(user_id: str, kind: str, actor_id: str, data: dict | None = None, key: str = "") -> None:
    """Record a notification for user_id. Never raises, because a notification
    must not be able to break the action that caused it.

    The same (recipient, kind, actor, key) is only ever recorded once, so
    unfollowing and following again doesn't notify twice."""
    try:
        if user_id == actor_id:
            return
        if _blocked_either_way(user_id, [actor_id]):
            return
        notifications_collection.insert_one({
            "userId": user_id,
            "type": kind,
            "actorId": actor_id,
            "key": key,
            "data": data or {},
            "createdAt": datetime.now(timezone.utc),
            "readAt": None,
        })
    except DuplicateKeyError:
        pass
    except Exception:
        log.exception("Could not create a %s notification for %s", kind, user_id)


def unread_count(me: str) -> int:
    return notifications_collection.count_documents({"userId": me, "readAt": None})


def list_for(me: str) -> list[dict]:
    rows = list(
        notifications_collection.find({"userId": me}).sort("createdAt", -1).limit(MAX_LIST)
    )
    if not rows:
        return []

    actor_ids = list({r["actorId"] for r in rows})
    blocked = _blocked_either_way(me, actor_ids)
    names = display_names(actor_ids)

    return [
        {
            "id": str(r["_id"]),
            "type": r["type"],
            "actorId": r["actorId"],
            "actorName": names.get(r["actorId"], FALLBACK_NAME),
            "data": r.get("data", {}),
            "createdAt": _iso(r["createdAt"]),
            "read": r.get("readAt") is not None,
        }
        for r in rows
        if r["actorId"] not in blocked
    ]


def mark_all_read(me: str) -> None:
    notifications_collection.update_many(
        {"userId": me, "readAt": None},
        {"$set": {"readAt": datetime.now(timezone.utc)}},
    )


def clear_all(me: str) -> None:
    notifications_collection.delete_many({"userId": me})