from datetime import datetime, timezone

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from db import (
    chat_links_collection,
    follows_collection,
    pending_messages_collection,
    users_collection,
    notifications_collection,
)
from services.user_service import name_of

PENDING_TTL_SECONDS = 7 * 24 * 60 * 60
MAX_REQUESTS_BEFORE_ACCEPT = 3
INBOX_BATCH = 100


def _iso(dt):
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def _status(decider_id: str, other_id: str):
    """How decider_id classifies other_id: 'accepted', 'blocked', 'request', or None.
    Stored as one link per (recipientId = decider, senderId = other)."""
    link = chat_links_collection.find_one(
        {"recipientId": decider_id, "senderId": other_id}, {"status": 1}
    )
    return link["status"] if link else None


def _is_mutual(a: str, b: str) -> bool:
    return follows_collection.count_documents({"$or": [
        {"followerId": a, "followeeId": b},
        {"followerId": b, "followeeId": a},
    ]}) == 2


def _accepts_new_chats(recipient_id: str, sender_id: str, their_view) -> bool:
    """Applies the recipient's 'who can message me' setting.
    Someone they already accepted can always keep writing."""
    if their_view == "accepted":
        return True

    profile = users_collection.find_one({"userId": recipient_id}, {"settings": 1}) or {}
    policy = (profile.get("settings") or {}).get("messagePolicy", "everyone")

    if policy == "nobody":
        return False
    if policy == "following":
        return follows_collection.count_documents(
            {"followerId": recipient_id, "followeeId": sender_id}, limit=1
        ) > 0
    return True


def is_blocked_by(user_id: str, other_id: str) -> bool:
    return _status(user_id, other_id) == "blocked"


def queue_message(sender_id: str, recipient_id: str, msg_id: str, text: str) -> str:
    """Returns 'queued', 'no_recipient', 'blocked_by_you', 'not_accepting' or 'too_many_requests'."""
    if users_collection.count_documents({"userId": recipient_id}, limit=1) == 0:
        return "no_recipient"
    if _status(sender_id, recipient_id) == "blocked":
        return "blocked_by_you"

    # A recipient who blocked you is handled silently below, so the setting
    # check must not run for them (otherwise the error would reveal the block)
    their_view = _status(recipient_id, sender_id)
    if their_view != "blocked" and not _accepts_new_chats(recipient_id, sender_id, their_view):
        return "not_accepting"

    now = datetime.now(timezone.utc)

    # Messaging someone means you accept them, so their replies arrive as normal chats
    chat_links_collection.update_one(
        {"recipientId": sender_id, "senderId": recipient_id},
        {"$set": {"status": "accepted", "updatedAt": now}},
        upsert=True,
    )

    if their_view == "blocked":
        return "queued"  # silently dropped: never reveal a block

    allowed = their_view == "accepted" or _is_mutual(sender_id, recipient_id)
    if not allowed:
        link = chat_links_collection.find_one(
            {"recipientId": recipient_id, "senderId": sender_id}, {"requestCount": 1}
        )
        if link and link.get("requestCount", 0) >= MAX_REQUESTS_BEFORE_ACCEPT:
            return "too_many_requests"

    try:
        pending_messages_collection.insert_one({
            "senderId": sender_id,
            "recipientId": recipient_id,
            "msgId": msg_id,
            "text": text,
            "createdAt": now,
        })
    except DuplicateKeyError:
        return "queued"  # client retried a message we already have: idempotent

    if not allowed:
        chat_links_collection.update_one(
            {"recipientId": recipient_id, "senderId": sender_id},
            {
                "$inc": {"requestCount": 1},
                "$set": {"updatedAt": now},
                "$setOnInsert": {"status": "request"},
            },
            upsert=True,
        )
    return "queued"


def fetch_inbox(user_id: str):
    rows = list(
        pending_messages_collection.find({"recipientId": user_id})
        .sort("createdAt", 1)
        .limit(INBOX_BATCH)
    )
    if not rows:
        return []

    sender_ids = list({r["senderId"] for r in rows})

    names = {
        u["userId"]: name_of(u)
        for u in users_collection.find(
            {"userId": {"$in": sender_ids}}, {"_id": 0, "userId": 1, "username": 1}
        )
    }
    accepted = {
        link["senderId"]
        for link in chat_links_collection.find(
            {"recipientId": user_id, "senderId": {"$in": sender_ids}, "status": "accepted"},
            {"senderId": 1},
        )
    }
    follows_me = {
        f["followerId"]
        for f in follows_collection.find(
            {"followeeId": user_id, "followerId": {"$in": sender_ids}}, {"followerId": 1}
        )
    }
    i_follow = {
        f["followeeId"]
        for f in follows_collection.find(
            {"followerId": user_id, "followeeId": {"$in": sender_ids}}, {"followeeId": 1}
        )
    }
    mutual = follows_me & i_follow

    return [
        {
            "id": str(r["_id"]),
            "msgId": r["msgId"],
            "senderId": r["senderId"],
            "senderName": names.get(r["senderId"], "someone"),
            "text": r["text"],
            "sentAt": _iso(r["createdAt"]),
            "kind": "chat" if r["senderId"] in accepted or r["senderId"] in mutual else "request",
        }
        for r in rows
    ]


def acknowledge(user_id: str, ids: list[str]) -> int:
    object_ids = []
    for raw in ids:
        try:
            object_ids.append(ObjectId(raw))
        except Exception:
            continue
    if not object_ids:
        return 0
    result = pending_messages_collection.delete_many(
        {"recipientId": user_id, "_id": {"$in": object_ids}}
    )
    return result.deleted_count


def accept(user_id: str, sender_id: str) -> None:
    chat_links_collection.update_one(
        {"recipientId": user_id, "senderId": sender_id},
        {"$set": {"status": "accepted", "updatedAt": datetime.now(timezone.utc)}},
        upsert=True,
    )


def block(user_id: str, other_id: str) -> None:
    chat_links_collection.update_one(
        {"recipientId": user_id, "senderId": other_id},
        {"$set": {"status": "blocked", "updatedAt": datetime.now(timezone.utc)}},
        upsert=True,
    )
    pending_messages_collection.delete_many({"recipientId": user_id, "senderId": other_id})
    # Like most apps, blocking also ends any follow relationship in both directions
    follows_collection.delete_many({"$or": [
        {"followerId": user_id, "followeeId": other_id},
        {"followerId": other_id, "followeeId": user_id},
    ]})
    # Notifications between the two of you disappear as well
    notifications_collection.delete_many({"$or": [
        {"userId": user_id, "actorId": other_id},
        {"userId": other_id, "actorId": user_id},
    ]})


def unblock(user_id: str, other_id: str) -> None:
    chat_links_collection.delete_one(
        {"recipientId": user_id, "senderId": other_id, "status": "blocked"}
    )