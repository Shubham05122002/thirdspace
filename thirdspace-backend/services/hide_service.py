from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from db import hides_collection
from services.user_service import FALLBACK_NAME, display_names

MAX_HIDDEN = 500


def hide(user_id: str, target_id: str) -> bool:
    """Returns False if the hidden list is full. Hiding someone twice is fine."""
    already = hides_collection.count_documents(
        {"userId": user_id, "targetId": target_id}, limit=1
    ) > 0
    if not already and hides_collection.count_documents({"userId": user_id}, limit=MAX_HIDDEN) >= MAX_HIDDEN:
        return False

    try:
        hides_collection.insert_one({
            "userId": user_id,
            "targetId": target_id,
            "createdAt": datetime.now(timezone.utc),
        })
    except DuplicateKeyError:
        pass
    return True


def unhide(user_id: str, target_id: str) -> None:
    hides_collection.delete_one({"userId": user_id, "targetId": target_id})


def hidden_ids(user_id: str) -> set[str]:
    return {
        row["targetId"]
        for row in hides_collection.find({"userId": user_id}, {"targetId": 1}).limit(MAX_HIDDEN)
    }


def list_hidden(user_id: str) -> list[dict]:
    rows = list(
        hides_collection.find({"userId": user_id}).sort("createdAt", -1).limit(MAX_HIDDEN)
    )
    names = display_names([row["targetId"] for row in rows])
    return [
        {"userId": row["targetId"], "displayName": names.get(row["targetId"], FALLBACK_NAME)}
        for row in rows
    ]