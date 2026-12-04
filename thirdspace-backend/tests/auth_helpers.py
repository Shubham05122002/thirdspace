"""Shared fixture for tests that must go through the REAL login check.

The normal `act_as` fixture replaces `current_user`, which skips token handling
completely. Rules that live inside the login check (email verified, suspended
account) can only be tested by letting the real code run. This fixture fakes only
Google's signature check and lets you choose what the token says.

Import it in a test file with:
    from .auth_helpers import firebase_login  # noqa: F401
"""
import pytest


@pytest.fixture
def firebase_login(monkeypatch):
    """headers = firebase_login("u1", verified=False) -> Authorization header to send."""
    from services.auth_service import ISSUER

    def _login(uid="u1", verified=True, provider="password", **extra_claims):
        claims = {
            "sub": uid,
            "iss": ISSUER,
            "email": f"{uid}@example.com",
            "email_verified": verified,
            "firebase": {"sign_in_provider": provider},
            **extra_claims,
        }
        monkeypatch.setattr(
            "services.auth_service.id_token.verify_firebase_token",
            lambda token, request, **kwargs: claims,
        )
        return {"Authorization": "Bearer fake-token"}

    return _login
