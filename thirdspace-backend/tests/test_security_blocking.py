"""Blocking must work in every direction on every surface (security batch B).

Rule these tests enforce: once alice blocks bob, the two of them cannot reach each
other any more, in either direction, anywhere. Today the app already does this for
chat, plans and group invitations (those tests pass). It does NOT yet do it for
following, profiles, follower lists, the global and nearby feeds, and
recommendations (those tests are marked pending).

`pending(...)` tests are strict xfail: they fail today because of the hole they
describe. When you fix the hole, pytest flags them (XPASS strict) and you delete
the marker.

Two behaviours are deliberately kept, because the app needs them:
  * the blocker can still open the blocked person's profile (to see "isBlocked" and unblock)
  * a blocked person who messages the blocker gets a normal "queued" answer, so they
    can never tell they were blocked (the message is silently dropped)
"""
from datetime import datetime, timezone

import pytest


def pending(item):
    return pytest.mark.xfail(strict=True, reason=f"pending: {item}")


@pytest.fixture
def blocked_pair(act_as, make_user):
    """alice has blocked bob, through the real endpoint."""
    make_user("alice")
    make_user("bob")
    assert act_as("alice").put("/chat/block/bob").status_code == 200


# --------------------------------------------------------------------------- following

@pending("H1: a blocked person must not be able to follow the blocker again")
def test_blocked_person_cannot_follow_the_blocker(act_as, blocked_pair):
    from db import follows_collection

    response = act_as("bob").put("/users/alice/follow")
    assert response.status_code in (403, 404), response.text
    assert follows_collection.count_documents({"followerId": "bob", "followeeId": "alice"}) == 0


@pending("H1: the blocker must unblock before following the person again")
def test_blocker_cannot_follow_the_blocked_person(act_as, blocked_pair):
    from db import follows_collection

    response = act_as("alice").put("/users/bob/follow")
    assert response.status_code in (403, 404), response.text
    assert follows_collection.count_documents({"followerId": "alice", "followeeId": "bob"}) == 0


def test_blocking_removes_follows_in_both_directions(act_as, make_user, mutual):
    from db import follows_collection

    make_user("alice")
    make_user("bob")
    mutual("alice", "bob")
    assert act_as("alice").put("/chat/block/bob").status_code == 200
    assert follows_collection.count_documents({}) == 0


# --------------------------------------------------------------------------- profiles and lists

@pending("H1: a blocked person must not see the blocker's profile")
def test_blocked_person_cannot_open_the_blockers_profile(act_as, blocked_pair):
    assert act_as("bob").get("/users/alice/public").status_code == 404


def test_blocker_can_still_open_the_blocked_persons_profile(act_as, blocked_pair):
    response = act_as("alice").get("/users/bob/public")
    assert response.status_code == 200
    assert response.json()["isBlocked"] is True


@pending("H1: a blocked person must not see the blocker's follower lists")
@pytest.mark.parametrize("path", ["/users/alice/followers", "/users/alice/following"])
def test_blocked_person_cannot_list_the_blockers_connections(act_as, blocked_pair, path):
    assert act_as("bob").get(path).status_code == 404


@pending("H1: lists must not show people who blocked you or whom you blocked")
def test_follower_lists_hide_blocked_people_in_both_directions(act_as, make_user, follow):
    for uid in ("alice", "bob", "carol"):
        make_user(uid)
    follow("alice", "carol")
    follow("bob", "carol")
    assert act_as("alice").put("/chat/block/bob").status_code == 200

    seen_by_bob = [u["userId"] for u in act_as("bob").get("/users/carol/followers").json()["users"]]
    seen_by_alice = [u["userId"] for u in act_as("alice").get("/users/carol/followers").json()["users"]]
    assert "alice" not in seen_by_bob        # bob was blocked by alice
    assert "bob" not in seen_by_alice        # alice blocked bob


# --------------------------------------------------------------------------- feeds

@pending("H1: the global feed must hide blocked people in both directions")
def test_blocked_people_do_not_see_each_others_posts(act_as, make_user, make_post):
    make_user("alice")
    make_user("bob")
    make_post("alice", text="alice-post-marker")
    make_post("bob", text="bob-post-marker")
    assert act_as("alice").put("/chat/block/bob").status_code == 200

    assert "alice-post-marker" not in act_as("bob").get("/posts?scope=everyone").text
    assert "bob-post-marker" not in act_as("alice").get("/posts?scope=everyone").text


@pending("H1: the nearby feed must also hide people who blocked you, not just people you blocked")
def test_blocked_people_do_not_see_each_others_posts_nearby(act_as, make_user, make_post, geo):
    make_user("alice", located=True)
    make_user("bob", located=True)
    make_post("alice", text="alice-post-marker")
    make_post("bob", text="bob-post-marker")
    geo["near"] = {"alice": 300, "bob": 300}
    assert act_as("alice").put("/chat/block/bob").status_code == 200

    assert "bob-post-marker" not in act_as("alice").get("/posts?scope=nearby").text
    assert "alice-post-marker" not in act_as("bob").get("/posts?scope=nearby").text


@pending("H1: people who blocked you must not show up in your recommendations")
def test_people_who_blocked_you_are_not_recommended_to_you(act_as, make_user, geo):
    make_user("alice", located=True, vector=True)
    make_user("bob", located=True, vector=True)
    geo["near"] = {"alice": 400}
    assert act_as("alice").put("/chat/block/bob").status_code == 200

    items = act_as("bob").get("/me/recommendations").json()["recommendations"]
    assert [item["userId"] for item in items] == []


def test_people_you_blocked_are_not_recommended_to_you(act_as, make_user, geo):
    make_user("alice", located=True, vector=True)
    make_user("bob", located=True, vector=True)
    geo["near"] = {"bob": 400}
    assert act_as("alice").put("/chat/block/bob").status_code == 200

    items = act_as("alice").get("/me/recommendations").json()["recommendations"]
    assert [item["userId"] for item in items] == []


# --------------------------------------------------------------------------- chat, plans, groups (working today)

def test_a_blocked_sender_gets_no_hint_and_the_message_is_dropped(act_as, blocked_pair):
    response = act_as("bob").post(
        "/chat/messages",
        json={"msgId": "abcd1234ef", "recipientId": "alice", "text": "please talk to me"},
    )
    assert response.status_code == 202
    assert response.json() == {"queued": True}
    assert act_as("alice").get("/chat/inbox").json()["messages"] == []


def test_you_cannot_message_someone_you_blocked(act_as, blocked_pair):
    response = act_as("alice").post(
        "/chat/messages",
        json={"msgId": "abcd1234ef", "recipientId": "bob", "text": "hello"},
    )
    assert response.status_code == 403


def test_blocking_deletes_waiting_messages_and_notifications(act_as, make_user):
    from db import notifications_collection, pending_messages_collection

    make_user("alice")
    make_user("bob")
    pending_messages_collection.insert_one({
        "senderId": "bob", "recipientId": "alice", "msgId": "msg-bob-1",
        "text": "old message", "createdAt": datetime.now(timezone.utc),
    })
    notifications_collection.insert_one({
        "userId": "alice", "type": "follow", "actorId": "bob", "key": "", "data": {},
        "createdAt": datetime.now(timezone.utc), "readAt": None,
    })
    assert act_as("alice").put("/chat/block/bob").status_code == 200
    assert pending_messages_collection.count_documents({}) == 0
    assert notifications_collection.count_documents({}) == 0


def test_plans_are_hidden_and_cannot_be_joined_between_blocked_people(
    act_as, make_user, make_plan, geo
):
    make_user("alice", located=True)
    make_user("bob", located=True)
    plan = make_plan("alice")
    geo["near"] = {"alice": 400}
    assert act_as("alice").put("/chat/block/bob").status_code == 200

    assert act_as("bob").get("/plans").json()["plans"] == []
    assert act_as("bob").put(f"/plans/{plan['_id']}/join").status_code == 404


def test_blocked_people_cannot_be_invited_to_groups(act_as, make_user, make_plan):
    from db import groups_collection

    for uid in ("alice", "bob", "carol"):
        make_user(uid)
    make_plan("alice", participants=["bob", "carol"])
    groups_collection.insert_one({
        "name": "Hikers", "creatorId": "alice", "adminIds": ["alice"],
        "memberIds": ["alice"], "createdAt": datetime.now(timezone.utc),
    })
    gid = str(groups_collection.find_one({"name": "Hikers"})["_id"])

    # control: carol shares a plan with alice, so alice may invite her
    assert act_as("alice").post(f"/groups/{gid}/invites", json={"userId": "carol"}).status_code == 200

    assert act_as("alice").put("/chat/block/bob").status_code == 200
    assert act_as("alice").post(f"/groups/{gid}/invites", json={"userId": "bob"}).status_code == 403


# --------------------------------------------------------------------------- junk rows

@pending("H1: blocking someone who does not exist must not write anything")
def test_blocking_a_user_that_does_not_exist_creates_nothing(act_as, make_user):
    from db import chat_links_collection

    make_user("alice")
    response = act_as("alice").put("/chat/block/ghost-user-id")
    assert response.status_code == 404
    assert chat_links_collection.count_documents({"senderId": "ghost-user-id"}) == 0


@pending("H1: accepting a user that does not exist must not write anything")
def test_accepting_a_user_that_does_not_exist_creates_nothing(act_as, make_user):
    from db import chat_links_collection

    make_user("alice")
    response = act_as("alice").put("/chat/accept/ghost-user-id")
    assert response.status_code == 404
    assert chat_links_collection.count_documents({"senderId": "ghost-user-id"}) == 0
