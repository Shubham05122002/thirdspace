"""Email verification is enforced by the server, not just by a banner (item 4).

POLICY these tests assume (change them if you decide differently):
  * unverified users CAN: see their profile and settings, and delete their account
    (the app needs these to show the "verify your email" banner and to let people leave)
  * unverified users CANNOT: post, follow, send messages, or share their location
  * the error is 403 and the message contains the word "verify", so the frontend can react
  * a token with no `email_verified` claim counts as unverified

`pending(...)` tests are strict xfail: they flip to a failure (XPASS strict) when you
finish the item, which is your cue to delete the marker.

IMPORTANT, before you implement: the `act_as` fixture in conftest.py builds
CurrentUser(uid=..., email=...). If you add an `email_verified` field to CurrentUser,
update act_as to pass `email_verified=True`, otherwise every existing test that
writes something will start failing with 403.
"""
import pytest

from .auth_helpers import firebase_login  # noqa: F401


def pending(item):
    return pytest.mark.xfail(strict=True, reason=f"pending: {item}")


WRITE_REQUESTS = [
    pytest.param("post", "/posts", {"json": {"text": "hello there"}}, id="create-post"),
    pytest.param("put", "/users/peer/follow", {}, id="follow"),
    pytest.param(
        "post",
        "/chat/messages",
        {"json": {"msgId": "abcd1234ef", "recipientId": "peer", "text": "hi"}},
        id="send-message",
    ),
    pytest.param("put", "/me/location", {"json": {"lat": 12.9, "lng": 77.5}}, id="share-location"),
]


# --------------------------------------------------------------------------- blocked until verified

@pending("item 4: block writes for unverified emails")
@pytest.mark.parametrize("method,path,kwargs", WRITE_REQUESTS)
def test_unverified_user_cannot_write(client, make_user, firebase_login, method, path, kwargs):
    make_user("u1")
    headers = firebase_login("u1", verified=False)
    response = getattr(client, method)(path, headers=headers, **kwargs)
    assert response.status_code == 403, response.text


@pending("item 4: tell the user why, in words the frontend can match on")
def test_error_message_asks_the_user_to_verify(client, make_user, firebase_login):
    make_user("u1")
    headers = firebase_login("u1", verified=False)
    response = client.post("/posts", headers=headers, json={"text": "hello there"})
    assert response.status_code == 403
    assert "verify" in response.json()["detail"].lower()


@pending("item 4: a missing email_verified claim must count as unverified")
@pytest.mark.parametrize("method,path,kwargs", WRITE_REQUESTS)
def test_token_without_the_claim_counts_as_unverified(
    client, make_user, monkeypatch, method, path, kwargs
):
    from services.auth_service import ISSUER

    make_user("u1")
    claims = {"sub": "u1", "iss": ISSUER, "email": "u1@example.com"}  # no email_verified
    monkeypatch.setattr(
        "services.auth_service.id_token.verify_firebase_token",
        lambda token, request, **kw: claims,
    )
    response = getattr(client, method)(
        path, headers={"Authorization": "Bearer fake-token"}, **kwargs
    )
    assert response.status_code == 403, response.text


# --------------------------------------------------------------------------- still allowed when unverified

def test_unverified_user_can_still_see_their_profile(client, make_user, firebase_login):
    make_user("u1")
    headers = firebase_login("u1", verified=False)
    assert client.get("/me/profile", headers=headers).status_code == 200


def test_unverified_user_can_still_see_their_settings(client, make_user, firebase_login):
    make_user("u1")
    headers = firebase_login("u1", verified=False)
    assert client.get("/me/settings", headers=headers).status_code == 200


def test_unverified_user_can_still_delete_their_account(client, make_user, firebase_login):
    from db import users_collection

    make_user("u1")
    headers = firebase_login("u1", verified=False)
    response = client.delete("/me/account", headers=headers)
    assert response.status_code in (200, 204), response.text
    assert users_collection.find_one({"userId": "u1"}) is None


# --------------------------------------------------------------------------- verified users are unaffected

@pytest.mark.parametrize("method,path,kwargs", WRITE_REQUESTS)
def test_verified_user_is_not_blocked(client, make_user, firebase_login, method, path, kwargs):
    make_user("u1")
    headers = firebase_login("u1", verified=True)
    response = getattr(client, method)(path, headers=headers, **kwargs)
    # the request may still fail for other reasons (peer does not exist, ...), but never for these
    assert response.status_code not in (401, 403), response.text


def test_verified_google_sign_in_is_not_blocked(client, make_user, firebase_login):
    make_user("u1")
    headers = firebase_login("u1", verified=True, provider="google.com")
    response = client.post("/posts", headers=headers, json={"text": "hello there"})
    assert response.status_code not in (401, 403), response.text


# --------------------------------------------------------------------------- login rules stay intact

@pytest.mark.parametrize("method,path,kwargs", WRITE_REQUESTS)
def test_no_token_is_still_401(client, method, path, kwargs):
    response = getattr(client, method)(path, **kwargs)
    assert response.status_code == 401


def test_token_from_the_wrong_project_is_rejected(client, make_user, firebase_login):
    make_user("u1")
    headers = firebase_login("u1", verified=True, iss="https://securetoken.google.com/other-project")
    response = client.get("/me/profile", headers=headers)
    assert response.status_code == 401