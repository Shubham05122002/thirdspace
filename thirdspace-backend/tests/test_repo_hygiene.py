"""Repo hygiene checks: runtime requirements, env vars, hardcoded ids, committed secrets.

Tests marked `pending(...)` describe work that is not done yet. They are strict xfail:
once you finish the item the test starts passing, pytest reports that as a failure
(XPASS strict), and that is your cue to delete the marker.
"""
import ast
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
FRONTEND_SRC = REPO / "thirdspace-frontend" / "src"

APP_FILES = ["main.py", "db.py", "config.py"]
APP_DIRS = ["routes", "services", "models", "scripts"]


def pending(item):
    return pytest.mark.xfail(strict=True, reason=f"pending: {item}")


def _app_sources():
    files = [BACKEND / f for f in APP_FILES if (BACKEND / f).exists()]
    for d in APP_DIRS:
        if (BACKEND / d).is_dir():
            files += sorted((BACKEND / d).rglob("*.py"))
    return files


# --------------------------------------------------------------------------- requirements

# import name -> pip distribution name. Add a line here when you import a new library.
IMPORT_TO_DIST = {
    "fastapi": "fastapi",
    "pydantic": "pydantic",
    "pymongo": "pymongo",
    "bson": "pymongo",
    "dotenv": "python-dotenv",
    "cachecontrol": "cachecontrol",
    "requests": "requests",
    "numpy": "numpy",
    "google.auth": "google-auth",
    "google.oauth2": "google-auth",
    "google.generativeai": "google-generativeai",
}

DEV_ONLY = {"pytest", "mongomock", "httpx", "pytest-cov", "coverage"}


def _third_party_imports():
    found = set()
    for path in _app_sources():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level:
                names = [node.module]
            else:
                continue
            for name in names:
                parts = name.split(".")
                top = ".".join(parts[:2]) if parts[0] == "google" else parts[0]
                found.add(top)
    local = {p.stem for p in BACKEND.iterdir() if p.suffix == ".py"}
    local |= {p.name for p in BACKEND.iterdir() if p.is_dir()}
    return found - set(sys.stdlib_module_names) - local


def _normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def _runtime_requirements():
    """{normalised name: full requirement line} from requirements.txt."""
    path = BACKEND / "requirements.txt"
    reqs = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        name = re.split(r"[=<>!~\[;\s]", line, maxsplit=1)[0]
        reqs[_normalize(name)] = line
    return reqs


def test_every_third_party_import_has_a_known_package():
    """Keeps IMPORT_TO_DIST honest. Fails when someone imports a library not in the map."""
    unmapped = _third_party_imports() - set(IMPORT_TO_DIST)
    assert not unmapped, f"add these imports to IMPORT_TO_DIST: {sorted(unmapped)}"


@pending("item 3: add thirdspace-backend/requirements.txt")
def test_runtime_requirements_file_exists():
    assert (BACKEND / "requirements.txt").is_file()


@pending("item 3: list every imported library in requirements.txt")
def test_every_imported_library_is_in_requirements():
    reqs = _runtime_requirements()
    missing = sorted(
        IMPORT_TO_DIST[m] for m in _third_party_imports()
        if _normalize(IMPORT_TO_DIST[m]) not in reqs
    )
    assert not missing, f"missing from requirements.txt: {missing}"


@pending("item 3: add uvicorn (the server that actually runs the app)")
def test_server_is_in_requirements():
    assert "uvicorn" in _runtime_requirements()


@pending("item 3: pin exact versions with ==")
def test_requirements_are_pinned():
    unpinned = [line for line in _runtime_requirements().values() if "==" not in line]
    assert not unpinned, f"pin these with ==: {unpinned}"


@pending("item 3: keep test tools out of runtime requirements")
def test_dev_tools_are_not_in_runtime_requirements():
    leaked = sorted(DEV_ONLY & set(_runtime_requirements()))
    assert not leaked, f"move to requirements-dev.txt: {leaked}"


# --------------------------------------------------------------------------- env vars

def _env_vars_read_by_app():
    names = set()
    for path in _app_sources():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            # os.getenv("X") / os.environ.get("X")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                is_getenv = node.func.attr == "getenv"
                is_environ_get = (
                    node.func.attr == "get"
                    and isinstance(node.func.value, ast.Attribute)
                    and node.func.value.attr == "environ"
                )
                if (is_getenv or is_environ_get) and node.args:
                    arg = node.args[0]
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        names.add(arg.value)
            # os.environ["X"]
            if (
                isinstance(node, ast.Subscript)
                and isinstance(node.value, ast.Attribute)
                and node.value.attr == "environ"
                and isinstance(node.slice, ast.Constant)
                and isinstance(node.slice.value, str)
            ):
                names.add(node.slice.value)
    return names


def _env_example_keys():
    text = (BACKEND / ".env.example").read_text(encoding="utf-8")
    return {
        line.split("=", 1)[0].strip()
        for line in text.splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    }


def test_every_env_var_the_backend_reads_is_documented_in_env_example():
    undocumented = _env_vars_read_by_app() - _env_example_keys()
    assert not undocumented, f"add to .env.example: {sorted(undocumented)}"


def test_env_example_has_no_real_looking_secrets():
    text = (BACKEND / ".env.example").read_text(encoding="utf-8")
    assert not re.search(r"AIza[0-9A-Za-z_\-]{35}", text)
    assert not re.search(r"mongodb(\+srv)?://[^\s:@/<]+:[^\s@<]{3,}@", text)


@pending("smaller item: delete or fix test_mongo.py (reads MONGODB_URI, the app uses MONGO_URI)")
def test_only_one_mongo_variable_name_is_used():
    offenders = [
        str(p.relative_to(BACKEND))
        for p in BACKEND.rglob("*.py")
        if "venv" not in p.parts and p != Path(__file__).resolve()
        and "MONGODB_URI" in p.read_text(encoding="utf-8", errors="ignore")
    ]
    assert not offenders, f"still using MONGODB_URI: {offenders}"


# --------------------------------------------------------------------------- hardcoded ids

@pending("item 5: remove the hardcoded Firebase project id fallback")
def test_no_hardcoded_firebase_project_id_in_source():
    pattern = "thirdspace-54d09"
    roots = _app_sources()
    if FRONTEND_SRC.is_dir():
        roots += [
            p for p in FRONTEND_SRC.rglob("*")
            if p.suffix in {".js", ".jsx"} and ".test." not in p.name
        ]
    offenders = [
        str(p) for p in roots
        if pattern in p.read_text(encoding="utf-8", errors="ignore")
    ]
    assert not offenders, f"hardcoded project id in: {offenders}"


# --------------------------------------------------------------------------- committed secrets

SECRET_PATTERNS = {
    "Google API key": re.compile(r"AIza[0-9A-Za-z_\-]{35}"),
    "Mongo URI with password": re.compile(r"mongodb(\+srv)?://[^\s:@/<]+:[^\s@<]{3,}@"),
    "private key": re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".woff", ".woff2", ".zip", ".pdf"}
SKIP_NAMES = {"package-lock.json", ".env.example"}


def _tracked_files():
    try:
        out = subprocess.run(
            ["git", "-C", str(REPO), "ls-files"],
            capture_output=True, text=True, timeout=30, check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        pytest.skip("git is not available or this is not a git checkout")
    return [REPO / line for line in out.splitlines() if line]


def test_no_env_or_credential_files_are_tracked():
    bad = []
    for path in _tracked_files():
        name = path.name
        is_env = name == ".env" or (name.startswith(".env.") and name != ".env.example")
        is_service_account = re.search(r"service.?account.*\.json$", name, re.I)
        if is_env or is_service_account:
            bad.append(str(path.relative_to(REPO)))
    assert not bad, f"remove from git (and rotate the keys): {bad}"


def test_no_secrets_in_tracked_files():
    hits = []
    for path in _tracked_files():
        if path.suffix.lower() in SKIP_SUFFIXES or path.name in SKIP_NAMES:
            continue
        if not path.is_file() or path.stat().st_size > 1_000_000:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for label, rx in SECRET_PATTERNS.items():
            if rx.search(text):
                hits.append(f"{path.relative_to(REPO)}: {label}")
    assert not hits, "secrets found (rotate them, then remove):\n" + "\n".join(hits)