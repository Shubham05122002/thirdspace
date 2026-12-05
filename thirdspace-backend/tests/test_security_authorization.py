"""Authorization: who may touch what (security batch A).

Every test has an OWNER who creates something and an INTRUDER who tries to read,
change or delete it. They all describe behaviour the app should have today; a
failure here is a real security hole, not a missing feature.

HOW MULTIPLE USERS WORK HERE: `act_as("name")` switches the logged-in user and
returns the shared client, so call it again before every request that should come
from a different person.
"""
import re
from datetime import datetime, timezone

import pytest

from main import app as _app_for_route_listing

NOW = lambda: datetime.now(timezone.utc)  # noqa: E731


# --------------------------------------------------------------------------- every route needs a login

# Routes that are meant to be open. Add "/health" here once it exists (item 9).
PUBLIC_ROUTES = {"/health"}


def _all_protected_routes():
    """Read from the OpenAPI schema, which lists every real route on any FastAPI version."""
    found = []
    for path, operations in _app_for_route_listing.openapi()["paths"].items():
        if path in PUBLIC_ROUTES:
            continue
        for method in sorted(operations):
            if method.upper() in {"GET", "POST", "PUT", "DELETE", "PATCH"}:
                found.append(pytest.param(method.upper(), path, id=f"{method.upper()} {path}"))
    return found


@pytest.mark.parametrize("method,path", _all_protected_routes())
def test_every_route_rejects_requests_without_a_login(client, method, path):
    """Discovers routes automatically, so a NEW route added without a login check fails here."""
    concrete = re.sub(r"\{[^}]+\}", "x", path)
    response = client.request(method, concrete, json={})
    assert response.status_code == 401, f"{method} {path} answered {response.status_code} without a login"


def test_the_route_sweep_actually_found_routes():
    assert len(_all_protected_routes()) >= 50


# --------------------------------------------------------------------------- the login check itself

@pytest.mark.parametrize(
    "header",
    ["Basic dXNlcjpwYXNz", "Token abc", "Bearer", "Bearer   ", "bearer", "abc"],
)
def test_malformed_authorization_headers_are_rejected(client, header):
    assert client.get("/me/profile", headers={"Authorization": header}).status_code == 401


def test_token_must_be_for_this_firebase_project(client, make_user, monkeypatch):
    """If someone removes `audience=`, tokens minted for ANY Firebase project would be accepted."""
    from services.auth_service import ISSUER

    seen = {}

    def fake_verify(token, request, **kwargs):
        seen.update(kwargs)
        return {"sub": "u1", "iss": ISSUER, "email": "u1@example.com"}

    monkeypatch.setattr("services.auth_service.id_token.verify_firebase_token", fake_verify)
    make_user("u1")
    response = client.get("/me/profile", headers={"Authorization": "Bearer abc"})
    assert response.status_code == 200
    assert seen["audience"] == "test-project"
    assert seen.get("clock_skew_in_seconds", 0) <= 30


@pytest.mark.parametrize(
    "claims",
    [
        {"iss": "https://securetoken.google.com/test-project"},                      # no sub
        {"sub": "", "iss": "https://securetoken.google.com/test-project"},           # empty sub
        {"sub": "u1", "iss": "https://securetoken.google.com/another-project"},      # wrong issuer
        {"sub": "u1"},                                                               # no issuer
    ],
)
def test_tokens_with_bad_claims_are_rejected(client, monkeypatch, claims):
    monkeypatch.setattr(
        "services.auth_service.id_token.verify_firebase_token",
        lambda token, request, **kwargs: claims,
    )
    assert client.get("/me/profile", headers={"Authorization": "Bearer abc"}).status_code == 401


def test_the_user_id_comes_from_the_token_never_from_the_request(act_as, make_user, make_post):
    """Posting while sending someone else's id in the body must not post as them."""
    from db import posts_collection

    make_user("me")
    make_user("victim")
    response = act_as("me").post("/posts", json={"text": "hello world", "userId": "victim"})
    assert response.status_code == 200
    stored = posts_collection.find_one({"text": "hello world"})
    assert stored["userId"] == "me"


def test_onboarding_ignores_extra_fields_a_client_might_send(act_as):
    from db import users_collection

    body = {
        "answers": [3] * 10,
        "interests": ["hiking", "camping", "coffee"],
        # none of these may be accepted from the client
        "userId": "victim",
        "email": "evil@example.com",
        "username": "hijacked",
        "suspended": False,
        "scores": {"openness": 5},
    }
    assert act_as("newbie").post("/me/profile", json=body).status_code == 200

    assert users_collection.find_one({"userId": "victim"}) is None
    doc = users_collection.find_one({"userId": "newbie"})
    assert doc["email"] == "newbie@example.com"      # the token's email, not the body's
    assert "username" not in doc
    assert doc["scores"] != {"openness": 5}


# --------------------------------------------------------------------------- posts and plans

def test_cannot_delete_someone_elses_post(act_as, make_user, make_post):
    from db import posts_collection

    make_user("owner")
    make_user("intruder")
    post = make_post("owner", text="mine")

    response = act_as("intruder").delete(f"/posts/{post['_id']}")
    assert response.status_code == 404
    assert posts_collection.count_documents({"_id": post["_id"]}) == 1


def test_cannot_cancel_someone_elses_plan(act_as, make_user, make_plan):
    from db import plans_collection

    make_user("owner")
    make_user("intruder")
    plan = make_plan("owner")

    response = act_as("intruder").delete(f"/plans/{plan['_id']}")
    assert response.status_code == 404
    assert plans_collection.count_documents({"_id": plan["_id"]}) == 1


def test_only_the_host_and_joined_people_see_who_joined_a_plan(act_as, make_user, make_plan, geo):
    make_user("viewer", located=True)
    make_user("host", located=True)
    make_user("joiner")
    make_plan("host", participants=["joiner"])

    geo["near"] = {"host": 400}
    as_stranger = act_as("viewer").get("/plans").json()["plans"]
    assert len(as_stranger) == 1
    assert as_stranger[0]["participants"] == []          # strangers see a count, not names
    assert as_stranger[0]["joinedCount"] == 1

    geo["near"] = {"viewer": 400}
    as_host = act_as("host").get("/plans").json()["plans"]
    names = [p["displayName"] for p in as_host[0]["participants"]]
    assert names == ["joiner"]


# --------------------------------------------------------------------------- chat

def _pending(sender, recipient, text="private words"):
    from db import pending_messages_collection

    doc = {
        "senderId": sender,
        "recipientId": recipient,
        "msgId": f"msg-{sender}-{recipient}",
        "text": text,
        "createdAt": NOW(),
    }
    pending_messages_collection.insert_one(doc)
    return doc


def test_cannot_acknowledge_someone_elses_messages(act_as, make_user):
    from db import pending_messages_collection

    make_user("owner")
    make_user("intruder")
    doc = _pending("friend", "owner")

    response = act_as("intruder").post("/chat/ack", json={"ids": [str(doc["_id"])]})
    assert response.status_code == 200
    assert response.json()["deleted"] == 0
    assert pending_messages_collection.count_documents({"_id": doc["_id"]}) == 1


def test_cannot_read_someone_elses_inbox(act_as, make_user):
    make_user("owner")
    make_user("intruder")
    _pending("friend", "owner")

    response = act_as("intruder").get("/chat/inbox")
    assert response.json()["messages"] == []
    assert "private words" not in response.text


def test_a_message_only_ever_reaches_its_recipient(act_as, make_user):
    make_user("sender")
    make_user("recipient")
    make_user("bystander")
    sent = act_as("sender").post(
        "/chat/messages",
        json={"msgId": "abcd1234ef", "recipientId": "recipient", "text": "hello there"},
    )
    assert sent.status_code == 202

    assert "hello there" in act_as("recipient").get("/chat/inbox").text
    assert "hello there" not in act_as("bystander").get("/chat/inbox").text


# --------------------------------------------------------------------------- groups

def _group(creator, members, admins=None, name="Hikers"):
    from db import groups_collection

    doc = {
        "name": name,
        "creatorId": creator,
        "adminIds": list(admins) if admins is not None else [creator],
        "memberIds": list(members),
        "createdAt": NOW(),
    }
    groups_collection.insert_one(doc)
    return str(doc["_id"])


OUTSIDER_REQUESTS = [
    pytest.param("get", "/groups/{gid}", {}, id="read-group"),
    pytest.param("get", "/groups/{gid}/invitable", {}, id="list-invitable"),
    pytest.param("post", "/groups/{gid}/invites", {"json": {"userId": "someone"}}, id="invite"),
    pytest.param("post", "/groups/{gid}/messages",
                 {"json": {"msgId": "msg-12345678", "text": "let me in"}}, id="send-message"),
    pytest.param("delete", "/groups/{gid}/members/owner", {}, id="remove-member"),
    pytest.param("post", "/groups/{gid}/leave", {}, id="leave"),
]


@pytest.mark.parametrize("method,path,kwargs", OUTSIDER_REQUESTS)
def test_non_members_cannot_use_a_group(act_as, make_user, method, path, kwargs):
    make_user("owner")
    make_user("outsider")
    gid = _group("owner", ["owner", "member"])

    response = getattr(act_as("outsider"), method)(path.format(gid=gid), **kwargs)
    assert response.status_code == 404, response.text   # 404, so its existence isn't revealed


def test_group_messages_reach_members_only(act_as, make_user):
    for uid in ("m1", "m2", "outsider"):
        make_user(uid)
    gid = _group("m1", ["m1", "m2"])

    sent = act_as("m1").post(
        f"/groups/{gid}/messages", json={"msgId": "msg-12345678", "text": "hello group"}
    )
    assert sent.status_code == 202
    assert "hello group" in act_as("m2").get("/me/group-inbox").text
    assert "hello group" not in act_as("outsider").get("/me/group-inbox").text


def test_a_plain_member_cannot_remove_anyone(act_as, make_user):
    for uid in ("creator", "member", "other"):
        make_user(uid)
    gid = _group("creator", ["creator", "member", "other"])

    response = act_as("member").delete(f"/groups/{gid}/members/other")
    assert response.status_code == 403


def test_only_the_creator_can_remove_another_admin(act_as, make_user):
    from db import groups_collection

    for uid in ("creator", "admin2", "admin3"):
        make_user(uid)
    gid = _group("creator", ["creator", "admin2", "admin3"], admins=["creator", "admin2", "admin3"])

    assert act_as("admin2").delete(f"/groups/{gid}/members/creator").status_code == 403
    assert act_as("admin2").delete(f"/groups/{gid}/members/admin3").status_code == 403
    members = groups_collection.find_one({"name": "Hikers"})["memberIds"]
    assert set(members) == {"creator", "admin2", "admin3"}


def test_an_invitation_can_only_be_accepted_by_the_invited_person(act_as, make_user):
    from db import group_invites_collection, groups_collection

    for uid in ("owner", "invitee", "intruder"):
        make_user(uid)
    gid = _group("owner", ["owner"])
    group_invites_collection.insert_one(
        {"groupId": gid, "inviterId": "owner", "inviteeId": "invitee", "createdAt": NOW()}
    )

    assert act_as("intruder").put(f"/group-invites/{gid}/accept").status_code == 404
    assert groups_collection.find_one({"name": "Hikers"})["memberIds"] == ["owner"]
    assert act_as("invitee").put(f"/group-invites/{gid}/accept").status_code == 200


def test_you_cannot_invite_a_stranger_into_a_group(act_as, make_user):
    make_user("owner")
    make_user("stranger")        # no follows in either direction, no shared plan
    gid = _group("owner", ["owner"])

    response = act_as("owner").post(f"/groups/{gid}/invites", json={"userId": "stranger"})
    assert response.status_code == 403


def test_plan_chats_are_closed_to_people_who_did_not_join(act_as, make_user, make_plan):
    make_user("host")
    make_user("outsider")
    plan = make_plan("host")
    chat_id = f"plan-{plan['_id']}"

    assert act_as("outsider").get(f"/groups/{chat_id}").status_code == 404
    response = act_as("outsider").post(
        f"/groups/{chat_id}/messages", json={"msgId": "msg-12345678", "text": "hi"}
    )
    assert response.status_code == 404