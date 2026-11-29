from fastapi import APIRouter, Depends, HTTPException

from models.group_schemas import GroupAck, GroupCreate, GroupInvite, GroupMessage
from services.auth_service import current_user_id
from services.follow_service import user_exists
from services.group_service import (
    accept_invite,
    acknowledge,
    create_group,
    decline_invite,
    details,
    fetch_inbox,
    invitable,
    invite,
    leave,
    my_groups,
    my_invites,
    remove_member,
    send,
)
from services.rate_limit_service import rate_limit

router = APIRouter()

NOT_AVAILABLE = "This group isn’t available"


def _require_onboarded(me: str) -> None:
    if not user_exists(me):
        raise HTTPException(status_code=403, detail="Complete onboarding first")


@router.get("/groups")
def list_my_groups(me: str = Depends(current_user_id)):
    return {"groups": my_groups(me)}


@router.post("/groups", dependencies=[Depends(rate_limit("group-create", 3, 86400))])
def create_new_group(body: GroupCreate, me: str = Depends(current_user_id)):
    _require_onboarded(me)
    doc = create_group(me, body.name)
    if doc is None:
        raise HTTPException(
            status_code=400, detail="You’re in the maximum number of groups. Leave one first."
        )
    return details(str(doc["_id"]), me)


@router.get("/groups/{group_id}")
def get_group(group_id: str, me: str = Depends(current_user_id)):
    result = details(group_id, me)
    if result is None:
        raise HTTPException(status_code=404, detail=NOT_AVAILABLE)
    return result

@router.get("/groups/{group_id}/invitable", dependencies=[Depends(rate_limit("group-invitable", 30, 600))])
def list_invitable(group_id: str, me: str = Depends(current_user_id)):
    people = invitable(me, group_id)
    if people is None:
        raise HTTPException(status_code=404, detail=NOT_AVAILABLE)
    return {"people": people}

@router.post("/groups/{group_id}/invites", dependencies=[Depends(rate_limit("group-invite", 20, 86400))])
def invite_to_group(group_id: str, body: GroupInvite, me: str = Depends(current_user_id)):
    if body.userId == me:
        raise HTTPException(status_code=400, detail="You’re already in this group")

    result = invite(me, group_id, body.userId)
    if result == "not_found":
        raise HTTPException(status_code=404, detail=NOT_AVAILABLE)
    if result == "already_member":
        raise HTTPException(status_code=409, detail="They’re already in this group")
    if result == "not_eligible":
        raise HTTPException(
            status_code=403,
            detail="You can only invite people who follow you back, or who joined a plan with you.",
        )
    if result == "full":
        raise HTTPException(status_code=409, detail="This group is full")
    return {"invited": True}


@router.delete("/groups/{group_id}/members/{user_id}")
def remove_from_group(group_id: str, user_id: str, me: str = Depends(current_user_id)):
    if user_id == me:
        raise HTTPException(status_code=400, detail="Use Leave group instead")

    result = remove_member(me, group_id, user_id)
    if result == "not_found":
        raise HTTPException(status_code=404, detail=NOT_AVAILABLE)
    if result == "forbidden":
        raise HTTPException(status_code=403, detail="Only the group’s admin can remove members")
    return {"removed": True}


@router.post("/groups/{group_id}/leave")
def leave_group(group_id: str, me: str = Depends(current_user_id)):
    if not leave(me, group_id):
        raise HTTPException(status_code=404, detail=NOT_AVAILABLE)
    return {"left": True}


@router.get("/me/group-invites")
def get_my_invites(me: str = Depends(current_user_id)):
    return {"invites": my_invites(me)}


@router.put("/group-invites/{group_id}/accept")
def accept_group_invite(group_id: str, me: str = Depends(current_user_id)):
    result = accept_invite(me, group_id)
    if result == "not_found":
        raise HTTPException(status_code=404, detail="This invitation is no longer valid")
    if result == "full":
        raise HTTPException(status_code=409, detail="This group is full")
    if result == "limit":
        raise HTTPException(
            status_code=400, detail="You’re in the maximum number of groups. Leave one first."
        )
    return details(group_id, me)


@router.delete("/group-invites/{group_id}")
def decline_group_invite(group_id: str, me: str = Depends(current_user_id)):
    decline_invite(me, group_id)
    return {"declined": True}


@router.post(
    "/groups/{group_id}/messages",
    status_code=202,
    dependencies=[Depends(rate_limit("group-send", 60, 60))],
)
def send_group_message(group_id: str, body: GroupMessage, me: str = Depends(current_user_id)):
    if send(me, group_id, body.msgId, body.text) == "not_found":
        raise HTTPException(status_code=404, detail=NOT_AVAILABLE)
    return {"queued": True}


@router.get("/me/group-inbox")
def get_group_inbox(me: str = Depends(current_user_id)):
    return {"messages": fetch_inbox(me)}


@router.post("/me/group-ack")
def ack_group_messages(body: GroupAck, me: str = Depends(current_user_id)):
    return {"deleted": acknowledge(me, body.ids)}