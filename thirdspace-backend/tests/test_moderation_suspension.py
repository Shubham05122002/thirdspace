"""Suspending a user after a report (item 11).

Today reports are only collected (reports_collection, status "open") and read with
scripts/review_reports.py. These tests describe what "acting on a report" must mean.

ASSUMPTIONS (rename in one place if you choose differently):
  * a suspended user has `suspended: True` (and `suspendedAt`) on their users document
  * services/moderation_service.py provides
        suspend_user(user_id) -> bool      # False when the user does not exist
        unsuspend_user(user_id) -> bool
    suspend_user also sets every OPEN report about that user to status "actioned"
  * a suspended user gets 403 with the word "suspended" in the message, on every route
    except deleting their own account
  * a suspended user disappears for others: their posts are not in the feed, their
    public profile is a 404, and nobody can follow them

`pending(...)` tests are strict xfail: they flip to a failure (XPASS strict) when you
finish the item, which is your cue to delete the marker.

NOTE: these tests use the real login check (the `firebase_login` fixture) on purpose.
Put the suspended check inside the login dependency (for example in `current_user_id`),
and it will be enforced on every route without touching each one.
"""
from datetime import datetime, timezone

import pytest

from .auth_helpers import firebase_login  # noqa: F401


def pending(item):
    return pytest.mark.xfail(strict=True, reason=f"pending: {item}")


MARKER = "zzz-suspended-marker"

ROUTES_A_SUSPENDED_USER_MUST_NOT_USE = [
    pytest.param("get", "/me/profile", {}, id="profile"),
    pytest.param("get", "/posts", {}, id="read-feed"),
    pytest.param("post", "/posts", {"json": {"text": "hello there"}}, id="create-post"),
    pytest.param("put", "/me/location", {"json": {"lat": 12.9, "lng": 77.5}}, id="share-location"),
]


# --------------------------------------------------------------------------- the suspended user

@pending("item 11: block suspended users on every route")
@pytest.mark.parametrize("method,path,kwargs", ROUTES_A_SUSPENDED_USER_MUST_NOT_USE)
def test_suspended_user_is_blocked(client, make_user, firebase_login, method, path, kwargs):
    make_user("bad", suspended=True)
    headers = firebase_login("bad", verified=True)
    response = getattr(client, method)(path, headers=headers, **kwargs)
    assert response.status_code == 403, response.text


@pending("item 11: say clearly that the account is suspended")
def test_suspended_error_message_says_so(client, make_user, firebase_login):
    make_user("bad", suspended=True)
    headers = firebase_login("bad", verified=True)
    response = client.get("/me/profile", headers=headers)
    assert response.status_code == 403
    assert "suspended" in response.json()["detail"].lower()


def test_suspended_user_can_still_delete_their_own_account(client, make_user, firebase_login):
    """Policy: suspension never traps someone's data. Reports are kept as evidence anyway."""
    from db import users_collection

    make_user("bad", suspended=True)
    headers = firebase_login("bad", verified=True)
    response = client.delete("/me/account", headers=headers)
    assert response.status_code in (200, 204), response.text
    assert users_collection.find_one({"userId": "bad"}) is None


# --------------------------------------------------------------------------- everyone else

def test_normal_users_are_not_affected(client, make_user, firebase_login):
    make_user("fine")  # no `suspended` field at all
    make_user("fine2", suspended=False)
    for uid in ("fine", "fine2"):
        headers = firebase_login(uid, verified=True)
        assert client.get("/me/profile", headers=headers).status_code == 200


@pending("item 11: hide a suspended user's posts from other people")
def test_suspended_users_posts_are_not_in_the_feed(client, make_user, make_post, firebase_login):
    make_user("bad", suspended=True)
    make_user("other")
    make_post("bad", text=MARKER)
    make_post("other", text="a normal post")
    headers = firebase_login("other", verified=True)

    response = client.get("/posts?scope=everyone&limit=50", headers=headers)
    assert response.status_code == 200
    assert "a normal post" in response.text  # the feed itself still works
    assert MARKER not in response.text


@pending("item 11: a suspended user's public profile disappears")
def test_suspended_users_public_profile_is_not_found(client, make_user, firebase_login):
    make_user("bad", suspended=True)
    make_user("other")
    headers = firebase_login("other", verified=True)
    assert client.get("/users/bad/public", headers=headers).status_code == 404


@pending("item 11: nobody can follow a suspended user")
def test_nobody_can_follow_a_suspended_user(client, make_user, firebase_login):
    from db import follows_collection

    make_user("bad", suspended=True)
    make_user("other")
    headers = firebase_login("other", verified=True)
    response = client.put("/users/bad/follow", headers=headers)
    assert response.status_code == 404
    assert follows_collection.count_documents({"followeeId": "bad"}) == 0


# --------------------------------------------------------------------------- nobody can lift their own suspension

def test_a_user_cannot_suspend_or_unsuspend_themselves_through_settings(
    client, make_user, firebase_login
):
    from db import users_collection

    make_user("sneaky")
    headers = firebase_login("sneaky", verified=True)
    response = client.put("/me/settings", headers=headers, json={"suspended": True})
    assert response.status_code in (200, 400, 422)
    doc = users_collection.find_one({"userId": "sneaky"})
    assert not doc.get("suspended")


# --------------------------------------------------------------------------- the moderator action

def _add_report(target_user_id, reporter="rep", status="open"):
    from db import reports_collection

    reports_collection.insert_one({
        "reporterId": reporter,
        "targetType": "user",
        "targetId": target_user_id,
        "targetUserId": target_user_id,
        "reason": "spam",
        "details": "",
        "snapshot": {"username": target_user_id, "bio": ""},
        "status": status,
        "createdAt": datetime.now(timezone.utc),
    })


@pending("item 11: services/moderation_service.suspend_user")
def test_suspend_user_marks_the_account(make_user):
    from db import users_collection
    from services.moderation_service import suspend_user

    make_user("bad")
    assert suspend_user("bad") is True
    doc = users_collection.find_one({"userId": "bad"})
    assert doc["suspended"] is True
    assert doc["suspendedAt"] is not None


@pending("item 11: services/moderation_service.suspend_user")
def test_suspending_an_unknown_user_changes_nothing():
    from services.moderation_service import suspend_user

    assert suspend_user("nobody") is False


@pending("item 11: services/moderation_service.suspend_user")
def test_suspending_twice_is_harmless(make_user):
    from services.moderation_service import suspend_user

    make_user("bad")
    assert suspend_user("bad") is True
    assert suspend_user("bad") is True


@pending("item 11: suspend_user closes the open reports about that user")
def test_suspending_closes_only_that_users_open_reports(make_user):
    from db import reports_collection
    from services.moderation_service import suspend_user

    make_user("bad")
    make_user("other")
    _add_report("bad", reporter="r1")
    _add_report("bad", reporter="r2")
    _add_report("other", reporter="r1")

    suspend_user("bad")

    assert reports_collection.count_documents({"targetUserId": "bad", "status": "open"}) == 0
    assert reports_collection.count_documents({"targetUserId": "bad", "status": "actioned"}) == 2
    assert reports_collection.count_documents({"targetUserId": "other", "status": "open"}) == 1


@pending("item 11: services/moderation_service.unsuspend_user")
def test_unsuspending_restores_access(client, make_user, firebase_login):
    from services.moderation_service import suspend_user, unsuspend_user

    make_user("bad")
    headers = firebase_login("bad", verified=True)

    assert client.get("/me/profile", headers=headers).status_code == 200
    suspend_user("bad")
    assert client.get("/me/profile", headers=headers).status_code == 403
    assert unsuspend_user("bad") is True
    assert client.get("/me/profile", headers=headers).status_code == 200
