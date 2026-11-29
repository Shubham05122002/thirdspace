import re

from db import users_collection

FALLBACK_NAME = "new member"

_USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9_.]{2,19}$")
_RESERVED = {
    "admin", "administrator", "support", "help", "thirdspace", "moderator", "mod",
    "official", "staff", "system", "root", "null", "undefined", "me", "you",
    "someone", "anonymous",
}


def name_of(profile) -> str:
    """The public name for a user document (FALLBACK_NAME until they pick a username)."""
    return (profile or {}).get("username") or FALLBACK_NAME


def display_names(user_ids) -> dict[str, str]:
    """Public names for many users with a single query."""
    ids = list({uid for uid in user_ids if uid})
    if not ids:
        return {}
    return {
        u["userId"]: name_of(u)
        for u in users_collection.find(
            {"userId": {"$in": ids}}, {"_id": 0, "userId": 1, "username": 1}
        )
    }


def validate_username(raw: str) -> str:
    """Returns the normalised username or raises ValueError with a message for the user."""
    name = (raw or "").strip().lower()
    if not _USERNAME_RE.match(name) or ".." in name:
        raise ValueError(
            "Use 3 to 20 letters, numbers, dots or underscores, starting with a letter or number"
        )
    if name in _RESERVED:
        raise ValueError("That username is not available")
    return name