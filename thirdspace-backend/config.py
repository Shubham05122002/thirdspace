import os
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def is_production() -> bool:
    return os.getenv("ENVIRONMENT", "").strip().lower() == "production"


def _env(name: str) -> str:
    return (os.getenv(name) or "").strip()


def _missing(name: str) -> RuntimeError:
    return RuntimeError(f"{name} is not set. It is required when ENVIRONMENT=production.")


def firebase_project_id() -> str:
    value = _env("FIREBASE_PROJECT_ID")
    if value:
        return value
    if is_production():
        raise _missing("FIREBASE_PROJECT_ID")
    return "thirdspace-local"  # development only: set the real id in .env to log in


def gemini_api_key():
    value = _env("GEMINI_API_KEY")
    if not value and is_production():
        raise _missing("GEMINI_API_KEY")
    return value or None


def allowed_origins() -> list[str]:
    raw = _env("ALLOWED_ORIGINS")
    if not raw:
        if is_production():
            raise _missing("ALLOWED_ORIGINS")
        raw = "http://localhost:5173"
    origins = [
        o.strip().rstrip("/")
        for o in raw.split(",")
        if o.strip()
    ]
    if is_production():
        for origin in origins:
            parsed = urlparse(origin)
            if origin == "*" or parsed.scheme != "https" or parsed.hostname in _LOCAL_HOSTS:
                raise RuntimeError(
                    f"ALLOWED_ORIGINS contains {origin!r}, which is not allowed in "
                    "production. Use your real https site."
                )
    return origins