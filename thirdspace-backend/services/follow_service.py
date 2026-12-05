from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from db import follows_collection, users_collection
from services.block_service import blocked_between
from services.user_service import name_of

MAX_PAGE = 50
PREVIEW_INTERESTS = 4


def user_exists(user_id: str) -> bool:
    return users_collection.count_documents({"userId": user_id}, limit=1) > 0


def follow(follower_id: str, followee_id: str) -> None:
    try:
        follows_collection.insert_one({
            "followerId": follower_id,
            "followeeId": followee_id,
            "createdAt": datetime.now(timezone.utc),
        })
    except DuplicateKeyError:
        pass  # already following: the call is idempotent


def unfollow(follower_id: str, followee_id: str) -> None:
    follows_collection.delete_one({"followerId": follower_id, "followeeId": followee_id})


def is_following(follower_id: str, followee_id: str) -> bool:
    return follows_collection.count_documents(
        {"followerId": follower_id, "followeeId": followee_id}, limit=1
    ) > 0


def counts(user_id: str) -> dict:
    return {
        "followerCount": follows_collection.count_documents({"followeeId": user_id}),
        "followingCount": follows_collection.count_documents({"followerId": user_id}),
    }


def list_connections(user_id: str, direction: str, viewer_id: str, limit: int = MAX_PAGE, skip: int = 0):
    """direction 'followers' = who follows user_id; 'following' = who user_id follows."""
    if direction == "followers":
        match, other_key = {"followeeId": user_id}, "followerId"
    else:
        match, other_key = {"followerId": user_id}, "followeeId"

    rows = list(follows_collection.find(match).sort("createdAt", -1).skip(skip).limit(limit))
    ids = [row[other_key] for row in rows]
    hidden = blocked_between(viewer_id, ids)   # people who blocked the viewer, or the viewer blocked
    ids = [uid for uid in ids if uid not in hidden]
    if not ids:
        return []

    profiles = {
        u["userId"]: u
        for u in users_collection.find(
            {"userId": {"$in": ids}}, {"_id": 0, "userId": 1, "username": 1, "interests": 1}
        )
    }
    viewer_follows = {
        row["followeeId"]
        for row in follows_collection.find(
            {"followerId": viewer_id, "followeeId": {"$in": ids}}, {"followeeId": 1}
        )
    }

    result = []
    for uid in ids:
        profile = profiles.get(uid)
        if not profile:
            continue
        result.append({
            "userId": uid,
            "displayName": name_of(profile),
            "interests": profile.get("interests", [])[:PREVIEW_INTERESTS],
            "isFollowing": uid in viewer_follows,
            "isSelf": uid == viewer_id,
        })
    return result