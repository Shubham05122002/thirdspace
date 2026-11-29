import os
from dataclasses import dataclass

import cachecontrol
import config  # noqa: F401  (loads .env)
import requests
from fastapi import Depends, Header, HTTPException
from google.auth import exceptions as google_exceptions
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

PROJECT_ID = os.getenv("FIREBASE_PROJECT_ID", "thirdspace-54d09")
ISSUER = f"https://securetoken.google.com/{PROJECT_ID}"
CERT_TIMEOUT_S = 10

_CHALLENGE = {"WWW-Authenticate": "Bearer"}


class _Request(google_requests.Request):
    """Same as the standard transport, but with a short timeout so a blocked
    network fails fast instead of hanging."""

    def __call__(self, url, method="GET", body=None, headers=None, timeout=CERT_TIMEOUT_S, **kwargs):
        return super().__call__(url, method, body, headers, timeout, **kwargs)


# CacheControl keeps Google's signing keys until they expire, so they are not
# downloaded again on every request.
_request = _Request(session=cachecontrol.CacheControl(requests.session()))


@dataclass(frozen=True)
class CurrentUser:
    uid: str
    email: str | None


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status_code=401, detail=detail, headers=_CHALLENGE)


def current_user(authorization: str | None = Header(default=None)) -> CurrentUser:
    """Verify the Firebase ID token and return who is calling."""
    if not authorization:
        raise _unauthorized("Please log in")

    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise _unauthorized("Please log in")

    try:
        claims = id_token.verify_firebase_token(
            token.strip(), _request, audience=PROJECT_ID, clock_skew_in_seconds=10
        )
    except google_exceptions.TransportError:
        # Google's keys could not be fetched: our side or the network, not the user's fault
        raise HTTPException(
            status_code=503, detail="Could not verify your login right now. Try again."
        )
    except ValueError:
        raise _unauthorized("Your login is invalid or expired")

    uid = claims.get("sub") if claims else None
    if not uid or claims.get("iss") != ISSUER:
        raise _unauthorized("Your login is invalid or expired")

    return CurrentUser(uid=uid, email=claims.get("email"))


def current_user_id(user: CurrentUser = Depends(current_user)) -> str:
    return user.uid