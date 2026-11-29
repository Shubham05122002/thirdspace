import re
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from bson.errors import InvalidId

from db import chat_links_collection, plans_collection, users_collection
from services.hide_service import hidden_ids
from services.location_service import distance_label, find_nearby_distances
from services.tags_service import normalize_tags
from services.user_service import FALLBACK_NAME, display_names
from services.notification_service import notify

MAX_ACTIVE_PER_USER = 3
MAX_RESULTS = 40
FETCH_CAP = 200  # rank up to this many, then return the best MAX_RESULTS
START_MIN_AHEAD = timedelta(minutes=10)
START_MAX_AHEAD = timedelta(days=14)
AFTER_START = timedelta(hours=3)
DURATION_DAYS = {"1d": 1, "3d": 3, "7d": 7}
NOTIFY_PREVIEW = 60

def as_utc(dt):
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def iso(dt):
    dt = as_utc(dt)
    return dt.isoformat() if dt else None


def parse_id(raw):
    try:
        return ObjectId(raw)
    except (InvalidId, TypeError):
        return None


def validate_start(starts_at, now):
    if starts_at < now + START_MIN_AHEAD:
        raise ValueError("Pick a time at least 10 minutes from now")
    if starts_at > now + START_MAX_AHEAD:
        raise ValueError("Plans can be at most 14 days ahead")


def compute_expiry(starts_at, duration, now):
    if starts_at:
        return starts_at + AFTER_START
    return now + timedelta(days=DURATION_DAYS[duration])


def count_active(user_id: str) -> int:
    return plans_collection.count_documents(
        {"authorId": user_id, "expiresAt": {"$gt": datetime.now(timezone.utc)}}
    )


def insert_plan(author_id, text, tags, starts_at, expires_at, spots):
    doc = {
        "authorId": author_id,
        "text": text,
        "tags": tags,
        "startsAt": starts_at,
        "expiresAt": expires_at,
        "spots": spots,
        "participantIds": [],
        "createdAt": datetime.now(timezone.utc),
    }
    plans_collection.insert_one(doc)  # adds "_id" to doc
    return doc


def membership(doc, me: str, names: dict) -> dict:
    """Joined state for one viewer. Names are only revealed to the host and to people who joined."""
    joined_ids = doc.get("participantIds", [])
    spots = doc.get("spots")
    joined = me in joined_ids
    reveal = joined or doc.get("authorId") == me

    return {
        "joined": joined,
        "joinedCount": len(joined_ids),
        "spotsLeft": None if spots is None else max(0, spots - len(joined_ids)),
        "participants": [
            {"userId": uid, "displayName": names.get(uid, FALLBACK_NAME)} for uid in joined_ids
        ] if reveal else [],
    }


def public_plan(doc, me: str, names: dict, distances: dict, my_tags: set) -> dict:
    author = doc["authorId"]
    tags = doc.get("tags", [])
    distance = distances.get(author)

    return {
        "id": str(doc["_id"]),
        "text": doc["text"],
        "tags": tags,
        "matchTags": [t for t in tags if t in my_tags],
        "createdAt": iso(doc.get("createdAt")),
        "startsAt": iso(doc.get("startsAt")),
        "expiresAt": iso(doc.get("expiresAt")),
        "authorId": author,
        "authorName": names.get(author, FALLBACK_NAME),
        "isMine": author == me,
        "distanceLabel": distance_label(distance) if distance is not None else None,
        "spots": doc.get("spots"),
        **membership(doc, me, names),
    }


def my_interest_tags(me: str) -> set:
    profile = users_collection.find_one(
        {"userId": me}, {"_id": 0, "interests": 1, "bioTags": 1, "hobbyMap": 1}
    ) or {}
    tags = list(profile.get("interests", [])) + list(profile.get("bioTags", []))
    tags += [h["tag"] for h in profile.get("hobbyMap", [])]
    return set(normalize_tags(tags))


def blocked_between(me: str, others: list) -> set:
    """People I blocked, plus people who blocked me. Used to hide plans in both directions."""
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


def list_plans(
    me: str,
    radius_m: int,
    q=None,
    flexible=False,
    starts_from=None,
    starts_to=None,
    open_only=False,
    match_only=False,
    exclude_mine=False,
    limit=MAX_RESULTS,
):
    """Active plans from people nearby, filtered and ranked. None if you have no stored location."""
    distances = find_nearby_distances(me, radius_m)
    if distances is None:
        return None

    nearby = list(distances)
    excluded = hidden_ids(me) | blocked_between(me, nearby)
    visible = [uid for uid in nearby if uid not in excluded]
    if not exclude_mine:
        visible.append(me)

    now = datetime.now(timezone.utc)
    my_tags = my_interest_tags(me)

    clauses = [{"authorId": {"$in": visible}}, {"expiresAt": {"$gt": now}}]

    term = (q or "").strip()
    if len(term) >= 2:
        pattern = {"$regex": re.escape(term), "$options": "i"}  # escaped: it is plain text, not a regex
        host_ids = [
            u["userId"]
            for u in users_collection.find(
                {"userId": {"$in": visible}, "username": pattern}, {"userId": 1}
            )
        ]
        clauses.append({"$or": [
            {"text": pattern},
            {"tags": pattern},
            {"authorId": {"$in": host_ids}},
        ]})

    if flexible:
        clauses.append({"startsAt": None})
    elif starts_from or starts_to:
        window = {}
        if starts_from:
            window["$gte"] = as_utc(starts_from)
        if starts_to:
            window["$lte"] = as_utc(starts_to)
        clauses.append({"startsAt": window})

    if open_only:
        clauses.append({"$or": [
            {"spots": None},
            {"$expr": {"$lt": [{"$size": {"$ifNull": ["$participantIds", []]}}, "$spots"]}},
        ]})

    if match_only:
        clauses.append({"tags": {"$in": sorted(my_tags)}})

    docs = list(
        plans_collection.find({"$and": clauses}).sort("createdAt", -1).limit(FETCH_CAP)
    )

    def rank(doc):
        has_match = any(t in my_tags for t in doc.get("tags", []))
        starts = as_utc(doc.get("startsAt"))
        created = (as_utc(doc.get("createdAt")) or now).timestamp()

        if starts is None:
            bucket, value = 1, -created                 # flexible: newest first
        elif starts > now:
            bucket, value = 0, starts.timestamp()       # upcoming: soonest first
        else:
            bucket, value = 2, -starts.timestamp()      # already under way: last
        return (0 if has_match else 1, bucket, value)

    docs.sort(key=rank)
    docs = docs[:limit]

    # Look up names for hosts, and for participants of plans where you can see them
    name_ids = {d["authorId"] for d in docs}
    for d in docs:
        if d["authorId"] == me or me in d.get("participantIds", []):
            name_ids.update(d.get("participantIds", []))
    names = display_names(name_ids)

    return [public_plan(d, me, names, distances, my_tags) for d in docs]


def join(me: str, plan_id: str):
    """Returns (status, plan). Status: 'joined', 'not_found', 'own_plan' or 'full'.
    Joining twice is fine. A plan from someone who blocked you looks like it doesn't exist."""
    oid = parse_id(plan_id)
    if oid is None:
        return "not_found", None

    now = datetime.now(timezone.utc)
    plan = plans_collection.find_one({"_id": oid, "expiresAt": {"$gt": now}})
    if plan is None or blocked_between(me, [plan["authorId"]]):
        return "not_found", None
    if plan["authorId"] == me:
        return "own_plan", plan

    if me not in plan.get("participantIds", []):
        # One atomic step, so two people can't both take the last spot
        plans_collection.update_one(
            {
                "_id": oid,
                "expiresAt": {"$gt": now},
                "authorId": {"$ne": me},
                "participantIds": {"$ne": me},
                "$or": [
                    {"spots": None},
                    {"$expr": {"$lt": [{"$size": {"$ifNull": ["$participantIds", []]}}, "$spots"]}},
                ],
            },
            {"$addToSet": {"participantIds": me}},
        )
        plan = plans_collection.find_one({"_id": oid})
        if plan is None or as_utc(plan["expiresAt"]) <= now:
            return "not_found", None
        if me not in plan.get("participantIds", []):
            return "full", plan
        # Notify the plan author that someone joined
        notify(
            plan["authorId"],
            "plan_join",
            me,
            {
                "planId": str(plan["_id"]),
                "planText": plan["text"][:NOTIFY_PREVIEW],
            },
            key=str(plan["_id"]),
        )
    return "joined", plan


def leave(me: str, plan_id: str):
    oid = parse_id(plan_id)
    if oid is None:
        return None
    plans_collection.update_one({"_id": oid}, {"$pull": {"participantIds": me}})
    return plans_collection.find_one({"_id": oid, "expiresAt": {"$gt": datetime.now(timezone.utc)}})


def cancel(me: str, plan_id: str) -> bool:
    oid = parse_id(plan_id)
    if oid is None:
        return False

    # Matching on authorId means you can only ever cancel your own plan
    plan = plans_collection.find_one({"_id": oid, "authorId": me}, {"participantIds": 1, "text": 1})
    if plan is None:
        return False

    deleted = plans_collection.delete_one({"_id": oid, "authorId": me}).deleted_count > 0
    if deleted:
        for uid in plan.get("participantIds", []):
            notify(
                uid,
                "plan_cancelled",
                me,
                {"planText": plan["text"][:NOTIFY_PREVIEW]},
                key=plan_id,
            )
    return deleted

def membership_view(plan, me: str) -> dict:
    return membership(plan, me, display_names(plan.get("participantIds", [])))