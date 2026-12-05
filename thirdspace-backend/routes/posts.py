from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query

from db import follows_collection, posts_collection, users_collection
from services.block_service import all_blocked_ids
from models.schemas import PostCreate
from services.auth_service import current_user_id
from services.gemini_service import extract_hobbies
from services.location_service import MAX_RADIUS_M, MIN_RADIUS_M, find_nearby_user_ids
from services.rate_limit_service import rate_limit
from services.similarity_service import refresh_user_vector_safe
from services.user_service import FALLBACK_NAME, display_names

router = APIRouter()

MAX_FOLLOWING_IN_FEED = 1000


def _iso(dt):
    """Mongo returns naive UTC datetimes; mark them as UTC so browsers parse them correctly."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def _encode_cursor(doc) -> str:
    created = doc["createdAt"]
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    return f"{int(created.timestamp() * 1000)}-{doc['_id']}"


def _decode_cursor(raw: str):
    try:
        millis, _, object_id = raw.partition("-")
        created = datetime.fromtimestamp(int(millis) / 1000, tz=timezone.utc)
        return created, ObjectId(object_id)
    except (ValueError, InvalidId, OverflowError, OSError):
        raise HTTPException(status_code=422, detail="Invalid cursor")


def _public_post(doc, me: str, followed: set, names: dict):
    """What the browser may see: no email address. authorId lets the app link to a profile."""
    author = doc.get("userId")
    return {
        "id": str(doc["_id"]),
        "text": doc["text"],
        "displayName": names.get(author, FALLBACK_NAME),
        "tags": doc.get("tags", []),
        "createdAt": _iso(doc.get("createdAt")),
        "authorId": author,
        "isSelf": author == me,
        "isFollowing": author in followed,
    }


@router.post("/posts", dependencies=[Depends(rate_limit("post", 10, 600))])
def create_post(
    post: PostCreate,
    background_tasks: BackgroundTasks,
    me: str = Depends(current_user_id),
):
    profile = users_collection.find_one({"userId": me}, {"_id": 0, "username": 1})
    if not profile or not profile.get("username"):
        raise HTTPException(status_code=403, detail="Choose a username before posting")

    tags = extract_hobbies(post.text)

    doc = {
        "text": post.text,
        "userId": me,  # from the verified token, never from the request body
        "tags": tags,
        "createdAt": datetime.now(timezone.utc),
    }
    posts_collection.insert_one(doc)  # adds "_id" to doc

    background_tasks.add_task(refresh_user_vector_safe, me)
    return _public_post(doc, me, set(), {me: profile["username"]})


@router.get("/posts")
def get_posts(
    scope: str = Query("everyone", pattern="^(everyone|following|nearby)$"),
    radius: int = Query(1000, ge=MIN_RADIUS_M, le=MAX_RADIUS_M),
    limit: int = Query(20, ge=1, le=50),
    cursor: str | None = Query(None, max_length=64),
    me: str = Depends(current_user_id),
):
    query = {}
    blocked = all_blocked_ids(me)   # both directions, for every feed

    if scope == "following":
        followed_ids = [
            row["followeeId"]
            for row in follows_collection.find({"followerId": me}, {"followeeId": 1}).limit(
                MAX_FOLLOWING_IN_FEED
            )
        ]
        visible = [uid for uid in followed_ids if uid not in blocked]
        query = {"userId": {"$in": visible + [me]}}  # include your own posts

    elif scope == "nearby":
        nearby_ids = find_nearby_user_ids(me, radius)
        if nearby_ids is None:
            raise HTTPException(status_code=400, detail="Share your location first")

        visible = [uid for uid in nearby_ids if uid not in blocked]
        query = {"userId": {"$in": visible + [me]}}

    else:  # everyone
        if blocked:
            query = {"userId": {"$nin": list(blocked)}}

    if cursor:
        created, oid = _decode_cursor(cursor)
        query = {"$and": [query, {"$or": [
            {"createdAt": {"$lt": created}},
            {"createdAt": created, "_id": {"$lt": oid}},
        ]}]}

    # One extra row tells us whether another page exists
    docs = list(
        posts_collection.find(query)
        .sort([("createdAt", -1), ("_id", -1)])
        .limit(limit + 1)
    )
    has_more = len(docs) > limit
    page = docs[:limit]

    authors = list({p.get("userId") for p in page if p.get("userId")})
    followed = {
        row["followeeId"]
        for row in follows_collection.find(
            {"followerId": me, "followeeId": {"$in": authors}}, {"followeeId": 1}
        )
    }
    names = display_names(authors)

    return {
        "posts": [_public_post(p, me, followed, names) for p in page],
        "nextCursor": _encode_cursor(page[-1]) if has_more else None,
    }


@router.delete("/posts/{post_id}")
def delete_post(post_id: str, background_tasks: BackgroundTasks, me: str = Depends(current_user_id)):
    try:
        oid = ObjectId(post_id)
    except (InvalidId, TypeError):
        raise HTTPException(status_code=404, detail="Post not found")

    # Matching on userId means you can only ever delete your own posts
    result = posts_collection.delete_one({"_id": oid, "userId": me})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Post not found")

    # Its tags no longer count toward your hobby map and matching vector
    background_tasks.add_task(refresh_user_vector_safe, me)
    return {"deleted": True}