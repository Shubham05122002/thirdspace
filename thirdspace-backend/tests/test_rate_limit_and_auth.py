import types

import pytest
from fastapi import HTTPException
from google.auth import exceptions as google_exceptions

from services import auth_service, rate_limit_service
from services.rate_limit_service import rate_limit


# ------------------------------------------------------------ rate limiter

def test_allows_calls_up_to_the_limit_then_blocks():
    check = rate_limit("t", 2, 60)
    check(me="u1")
    check(me="u1")
    with pytest.raises(HTTPException) as err:
        check(me="u1")
    assert err.value.status_code == 429


def test_limits_are_separate_per_user_and_per_action():
    check = rate_limit("a", 1, 60)
    other_action = rate_limit("b", 1, 60)
    check(me="u1")
    check(me="u2")  # another user is unaffected
    other_action(me="u1")  # another action is unaffected
    with pytest.raises(HTTPException):
        check(me="u1")


def test_window_expires(monkeypatch):
    clock = {"now": 1000.0}
    monkeypatch.setattr(
        rate_limit_service, "time", types.SimpleNamespace(monotonic=lambda: clock["now"])
    )
    check = rate_limit("t", 1, 60)
    check(me="u1")
    clock["now"] += 30
    with pytest.raises(HTTPException):
        check(me="u1")
    clock["now"] += 31  # more than 60s after the first call
    check(me="u1")


# ------------------------------------------------------------------ login

def _call(header):
    return auth_service.current_user(authorization=header)


@pytest.mark.parametrize("header", [None, "", "Basic abc", "Bearer", "Bearer   ", "abc"])
def test_missing_or_malformed_header_is_401(header):
    with pytest.raises(HTTPException) as err:
        _call(header)
    assert err.value.status_code == 401
    assert err.value.detail == "Please log in"
    assert err.value.headers == {"WWW-Authenticate": "Bearer"}


def _verifier(monkeypatch, result=None, error=None, seen=None):
    def verify(token, request, audience=None, clock_skew_in_seconds=0):
        if seen is not None:
            seen.update(token=token, audience=audience)
        if error:
            raise error
        return result

    monkeypatch.setattr(auth_service.id_token, "verify_firebase_token", verify)


def test_valid_token_returns_the_user(monkeypatch):
    seen = {}
    claims = {"sub": "u1", "iss": auth_service.ISSUER, "email": "a@b.com"}
    _verifier(monkeypatch, result=claims, seen=seen)

    user = _call("Bearer  my-token ")
    assert (user.uid, user.email) == ("u1", "a@b.com")
    assert seen == {"token": "my-token", "audience": "test-project"}


def test_scheme_is_case_insensitive(monkeypatch):
    _verifier(monkeypatch, result={"sub": "u1", "iss": auth_service.ISSUER})
    assert _call("bearer tok").uid == "u1"


def test_invalid_or_expired_token_is_401(monkeypatch):
    _verifier(monkeypatch, error=ValueError("expired"))
    with pytest.raises(HTTPException) as err:
        _call("Bearer tok")
    assert err.value.status_code == 401
    assert "invalid or expired" in err.value.detail


def test_unreachable_google_keys_is_503_not_401(monkeypatch):
    _verifier(monkeypatch, error=google_exceptions.TransportError("down"))
    with pytest.raises(HTTPException) as err:
        _call("Bearer tok")
    assert err.value.status_code == 503


@pytest.mark.parametrize("claims", [
    {"sub": "u1", "iss": "https://evil.example/test-project"},
    {"iss": auth_service.ISSUER},
    {"sub": "", "iss": auth_service.ISSUER},
    {},
])
def test_token_for_another_project_or_without_user_is_401(monkeypatch, claims):
    _verifier(monkeypatch, result=claims)
    with pytest.raises(HTTPException) as err:
        _call("Bearer tok")
    assert err.value.status_code == 401
