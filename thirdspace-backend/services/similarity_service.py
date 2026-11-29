import logging
from collections import Counter
from datetime import datetime, timezone

import numpy as np
from numpy.linalg import norm

from db import posts_collection, users_collection
from services.gemini_service import get_tag_embeddings, VECTOR_MODEL_ID
from services.tags_service import normalize_tag

log = logging.getLogger(__name__)


def compute_hobby_map(user_id: str):
    tag_counts = Counter()

    for post in posts_collection.find({"userId": user_id}, {"tags": 1}):
        for tag in post.get("tags", []):
            norm_tag = normalize_tag(tag)
            if norm_tag:
                tag_counts[norm_tag] += 1

    profile = users_collection.find_one({"userId": user_id}, {"interests": 1, "bioTags": 1})
    if profile:
        # Picked interests and tags found in the bio count once each
        for tag in profile.get("interests", []) + profile.get("bioTags", []):
            norm_tag = normalize_tag(tag)
            if norm_tag:
                tag_counts[norm_tag] += 1

    total = sum(tag_counts.values())
    if total == 0:
        return []

    return [
        {"tag": tag, "count": count, "weight": round(count / total, 4)}
        for tag, count in tag_counts.most_common()
    ]


def get_user_vector(hobbies: list):
    if not hobbies:
        return None

    embeddings = get_tag_embeddings([h["tag"] for h in hobbies])
    vectors = [embeddings[h["tag"]] for h in hobbies]
    weights = [h["weight"] for h in hobbies]

    return np.average(vectors, axis=0, weights=weights)


def cosine_similarity(v1, v2) -> float:
    denom = norm(v1) * norm(v2)
    if denom == 0:
        return 0.0
    return float(np.dot(v1, v2) / denom)


def refresh_user_vector(user_id: str):
    """Recompute and store a user's hobby map + vector. Returns (hobby_map, vector).

    No upsert on purpose: a user with no profile must not get a bare document,
    because /me/profile would then report onboarded=True.
    """
    hobbies = compute_hobby_map(user_id)
    vector = get_user_vector(hobbies)

    if vector is None:
        users_collection.update_one(
            {"userId": user_id},
            {"$unset": {"vector": "", "hobbyMap": "", "vectorModel": "", "vectorUpdatedAt": ""}},
        )
        return [], None

    hobby_map = [{"tag": h["tag"], "weight": h["weight"]} for h in hobbies]
    users_collection.update_one(
        {"userId": user_id},
        {"$set": {
            "hobbyMap": hobby_map,
            "vector": vector.tolist(),
            "vectorModel": VECTOR_MODEL_ID,
            "vectorUpdatedAt": datetime.now(timezone.utc),
        }},
    )
    return hobby_map, vector


def refresh_user_vector_safe(user_id: str):
    """For background tasks: a Gemini hiccup must never break a post or signup."""
    try:
        refresh_user_vector(user_id)
    except Exception:
        log.exception("Could not refresh vector for %s", user_id)


def ensure_vector(doc):
    """Lazily build a vector for users who don't have a current one yet."""
    if doc is None:
        return None
    if doc.get("vector") and doc.get("vectorModel") == VECTOR_MODEL_ID:
        return doc

    hobby_map, vector = refresh_user_vector(doc["userId"])
    if vector is not None:
        doc["hobbyMap"] = hobby_map
        doc["vector"] = vector.tolist()
        doc["vectorModel"] = VECTOR_MODEL_ID
    else:
        doc.pop("vector", None)
    return doc