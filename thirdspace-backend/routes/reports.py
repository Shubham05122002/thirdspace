from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import DuplicateKeyError

from db import groups_collection, plans_collection, posts_collection, reports_collection, users_collection
from models.schemas import ReportCreate
from services.auth_service import current_user_id
from services.rate_limit_service import rate_limit

router = APIRouter()


def _object_id(raw: str, not_found: str) -> ObjectId:
    try:
        return ObjectId(raw)
    except (InvalidId, TypeError):
        raise HTTPException(status_code=404, detail=not_found)


@router.post("/reports", dependencies=[Depends(rate_limit("report", 10, 3600))])
def create_report(body: ReportCreate, me: str = Depends(current_user_id)):
    if body.targetType == "user":
        target = users_collection.find_one(
            {"userId": body.targetId}, {"_id": 0, "userId": 1, "username": 1, "bio": 1}
        )
        if not target:
            raise HTTPException(status_code=404, detail="User not found")
        target_user_id = target["userId"]
        snapshot = {"username": target.get("username"), "bio": target.get("bio", "")}

    elif body.targetType == "post":
        oid = _object_id(body.targetId, "Post not found")
        post = posts_collection.find_one({"_id": oid}, {"userId": 1, "text": 1, "tags": 1})
        if not post:
            raise HTTPException(status_code=404, detail="Post not found")
        target_user_id = post.get("userId")
        # Kept as evidence: the author may delete the post after being reported
        snapshot = {"text": post.get("text"), "tags": post.get("tags", [])}

    elif body.targetType == "plan":
        oid = _object_id(body.targetId, "Plan not found")
        plan = plans_collection.find_one({"_id": oid}, {"authorId": 1, "text": 1, "tags": 1})
        if not plan:
            raise HTTPException(status_code=404, detail="Plan not found")
        target_user_id = plan.get("authorId")
        snapshot = {"text": plan.get("text"), "tags": plan.get("tags", [])}

    else:
        oid = _object_id(body.targetId, "Group not found")
        group = groups_collection.find_one({"_id": oid}, {"creatorId": 1, "name": 1, "memberIds": 1})
        # Only members can report a group: others have no way to know it exists
        if not group or me not in group.get("memberIds", []):
            raise HTTPException(status_code=404, detail="Group not found")
        target_user_id = group.get("creatorId")
        snapshot = {"name": group.get("name"), "memberCount": len(group.get("memberIds", []))}

    if target_user_id == me:
        raise HTTPException(status_code=400, detail="You cannot report yourself")

    try:
        reports_collection.insert_one({
            "reporterId": me,
            "targetType": body.targetType,
            "targetId": body.targetId,
            "targetUserId": target_user_id,
            "reason": body.reason,
            "details": body.details,
            "snapshot": snapshot,
            "status": "open",
            "createdAt": datetime.now(timezone.utc),
        })
    except DuplicateKeyError:
        pass  # already reported by this person: treat as success

    return {"reported": True}