import logging

from db import users_collection
from services.gemini_service import extract_hobbies
from services.similarity_service import refresh_user_vector

log = logging.getLogger(__name__)


def refresh_bio_tags_safe(user_id: str, bio: str):
    """Background task: tag the bio, then rebuild the user's vector.
    Never raises, because a Gemini hiccup must not break saving a bio."""
    try:
        tags = extract_hobbies(bio) if bio.strip() else []

        # Match on the bio text too, so a slow task can't overwrite the tags
        # of a bio the user has already edited again
        users_collection.update_one(
            {"userId": user_id, "bio": bio},
            {"$set": {"bioTags": tags}},
        )
        refresh_user_vector(user_id)
    except Exception:
        log.exception("Could not refresh bio tags for %s", user_id)