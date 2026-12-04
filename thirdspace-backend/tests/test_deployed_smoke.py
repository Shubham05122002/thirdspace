"""Post-deploy smoke test: run it against the LIVE backend right after each deploy
(items 6, 7 and 9). It is skipped unless SMOKE_BASE_URL is set, so a normal
`pytest` run never touches the network.

    # Mac/Linux
    SMOKE_BASE_URL=https://api.yourapp.com \
    SMOKE_FRONTEND_ORIGIN=https://yourapp.com \
    pytest tests/test_deployed_smoke.py -v

    # Windows PowerShell
    $env:SMOKE_BASE_URL="https://api.yourapp.com"
    $env:SMOKE_FRONTEND_ORIGIN="https://yourapp.com"
    pytest tests/test_deployed_smoke.py -v

Optional settings:
    SMOKE_FRONTEND_ORIGIN   your real site; turns on the "allowed origin" CORS check
    SMOKE_ID_TOKEN          a fresh Firebase ID token of a TEST account (expires in 1 hour);
                            turns on the logged-in check. Never use a real person's token.
    SMOKE_EXPECT_DOCS_HIDDEN=1   also require /docs and /openapi.json to be closed

Every test here only READS or sends requests that must be rejected. Nothing is created.
"""
import os
import time

import httpx
import pytest

BASE_URL = os.getenv("SMOKE_BASE_URL", "").rstrip("/")
FRONTEND_ORIGIN = os.getenv("SMOKE_FRONTEND_ORIGIN", "").rstrip("/")
ID_TOKEN = os.getenv("SMOKE_ID_TOKEN", "")
EVIL_ORIGIN = "https://evil.example.com"

pytestmark = pytest.mark.skipif(
    not BASE_URL, reason="set SMOKE_BASE_URL to run the post-deploy smoke test"
)


@pytest.fixture(scope="module")
def live():
    with httpx.Client(base_url=BASE_URL, timeout=15.0, follow_redirects=False) as session:
        yield session


def _preflight(live, origin, path="/posts"):
    return live.options(
        path,
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )


# --------------------------------------------------------------------------- the server is up (6, 9)

def test_uses_https_unless_local():
    local = BASE_URL.startswith(("http://localhost", "http://127.0.0.1"))
    assert BASE_URL.startswith("https://") or local, "production must be served over https"


def test_health_endpoint_is_up_and_quick(live):
    started = time.monotonic()
    response = live.get("/health")
    elapsed = time.monotonic() - started
    assert response.status_code == 200, response.text
    assert response.json() == {"status": "ok"}
    assert elapsed < 5, f"health check took {elapsed:.1f}s (cold start or slow database?)"


def test_health_check_does_not_leak_configuration(live):
    body = live.get("/health").text.lower()
    for secret_word in ("mongo", "gemini", "api_key", "password", "traceback"):
        assert secret_word not in body


# --------------------------------------------------------------------------- login is enforced (6)

@pytest.mark.parametrize("path", ["/me/profile", "/posts", "/me/settings", "/chat/inbox"])
def test_private_routes_need_a_login(live, path):
    assert live.get(path).status_code == 401


def test_garbage_token_is_401_not_a_crash(live):
    response = live.get("/me/profile", headers={"Authorization": "Bearer not-a-real-token"})
    assert response.status_code == 401
    assert response.headers["content-type"].startswith("application/json")


def test_bad_input_never_returns_a_stack_trace(live):
    response = live.post(
        "/posts",
        content=b"{not json",
        headers={"Content-Type": "application/json", "Authorization": "Bearer nope"},
    )
    assert response.status_code in (401, 422)
    assert "traceback" not in response.text.lower()
    assert 'file "' not in response.text.lower()


@pytest.mark.skipif(not ID_TOKEN, reason="set SMOKE_ID_TOKEN to a TEST account's token")
def test_a_real_login_works_end_to_end(live):
    response = live.get("/me/profile", headers={"Authorization": f"Bearer {ID_TOKEN}"})
    assert response.status_code == 200, response.text


# --------------------------------------------------------------------------- CORS is locked down (7)

def test_unknown_origin_is_not_allowed(live):
    response = _preflight(live, EVIL_ORIGIN)
    assert "access-control-allow-origin" not in response.headers


def test_cors_is_never_a_wildcard(live):
    response = _preflight(live, EVIL_ORIGIN)
    assert response.headers.get("access-control-allow-origin") != "*"


def test_localhost_is_not_allowed_in_production(live):
    if BASE_URL.startswith("http://"):
        pytest.skip("local server: localhost is expected to be allowed")
    response = _preflight(live, "http://localhost:5173")
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.skipif(not FRONTEND_ORIGIN, reason="set SMOKE_FRONTEND_ORIGIN to your real site")
def test_the_real_frontend_origin_is_allowed(live):
    response = _preflight(live, FRONTEND_ORIGIN)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == FRONTEND_ORIGIN


@pytest.mark.skipif(not FRONTEND_ORIGIN, reason="set SMOKE_FRONTEND_ORIGIN to your real site")
def test_a_lookalike_of_the_real_origin_is_not_allowed(live):
    host = FRONTEND_ORIGIN.split("://", 1)[1]
    lookalike = f"https://{host}.evil.com"
    response = _preflight(live, lookalike)
    assert "access-control-allow-origin" not in response.headers


# --------------------------------------------------------------------------- optional: close the API docs

@pytest.mark.skipif(
    os.getenv("SMOKE_EXPECT_DOCS_HIDDEN") != "1",
    reason="set SMOKE_EXPECT_DOCS_HIDDEN=1 if you decided to close the docs in production",
)
@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_api_docs_are_not_public(live, path):
    assert live.get(path).status_code == 404