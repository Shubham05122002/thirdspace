"""Endpoints for 1:1 chat, plans and group chats."""
from datetime import datetime, timedelta, timezone

import pytest

from db import (
    group_pending_collection as group_inbox,
    groups_collection,
    notifications_collection as notes,
    pending_messages_collection as pending,
)
from services import icebreaker_service

NOW = datetime.now(timezone.utc)


# ------------------------------------------------------------------------ chat

def msg(n=1, **fields):
    return {"msgId": f"msg-{n:08d}", "recipientId": "b", "text": "hi", **fields}


@pytest.fixture
def pair(make_user):
    make_user("a", username="amy"); make_user("b", username="bob")


@pytest.mark.parametrize("fields", [
    {"msgId": "short"}, {"msgId": "has space!!"}, {"text": ""}, {"text": "x" * 2001}, {"recipientId": ""},
])
def test_message_input_is_validated(act_as, pair, fields):
    assert act_as("a").post("/chat/messages", json=msg(**fields)).status_code == 422
    assert pending.count_documents({}) == 0


def test_message_rules(act_as, pair):
    assert act_as("ghost").post("/chat/messages", json=msg()).status_code == 403   # no profile yet
    c = act_as("a")
    assert c.post("/chat/messages", json=msg(recipientId="a")).status_code == 400
    assert c.post("/chat/messages", json=msg(recipientId="nobody")).status_code == 404
    assert c.post("/chat/messages", json=msg()).status_code == 202
    assert c.put("/chat/block/b").status_code == 200
    r = c.post("/chat/messages", json=msg(2))
    assert r.status_code == 403 and "blocked" in r.json()["detail"]


def test_people_who_are_not_accepting_messages_say_so(act_as, make_user):
    make_user("a"); make_user("b", settings={"messagePolicy": "nobody"})
    r = act_as("a").post("/chat/messages", json=msg())
    assert r.status_code == 403 and "isn’t accepting" in r.json()["detail"]


def test_a_stranger_can_send_three_requests_then_must_wait(act_as, pair):
    c = act_as("a")
    codes = [c.post("/chat/messages", json=msg(n)).status_code for n in range(1, 5)]
    assert codes == [202, 202, 202, 429]


def test_request_inbox_acknowledge_and_accept_flow(act_as, pair):
    act_as("a").post("/chat/messages", json=msg())
    b = act_as("b")
    [message] = b.get("/chat/inbox").json()["messages"]
    assert (message["kind"], message["senderName"], message["text"]) == ("request", "amy", "hi")
    assert b.post("/chat/ack", json={"ids": [message["id"]]}).json() == {"deleted": 1}
    assert b.get("/chat/inbox").json() == {"messages": []}
    assert b.put("/chat/accept/a").json() == {"status": "accepted"}
    act_as("a").post("/chat/messages", json=msg(2))
    assert act_as("b").get("/chat/inbox").json()["messages"][0]["kind"] == "chat"


def test_nobody_can_read_or_delete_someone_elses_messages(act_as, pair, make_user):
    make_user("c")
    act_as("a").post("/chat/messages", json=msg())
    assert act_as("c").get("/chat/inbox").json() == {"messages": []}
    message_id = act_as("b").get("/chat/inbox").json()["messages"][0]["id"]
    assert act_as("c").post("/chat/ack", json={"ids": [message_id]}).json() == {"deleted": 0}
    assert pending.count_documents({}) == 1


def test_blocking_and_unblocking(act_as, pair):
    c = act_as("a")
    assert c.put("/chat/block/a").status_code == 400
    assert c.put("/chat/block/b").json() == {"status": "blocked"}
    assert act_as("a").get("/users/b/public").json()["isBlocked"] is True
    assert act_as("a").delete("/chat/block/b").json() == {"status": "unblocked"}
    assert act_as("a").get("/users/b/public").json()["isBlocked"] is False


def test_blocked_senders_get_no_error_and_nothing_arrives(act_as, pair, block):
    block("b", "a")
    assert act_as("a").post("/chat/messages", json=msg()).status_code == 202
    assert act_as("b").get("/chat/inbox").json() == {"messages": []}


def test_icebreakers_fall_back_to_templates_when_gemini_is_down(act_as, pair, monkeypatch):
    class Down:
        def generate_content(self, *args, **kwargs):
            raise RuntimeError("down")

    monkeypatch.setattr(icebreaker_service, "model", Down())
    r = act_as("a").get("/chat/icebreakers/b")
    assert r.status_code == 200 and len(r.json()["suggestions"]) == 3
    assert set(r.json()["sharedInterests"]) <= {"hiking", "camping", "coffee"}


def test_icebreaker_errors_and_rate_limit(act_as, pair, monkeypatch):
    class Down:
        def generate_content(self, *args, **kwargs):
            raise RuntimeError("down")

    monkeypatch.setattr(icebreaker_service, "model", Down())
    assert act_as("ghost").get("/chat/icebreakers/b").status_code == 403
    c = act_as("a")
    assert c.get("/chat/icebreakers/a").status_code == 400
    assert c.get("/chat/icebreakers/nobody").status_code == 404
    codes = [c.get("/chat/icebreakers/b").status_code for _ in range(11)]
    assert codes == [200] * 8 + [429] * 3   # the two error calls above used up two of the ten


# ----------------------------------------------------------------------- plans

def plan_body(**fields):
    return {"text": "Sunrise hike", **fields}


def test_posting_a_plan(act_as, make_user):
    make_user("me", located=True)
    r = act_as("me").post("/plans", json=plan_body(spots=4))
    assert r.status_code == 200
    body = r.json()
    assert (body["tags"], body["isMine"], body["spots"], body["spotsLeft"], body["joinedCount"]) == (["hiking"], True, 4, 4, 0)
    assert body["startsAt"] is None
    expires = datetime.fromisoformat(body["expiresAt"])
    assert timedelta(days=2, hours=23) < expires - NOW < timedelta(days=3, hours=1)


def test_a_timed_plan_ends_three_hours_after_it_starts(act_as, make_user):
    make_user("me", located=True)
    start = NOW + timedelta(hours=2)
    body = act_as("me").post("/plans", json=plan_body(startsAt=start.isoformat())).json()
    assert datetime.fromisoformat(body["expiresAt"]) - datetime.fromisoformat(body["startsAt"]) == timedelta(hours=3)


@pytest.mark.parametrize("fields", [
    {"text": "ab"}, {"spots": 0}, {"spots": 20}, {"duration": "2d"},
    {"startsAt": (NOW + timedelta(minutes=5)).isoformat()},   # too soon
    {"startsAt": (NOW + timedelta(days=15)).isoformat()},     # too far ahead
])
def test_plan_input_is_validated(act_as, make_user, fields):
    make_user("me", located=True)
    assert act_as("me").post("/plans", json=plan_body(**fields)).status_code == 422


def test_plan_prerequisites(act_as, make_user):
    make_user("nameless", username=None, located=True)
    assert act_as("nameless").post("/plans", json=plan_body()).status_code == 403
    make_user("nowhere")
    assert act_as("nowhere").post("/plans", json=plan_body()).status_code == 400
    make_user("stale", located=True, locationUpdatedAt=NOW - timedelta(hours=30))
    assert act_as("stale").post("/plans", json=plan_body()).status_code == 400


def test_three_active_plans_at_a_time(act_as, make_user):
    make_user("me", located=True)
    c = act_as("me")
    codes = [c.post("/plans", json=plan_body(text=f"Plan {i}")).status_code for i in range(4)]
    assert codes == [200, 200, 200, 400]


@pytest.fixture
def scene(make_user, make_plan, geo):
    make_user("me", located=True, vector=True)
    make_user("host", username="hank")
    geo["near"] = {"host": 100}
    return make_plan("host", text="Sunrise hike", spots=1)


def test_nearby_plans_are_listed_without_private_details(act_as, scene):
    [plan] = act_as("me").get("/plans").json()["plans"]
    assert (plan["text"], plan["authorName"], plan["distanceLabel"]) == ("Sunrise hike", "hank", "within 1 km")
    assert plan["participants"] == [] and plan["matchTags"] == ["hiking"]


def test_join_leave_and_full(act_as, scene, make_user):
    make_user("other")
    plan_id = str(scene["_id"])
    c = act_as("me")
    joined = c.put(f"/plans/{plan_id}/join").json()
    assert (joined["joined"], joined["joinedCount"], joined["spotsLeft"]) == (True, 1, 0)
    assert joined["participants"][0]["displayName"] == "me"
    assert act_as("other").put(f"/plans/{plan_id}/join").status_code == 409        # full
    left = act_as("me").delete(f"/plans/{plan_id}/join").json()
    assert (left["joined"], left["joinedCount"]) == (False, 0)
    assert notes.count_documents({"userId": "host", "type": "plan_join"}) == 1


def test_join_errors(act_as, scene, make_user, make_plan):
    plan_id = str(scene["_id"])
    assert act_as("host").put(f"/plans/{plan_id}/join").status_code == 400         # own plan
    assert act_as("me").put("/plans/not-an-id/join").status_code == 404
    old = make_plan("host", expires_in=timedelta(hours=-1))
    assert act_as("me").put(f"/plans/{old['_id']}/join").status_code == 404
    make_user("nameless", username=None)
    assert act_as("nameless").put(f"/plans/{plan_id}/join").status_code == 403


def test_only_the_host_can_cancel(act_as, scene):
    plan_id = str(scene["_id"])
    assert act_as("me").delete(f"/plans/{plan_id}").status_code == 404
    assert act_as("host").delete(f"/plans/{plan_id}").json() == {"cancelled": True}
    assert act_as("me").get("/plans").json()["plans"] == []


def test_plan_search_and_filters_reach_the_service(act_as, scene, make_plan):
    make_plan("host", text="Board games night", tags=["gaming"], starts_in=timedelta(hours=2))
    c = act_as("me")
    assert [p["text"] for p in c.get("/plans?q=board").json()["plans"]] == ["Board games night"]
    assert [p["text"] for p in c.get("/plans?flexible=true").json()["plans"]] == ["Sunrise hike"]
    assert [p["text"] for p in c.get("/plans?matchOnly=true").json()["plans"]] == ["Sunrise hike"]
    assert c.get("/plans?excludeMine=true&limit=1").json()["plans"] != []


@pytest.mark.parametrize("query", ["radius=500", "radius=5001", "limit=0", "limit=41", "q=" + "x" * 61])
def test_plan_search_rejects_bad_parameters(act_as, make_user, query):
    make_user("me", located=True)
    assert act_as("me").get(f"/plans?{query}").status_code == 422


def test_plans_need_a_recent_location(act_as, make_user):
    make_user("me")
    assert act_as("me").get("/plans").status_code == 400


# ---------------------------------------------------------------------- groups

@pytest.fixture
def team(make_user, mutual):
    make_user("admin", username="amy"); make_user("bea", username="bea"); make_user("stranger")
    mutual("admin", "bea")


def new_group(client, name="Hikers"):
    return client.post("/groups", json={"name": name}).json()


def test_creating_a_group(act_as, team):
    r = act_as("admin").post("/groups", json={"name": "Hikers"})
    assert r.status_code == 200
    body = r.json()
    assert (body["name"], body["role"], body["memberCount"], body["maxMembers"]) == ("Hikers", "admin", 1, 12)
    assert act_as("admin").post("/groups", json={"name": "x"}).status_code == 422
    assert act_as("ghost").post("/groups", json={"name": "Hikers"}).status_code == 403


def test_group_creation_is_rate_limited(act_as, team):
    c = act_as("admin")
    assert [c.post("/groups", json={"name": f"Group {i}"}).status_code for i in range(4)] == [200, 200, 200, 429]


def test_only_members_can_see_a_group(act_as, team):
    group = new_group(act_as("admin"))
    assert act_as("admin").get("/groups").json()["groups"][0]["id"] == group["id"]
    assert act_as("bea").get(f"/groups/{group['id']}").status_code == 404
    assert act_as("admin").get("/groups/not-an-id").status_code == 404


def test_inviting_accepting_and_chatting(act_as, team):
    group = new_group(act_as("admin"))
    gid = group["id"]
    admin = act_as("admin")
    assert [p["displayName"] for p in admin.get(f"/groups/{gid}/invitable").json()["people"]] == ["bea"]
    assert admin.post(f"/groups/{gid}/invites", json={"userId": "bea"}).json() == {"invited": True}
    assert admin.post(f"/groups/{gid}/invites", json={"userId": "bea"}).status_code == 200   # repeat is fine
    assert notes.count_documents({"userId": "bea", "type": "group_invite"}) == 1

    bea = act_as("bea")
    [invite] = bea.get("/me/group-invites").json()["invites"]
    assert (invite["groupName"], invite["inviterName"]) == ("Hikers", "amy")
    joined = bea.put(f"/group-invites/{gid}/accept").json()
    assert joined["memberCount"] == 2 and joined["role"] == "member"

    assert bea.post(f"/groups/{gid}/messages", json={"msgId": "msg-00000001", "text": "hello all"}).status_code == 202
    [message] = act_as("admin").get("/me/group-inbox").json()["messages"]
    assert (message["text"], message["senderName"], message["groupName"]) == ("hello all", "bea", "Hikers")
    assert act_as("admin").post("/me/group-ack", json={"ids": [message["id"]]}).json() == {"deleted": 1}
    assert group_inbox.count_documents({}) == 0


def test_invitation_rules(act_as, team):
    gid = new_group(act_as("admin"))["id"]
    c = act_as("admin")
    assert c.post(f"/groups/{gid}/invites", json={"userId": "admin"}).status_code == 400
    assert c.post(f"/groups/{gid}/invites", json={"userId": "stranger"}).status_code == 403
    assert c.post("/groups/not-an-id/invites", json={"userId": "bea"}).status_code == 404
    assert act_as("bea").post(f"/groups/{gid}/invites", json={"userId": "stranger"}).status_code == 404  # not a member
    act_as("admin").post(f"/groups/{gid}/invites", json={"userId": "bea"})
    act_as("bea").put(f"/group-invites/{gid}/accept")
    assert act_as("admin").post(f"/groups/{gid}/invites", json={"userId": "bea"}).status_code == 409


def test_a_full_group_refuses_invitations(act_as, team, monkeypatch):
    from services import group_service
    monkeypatch.setattr(group_service, "MAX_MEMBERS", 1)
    gid = new_group(act_as("admin"))["id"]
    assert act_as("admin").post(f"/groups/{gid}/invites", json={"userId": "bea"}).status_code == 409


def test_declining_and_invalid_invitations(act_as, team):
    gid = new_group(act_as("admin"))["id"]
    act_as("admin").post(f"/groups/{gid}/invites", json={"userId": "bea"})
    bea = act_as("bea")
    assert bea.delete(f"/group-invites/{gid}").json() == {"declined": True}
    assert bea.get("/me/group-invites").json() == {"invites": []}
    assert bea.put(f"/group-invites/{gid}/accept").status_code == 404


def test_removing_members_and_leaving(act_as, team):
    gid = new_group(act_as("admin"))["id"]
    act_as("admin").post(f"/groups/{gid}/invites", json={"userId": "bea"})
    act_as("bea").put(f"/group-invites/{gid}/accept")

    assert act_as("bea").delete(f"/groups/{gid}/members/admin").status_code == 403
    assert act_as("admin").delete(f"/groups/{gid}/members/admin").status_code == 400
    assert act_as("admin").delete(f"/groups/{gid}/members/bea").json() == {"removed": True}
    assert act_as("bea").get(f"/groups/{gid}").status_code == 404
    assert act_as("bea").post(f"/groups/{gid}/messages", json={"msgId": "msg-00000002", "text": "hi"}).status_code == 404

    assert act_as("admin").post(f"/groups/{gid}/leave").json() == {"left": True}
    assert groups_collection.count_documents({}) == 0       # the last person leaving ends the group
    assert act_as("admin").post(f"/groups/{gid}/leave").status_code == 404


@pytest.mark.parametrize("body", [{"msgId": "short", "text": "hi"}, {"msgId": "msg-00000001", "text": ""}])
def test_group_messages_are_validated(act_as, team, body):
    gid = new_group(act_as("admin"))["id"]
    assert act_as("admin").post(f"/groups/{gid}/messages", json=body).status_code == 422


def test_plan_chats_work_for_the_host_and_joiners_only(act_as, make_user, make_plan):
    make_user("host", username="hank"); make_user("joiner", username="jo"); make_user("outsider")
    plan = make_plan("host", participants=["joiner"])
    chat_id = f"plan-{plan['_id']}"
    assert act_as("joiner").get(f"/groups/{chat_id}").json()["kind"] == "plan"
    assert act_as("outsider").get(f"/groups/{chat_id}").status_code == 404
    assert act_as("joiner").post(f"/groups/{chat_id}/messages", json={"msgId": "msg-00000003", "text": "see you"}).status_code == 202
    assert act_as("host").get("/me/group-inbox").json()["messages"][0]["kind"] == "plan"
    assert act_as("outsider").post(f"/groups/{chat_id}/messages", json={"msgId": "msg-00000004", "text": "hi"}).status_code == 404
