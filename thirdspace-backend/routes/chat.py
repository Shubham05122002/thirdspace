from fastapi import APIRouter, Depends, HTTPException

from models.schemas import AckMessages, SendMessage
from services.auth_service import current_user_id
from services.chat_service import (
    accept,
    acknowledge,
    block,
    fetch_inbox,
    queue_message,
    unblock,
)
from services.follow_service import user_exists
from services.icebreaker_service import suggest
from services.rate_limit_service import rate_limit
from services.activity_service import mark_active

router = APIRouter(prefix="/chat")

SEND_ERRORS = {
    "no_recipient": (404, "User not found"),
    "blocked_by_you": (403, "You blocked this person. Unblock them to send messages."),
    "not_accepting": (403, "This person isn’t accepting messages from new people."),
    "too_many_requests": (429, "Wait for them to accept your request before sending more."),
}


@router.post("/messages", status_code=202, dependencies=[Depends(rate_limit("chat-send", 30, 60))])
def send_message(body: SendMessage, me: str = Depends(current_user_id)):
    if body.recipientId == me:
        raise HTTPException(status_code=400, detail="You cannot message yourself")
    if not user_exists(me):
        raise HTTPException(status_code=403, detail="Complete onboarding first")

    result = queue_message(me, body.recipientId, body.msgId, body.text)
    if result in SEND_ERRORS:
        status, detail = SEND_ERRORS[result]
        raise HTTPException(status_code=status, detail=detail)
    return {"queued": True}


@router.get("/inbox", dependencies=[Depends(mark_active)])
def get_inbox(me: str = Depends(current_user_id)):
    return {"messages": fetch_inbox(me)}


@router.post("/ack")
def ack_messages(body: AckMessages, me: str = Depends(current_user_id)):
    return {"deleted": acknowledge(me, body.ids)}


@router.put("/accept/{sender_id}")
def accept_request(sender_id: str, me: str = Depends(current_user_id)):
    if not user_exists(sender_id):
        raise HTTPException(status_code=404, detail="User not found")
    accept(me, sender_id)
    return {"status": "accepted"}


@router.put("/block/{user_id}")
def block_user(user_id: str, me: str = Depends(current_user_id)):
    if user_id == me:
        raise HTTPException(status_code=400, detail="You cannot block yourself")
    if not user_exists(user_id):
        raise HTTPException(status_code=404, detail="User not found")
    block(me, user_id)
    return {"status": "blocked"}


@router.delete("/block/{user_id}")
def unblock_user(user_id: str, me: str = Depends(current_user_id)):
    unblock(me, user_id)
    return {"status": "unblocked"}


@router.get("/icebreakers/{peer_id}", dependencies=[Depends(rate_limit("icebreakers", 10, 600))])
def get_icebreakers(peer_id: str, me: str = Depends(current_user_id)):
    if peer_id == me:
        raise HTTPException(status_code=400, detail="You cannot message yourself")
    if not user_exists(me):
        raise HTTPException(status_code=403, detail="Complete onboarding first")

    result = suggest(me, peer_id)
    if result is None:
        raise HTTPException(status_code=404, detail="User not found")
    return result