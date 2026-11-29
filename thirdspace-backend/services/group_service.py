from datetime import datetime, timezone

from pymongo.errors import BulkWriteError, DuplicateKeyError

from db import (
    follows_collection,
    group_invites_collection,
    group_pending_collection,
    groups_collection,
    plans_collection,
    users_collection,
)
from services.plan_service import blocked_between, iso, parse_id
from services.user_service import FALLBACK_NAME, display_names
from services.notification_service import notify

MAX_MEMBERS = 12
MAX_GROUPS_PER_USER = 20
INBOX_BATCH = 100
PLAN_PREFIX = "plan-"  # plan chat ids look like "plan-<plan id>"; real groups use their own id
MAX_INVITABLE_CHECKS = 60


def _from_group_doc(g):
    return {
        "id": str(g["_id"]),
        "kind": "group",
        "name": g["name"],
        "memberIds": g.get("memberIds", []),
        "adminIds": g.get("adminIds", []),
        "creatorId": g.get("creatorId"),
    }


def _from_plan_doc(plan):
    author = plan["authorId"]
    members = [author] + [u for u in plan.get("participantIds", []) if u != author]
    return {
        "id": f"{PLAN_PREFIX}{plan['_id']}",
        "kind": "plan",
        "name": plan["text"][:40],
        "memberIds": members,
        "adminIds": [],
        "creatorId": author,
    }


def resolve_group(group_id: str):
    """The group (or plan chat) as a plain dict, or None if it doesn't exist or has ended."""
    if group_id.startswith(PLAN_PREFIX):
        oid = parse_id(group_id[len(PLAN_PREFIX):])
        if oid is None:
            return None
        plan = plans_collection.find_one(
            {"_id": oid, "expiresAt": {"$gt": datetime.now(timezone.utc)}}
        )
        return _from_plan_doc(plan) if plan else None

    oid = parse_id(group_id)
    if oid is None:
        return None
    g = groups_collection.find_one({"_id": oid})
    return _from_group_doc(g) if g else None


def _role(g, user_id):
    if g["kind"] == "plan" and user_id == g["creatorId"]:
        return "host"
    if user_id in g["adminIds"]:
        return "admin"
    return "member"


def _summary(g, me):
    return {
        "id": g["id"],
        "kind": g["kind"],
        "name": g["name"],
        "memberCount": len(g["memberIds"]),
        "role": _role(g, me),
    }


def my_groups(me: str) -> list[dict]:
    result = []

    groups = groups_collection.find({"memberIds": me}).sort("createdAt", -1).limit(MAX_GROUPS_PER_USER)
    result += [_summary(_from_group_doc(g), me) for g in groups]

    # A plan chat exists once someone has joined, so a host with no joiners has none yet
    plans = (
        plans_collection.find({
            "expiresAt": {"$gt": datetime.now(timezone.utc)},
            "$or": [
                {"participantIds": me},
                {"authorId": me, "participantIds.0": {"$exists": True}},
            ],
        })
        .sort("createdAt", -1)
        .limit(20)
    )
    result += [_summary(_from_plan_doc(p), me) for p in plans]
    return result


def details(group_id: str, me: str):
    g = resolve_group(group_id)
    if g is None or me not in g["memberIds"]:
        return None

    names = display_names(g["memberIds"])
    pending = (
        group_invites_collection.count_documents({"groupId": g["id"]})
        if g["kind"] == "group"
        else 0
    )
    return {
        **_summary(g, me),
        "pendingInvites": pending,
        "maxMembers": MAX_MEMBERS,
        "members": [
            {
                "userId": u,
                "displayName": names.get(u, FALLBACK_NAME),
                "role": _role(g, u),
                "isMe": u == me,
            }
            for u in g["memberIds"]
        ],
    }


def create_group(me: str, name: str):
    """Returns the new group document, or None if you are already in too many groups."""
    in_groups = groups_collection.count_documents({"memberIds": me}, limit=MAX_GROUPS_PER_USER)
    if in_groups >= MAX_GROUPS_PER_USER:
        return None

    doc = {
        "name": name,
        "creatorId": me,
        "adminIds": [me],
        "memberIds": [me],
        "createdAt": datetime.now(timezone.utc),
    }
    groups_collection.insert_one(doc)  # adds "_id" to doc
    return doc


# ---------------------------------------------------------------- invitations


def _follows(a: str, b: str) -> bool:
    return follows_collection.count_documents({"followerId": a, "followeeId": b}, limit=1) > 0


def _share_a_plan(a: str, b: str) -> bool:
    return plans_collection.count_documents(
        {"$and": [
            {"$or": [{"authorId": a}, {"participantIds": a}]},
            {"$or": [{"authorId": b}, {"participantIds": b}]},
        ]},
        limit=1,
    ) > 0


def can_invite(inviter: str, invitee: str) -> bool:
    """Mutual followers, or people from the same plan (respecting their message setting).
    Blocked pairs never qualify."""
    if blocked_between(inviter, [invitee]):
        return False
    if _follows(inviter, invitee) and _follows(invitee, inviter):
        return True
    if not _share_a_plan(inviter, invitee):
        return False

    profile = users_collection.find_one({"userId": invitee}, {"settings": 1}) or {}
    policy = (profile.get("settings") or {}).get("messagePolicy", "everyone")
    if policy == "nobody":
        return False
    if policy == "following":
        return _follows(invitee, inviter)
    return True


def invite(me: str, group_id: str, invitee: str) -> str:
    """'invited', 'not_found', 'already_member', 'not_eligible' or 'full'."""
    g = resolve_group(group_id)
    if g is None or g["kind"] != "group" or me not in g["memberIds"]:
        return "not_found"
    if invitee in g["memberIds"]:
        return "already_member"
    if users_collection.count_documents({"userId": invitee}, limit=1) == 0 or not can_invite(me, invitee):
        return "not_eligible"

    pending = group_invites_collection.count_documents({"groupId": group_id})
    if len(g["memberIds"]) + pending >= MAX_MEMBERS:
        return "full"

    try:
        group_invites_collection.insert_one({
            "groupId": group_id,
            "inviterId": me,
            "inviteeId": invitee,
            "createdAt": datetime.now(timezone.utc),
        })
    except DuplicateKeyError:
        pass  # already invited: treat as success
    else:
        notify(
            invitee,
            "group_invite",
            me,
            {"groupId": group_id, "groupName": g["name"]},
            key=group_id,
        )
    return "invited"


def my_invites(me: str) -> list[dict]:
    rows = list(
        group_invites_collection.find({"inviteeId": me}).sort("createdAt", -1).limit(50)
    )
    if not rows:
        return []

    blocked = blocked_between(me, list({r["inviterId"] for r in rows}))
    names = display_names({r["inviterId"] for r in rows})

    result = []
    for r in rows:
        g = resolve_group(r["groupId"])
        if g is None or r["inviterId"] in blocked:
            continue
        result.append({
            "groupId": r["groupId"],
            "groupName": g["name"],
            "memberCount": len(g["memberIds"]),
            "inviterName": names.get(r["inviterId"], FALLBACK_NAME),
            "createdAt": iso(r["createdAt"]),
        })
    return result


def accept_invite(me: str, group_id: str) -> str:
    """'joined', 'not_found', 'full' or 'limit'."""
    oid = parse_id(group_id)
    invite_doc = group_invites_collection.find_one({"groupId": group_id, "inviteeId": me})
    if oid is None or invite_doc is None:
        return "not_found"

    if groups_collection.count_documents({"memberIds": me}, limit=MAX_GROUPS_PER_USER) >= MAX_GROUPS_PER_USER:
        return "limit"

    # One atomic step, so two people can't both take the last place
    groups_collection.update_one(
        {
            "_id": oid,
            "memberIds": {"$ne": me},
            "$expr": {"$lt": [{"$size": {"$ifNull": ["$memberIds", []]}}, MAX_MEMBERS]},
        },
        {"$addToSet": {"memberIds": me}},
    )
    group_invites_collection.delete_one({"groupId": group_id, "inviteeId": me})

    g = groups_collection.find_one({"_id": oid})
    if g is None:
        return "not_found"
    if me not in g.get("memberIds", []):
        return "full"

    notify(
        invite_doc["inviterId"],
        "group_join",
        me,
        {"groupId": group_id, "groupName": g["name"]},
        key=group_id,
    )
    return "joined"

def decline_invite(me: str, group_id: str) -> None:
    group_invites_collection.delete_one({"groupId": group_id, "inviteeId": me})


# ----------------------------------------------------------------- membership


def leave(me: str, group_id: str) -> bool:
    """Leave a group. The longest-standing member takes over as admin, and the
    group is deleted when the last person leaves."""
    g = resolve_group(group_id)
    if g is None or g["kind"] != "group" or me not in g["memberIds"]:
        return False

    oid = parse_id(group_id)
    remaining = [u for u in g["memberIds"] if u != me]

    if not remaining:
        groups_collection.delete_one({"_id": oid})
        group_invites_collection.delete_many({"groupId": group_id})
    else:
        groups_collection.update_one({"_id": oid}, {"$pull": {"memberIds": me, "adminIds": me}})
        groups_collection.update_one(
            {"_id": oid, "adminIds": {"$size": 0}},
            {"$set": {"adminIds": [remaining[0]]}},
        )

    group_pending_collection.delete_many({"groupId": group_id, "recipientId": me})
    return True


def remove_member(me: str, group_id: str, target: str) -> str:
    """'removed', 'not_found' or 'forbidden'. Only admins remove members;
    only the creator can remove another admin."""
    g = resolve_group(group_id)
    if g is None or g["kind"] != "group" or me not in g["memberIds"]:
        return "not_found"
    if me not in g["adminIds"]:
        return "forbidden"
    if target not in g["memberIds"]:
        return "not_found"
    if target in g["adminIds"] and me != g["creatorId"]:
        return "forbidden"

    groups_collection.update_one(
        {"_id": parse_id(group_id)}, {"$pull": {"memberIds": target, "adminIds": target}}
    )
    group_pending_collection.delete_many({"groupId": group_id, "recipientId": target})
    return "removed"


def remove_user_everywhere(user_id: str) -> None:
    """For account deletion. Safe to run twice."""
    group_invites_collection.delete_many({"$or": [{"inviterId": user_id}, {"inviteeId": user_id}]})
    group_pending_collection.delete_many({"$or": [{"senderId": user_id}, {"recipientId": user_id}]})
    for g in groups_collection.find({"memberIds": user_id}, {"_id": 1}):
        leave(user_id, str(g["_id"]))


# ------------------------------------------------------------------- messages


def send(me: str, group_id: str, msg_id: str, text: str) -> str:
    """'sent' or 'not_found'. One pending copy per member, except people who
    blocked you or whom you blocked (silently)."""
    g = resolve_group(group_id)
    if g is None or me not in g["memberIds"]:
        return "not_found"

    others = [u for u in g["memberIds"] if u != me]
    skip = blocked_between(me, others) if others else set()
    recipients = [u for u in others if u not in skip]
    if not recipients:
        return "sent"

    now = datetime.now(timezone.utc)
    docs = [
        {
            "groupId": group_id,
            "senderId": me,
            "recipientId": r,
            "msgId": msg_id,
            "text": text,
            "createdAt": now,
        }
        for r in recipients
    ]
    try:
        group_pending_collection.insert_many(docs, ordered=False)
    except BulkWriteError as err:
        errors = err.details.get("writeErrors", [])
        # Duplicates just mean the app retried a message we already have
        if not errors or any(e.get("code") != 11000 for e in errors):
            raise
    return "sent"


def fetch_inbox(me: str) -> list[dict]:
    rows = list(
        group_pending_collection.find({"recipientId": me}).sort("createdAt", 1).limit(INBOX_BATCH)
    )
    if not rows:
        return []

    groups = {gid: resolve_group(gid) for gid in {r["groupId"] for r in rows}}
    blocked = blocked_between(me, list({r["senderId"] for r in rows}))

    stale, live = [], []
    for r in rows:
        g = groups[r["groupId"]]
        if g is None or me not in g["memberIds"] or r["senderId"] in blocked:
            stale.append(r["_id"])
        else:
            live.append(r)

    if stale:
        group_pending_collection.delete_many({"_id": {"$in": stale}})

    names = display_names({r["senderId"] for r in live})
    return [
        {
            "id": str(r["_id"]),
            "msgId": r["msgId"],
            "groupId": r["groupId"],
            "groupName": groups[r["groupId"]]["name"],
            "kind": groups[r["groupId"]]["kind"],
            "senderId": r["senderId"],
            "senderName": names.get(r["senderId"], FALLBACK_NAME),
            "text": r["text"],
            "sentAt": iso(r["createdAt"]),
        }
        for r in live
    ]


def acknowledge(me: str, ids: list[str]) -> int:
    object_ids = [oid for oid in (parse_id(i) for i in ids) if oid is not None]
    if not object_ids:
        return 0
    return group_pending_collection.delete_many(
        {"recipientId": me, "_id": {"$in": object_ids}}
    ).deleted_count



def invitable(me: str, group_id: str):
    """People you could invite right now. None if you aren't in this group."""
    g = resolve_group(group_id)
    if g is None or g["kind"] != "group" or me not in g["memberIds"]:
        return None

    following = {
        r["followeeId"]
        for r in follows_collection.find({"followerId": me}, {"followeeId": 1}).limit(1000)
    }
    followers = {
        r["followerId"]
        for r in follows_collection.find({"followeeId": me}, {"followerId": 1}).limit(1000)
    }
    candidates = following & followers  # mutual followers

    now = datetime.now(timezone.utc)
    for plan in plans_collection.find(
        {"expiresAt": {"$gt": now}, "$or": [{"authorId": me}, {"participantIds": me}]}
    ).limit(20):
        candidates.add(plan["authorId"])
        candidates.update(plan.get("participantIds", []))

    already_invited = {
        r["inviteeId"]
        for r in group_invites_collection.find({"groupId": group_id}, {"inviteeId": 1})
    }
    candidates -= {me} | set(g["memberIds"]) | already_invited

    checked = [u for u in sorted(candidates)[:MAX_INVITABLE_CHECKS] if can_invite(me, u)]
    names = display_names(checked)
    people = [{"userId": u, "displayName": names[u]} for u in checked if u in names]
    people.sort(key=lambda p: p["displayName"].lower())
    return people