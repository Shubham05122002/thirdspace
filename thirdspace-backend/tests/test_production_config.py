"""Production configuration, CORS and health checks (items 5, 7 and 9).

`pending(...)` tests are strict xfail: they describe work you have not done yet.
When you finish the item, the test starts passing, pytest flags it (XPASS strict),
and you delete the marker.

ASSUMPTION: production mode is switched on with the environment variable
ENVIRONMENT=production. If you pick another name, change PROD_FLAG below.
"""
import importlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]

PROD_FLAG = {"ENVIRONMENT": "production"}
CONFIG_KEYS = (
    "ENVIRONMENT",
    "MONGO_URI",
    "MONGODB_URI",
    "GEMINI_API_KEY",
    "FIREBASE_PROJECT_ID",
    "ALLOWED_ORIGINS",
)
COMPLETE_PROD_ENV = {
    **PROD_FLAG,
    "MONGO_URI": "mongodb://unused.invalid",
    "GEMINI_API_KEY": "some-key",
    "FIREBASE_PROJECT_ID": "my-prod-project",
    "ALLOWED_ORIGINS": "https://app.example.com",
}


def pending(item):
    return pytest.mark.xfail(strict=True, reason=f"pending: {item}")


# --------------------------------------------------------------------------- startup checks
#
# These start the app in a fresh Python process, so they see exactly what a real
# deploy would see. load_dotenv is switched off so a local .env file cannot hide a
# missing variable.

def _boot(env_overrides):
    env = {k: v for k, v in os.environ.items() if k not in CONFIG_KEYS}
    env.update(env_overrides)
    code = (
        "import dotenv; dotenv.load_dotenv = lambda *a, **k: False; "
        "import main"
    )
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=BACKEND, env=env, capture_output=True, text=True, timeout=120,
    )


def test_production_boots_with_complete_config():
    result = _boot(COMPLETE_PROD_ENV)
    assert result.returncode == 0, result.stderr[-1500:]


def test_development_boots_without_optional_config():
    """Local development must keep working with only the bare minimum set."""
    result = _boot({"MONGO_URI": "mongodb://unused.invalid", "GEMINI_API_KEY": "k"})
    assert result.returncode == 0, result.stderr[-1500:]


@pytest.mark.parametrize(
    "missing",
    [
        "MONGO_URI",
        pytest.param("FIREBASE_PROJECT_ID", marks=pending("item 5: no silent default project id")),
        pytest.param("ALLOWED_ORIGINS", marks=pending("item 5: no silent localhost origin in production")),
        pytest.param("GEMINI_API_KEY", marks=pending("item 5: fail fast without a Gemini key")),
    ],
)
def test_production_refuses_to_start_when_a_variable_is_missing(missing):
    env = {k: v for k, v in COMPLETE_PROD_ENV.items() if k != missing}
    result = _boot(env)
    assert result.returncode != 0, f"app started in production without {missing}"
    assert missing in result.stderr, f"error should name {missing}:\n{result.stderr[-800:]}"


@pytest.mark.parametrize(
    "origins",
    [
        pytest.param("*", marks=pending("item 7: no wildcard CORS in production")),
        pytest.param("http://localhost:5173", marks=pending("item 7: no localhost CORS in production")),
        pytest.param(
            "https://app.example.com,http://localhost:5173",
            marks=pending("item 7: no localhost CORS in production"),
        ),
    ],
)
def test_production_rejects_unsafe_cors_origins(origins):
    result = _boot({**COMPLETE_PROD_ENV, "ALLOWED_ORIGINS": origins})
    assert result.returncode != 0, f"app started in production with ALLOWED_ORIGINS={origins}"


# --------------------------------------------------------------------------- CORS behaviour

def _preflight(client, origin, path="/posts"):
    return client.options(
        path,
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )


def test_default_frontend_origin_is_allowed(client):
    response = _preflight(client, "http://localhost:5173")
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_unknown_origin_is_not_allowed(client):
    response = _preflight(client, "https://evil.example.com")
    assert "access-control-allow-origin" not in response.headers


def test_cors_is_never_a_wildcard(client):
    response = _preflight(client, "https://evil.example.com")
    assert response.headers.get("access-control-allow-origin") != "*"
    response = _preflight(client, "http://localhost:5173")
    assert response.headers.get("access-control-allow-origin") != "*"


def test_unknown_origin_gets_no_cors_header_on_a_normal_request(client):
    response = client.get("/posts", headers={"Origin": "https://evil.example.com"})
    assert response.status_code == 401  # still needs a login
    assert "access-control-allow-origin" not in response.headers


@pytest.fixture
def reload_main(monkeypatch):
    """Rebuild the app with a different ALLOWED_ORIGINS, then restore it afterwards."""
    import main

    def _reload(origins):
        monkeypatch.setenv("ALLOWED_ORIGINS", origins)
        return importlib.reload(main)

    yield _reload
    monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)
    importlib.reload(main)


def test_allowed_origins_list_is_split_and_trimmed(reload_main):
    from fastapi.testclient import TestClient

    module = reload_main(" https://app.example.com , https://staging.example.com ,, ")
    assert module.ALLOWED_ORIGINS == ["https://app.example.com", "https://staging.example.com"]

    client = TestClient(module.app)
    for origin in ("https://app.example.com", "https://staging.example.com"):
        response = _preflight(client, origin)
        assert response.headers["access-control-allow-origin"] == origin

    # the old default must no longer be allowed once real origins are configured
    response = _preflight(client, "http://localhost:5173")
    assert "access-control-allow-origin" not in response.headers


def test_origin_match_is_exact_not_a_prefix(reload_main):
    from fastapi.testclient import TestClient

    module = reload_main("https://app.example.com")
    client = TestClient(module.app)
    for sneaky in (
        "https://app.example.com.evil.com",
        "http://app.example.com",
        "https://evil-app.example.com",
    ):
        response = _preflight(client, sneaky)
        assert "access-control-allow-origin" not in response.headers, sneaky


# --------------------------------------------------------------------------- health check

@pending("item 9: add a GET /health route")
def test_health_endpoint_needs_no_login(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pending("item 9: add a GET /health route")
def test_health_endpoint_does_not_leak_configuration(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.text.lower()
    for secret_word in ("mongo", "gemini", "api_key", "password", "uri"):
        assert secret_word not in body


@pending("item 9: add a GET /health route")
def test_health_endpoint_is_reachable_from_a_monitoring_service(client):
    """Uptime monitors send no Origin header and no token."""
    response = client.get("/health", headers={})
    assert response.status_code == 200