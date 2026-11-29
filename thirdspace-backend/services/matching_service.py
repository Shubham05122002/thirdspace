import numpy as np

from db import chat_links_collection, follows_collection, users_collection
from services.location_service import find_nearby_candidates, distance_label
from services.similarity_service import cosine_similarity, ensure_vector
from services.user_service import name_of

# Keep all tuning knobs here.
WEIGHTS = {"semantic": 0.60, "tags": 0.25, "personality": 0.10, "proximity": 0.05}

# Embedding cosines are compressed (unrelated hobbies still score high), so we
# stretch [FLOOR, CEILING] onto [0, 1]. Calibrated with `python -m scripts.eval_matching`;
# re-run it as real users arrive and adjust.
SEMANTIC_FLOOR = 0.93
SEMANTIC_CEILING = 0.99

TRAITS = ("extraversion", "agreeableness", "conscientiousness", "neuroticism", "openness")
MAX_RESULTS = 20
MAX_SHARED_TAGS = 5
MAX_SHOWN_INTERESTS = 8


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def semantic_signal(vec_a, vec_b):
    raw = cosine_similarity(np.array(vec_a), np.array(vec_b))
    scaled = _clamp((raw - SEMANTIC_FLOOR) / (SEMANTIC_CEILING - SEMANTIC_FLOOR))
    return scaled, raw


def tag_signal(map_a, map_b):
    """Weighted overlap: sum of min(weight_a, weight_b) over shared tags (0..1)."""
    wa = {h["tag"]: h["weight"] for h in map_a}
    wb = {h["tag"]: h["weight"] for h in map_b}
    shared = {t: min(wa[t], wb[t]) for t in wa.keys() & wb.keys()}
    ordered = sorted(shared, key=shared.get, reverse=True)
    return _clamp(sum(shared.values())), ordered


def personality_signal(scores_a, scores_b):
    if not scores_a or not scores_b:
        return None
    try:
        diffs = [abs(float(scores_a[t]) - float(scores_b[t])) for t in TRAITS]
    except (KeyError, TypeError, ValueError):
        return None
    return _clamp(1 - (sum(diffs) / len(diffs)) / 4)  # trait scores span 1..5


def proximity_signal(distance_m: float, radius_m: float):
    if radius_m <= 0:
        return None
    return _clamp(1 - distance_m / radius_m)


def combine(signals: dict) -> float:
    """Weighted average over the signals we actually have (missing ones are skipped)."""
    available = {k: v for k, v in signals.items() if v is not None}
    total_weight = sum(WEIGHTS[k] for k in available)
    if total_weight == 0:
        return 0.0
    return sum(WEIGHTS[k] * v for k, v in available.items()) / total_weight


def score_pair(me: dict, other: dict, radius_m: float):
    semantic, raw_cosine = semantic_signal(me["vector"], other["vector"])
    tag_overlap, shared = tag_signal(me["hobbyMap"], other["hobbyMap"])

    signals = {
        "semantic": semantic,
        "tags": tag_overlap,
        "personality": personality_signal(me.get("scores"), other.get("scores")),
        "proximity": proximity_signal(other["distanceM"], radius_m),
    }
    return combine(signals), shared, {**signals, "rawCosine": raw_cosine}


def recommend(user_id: str, radius_m: int, limit: int = MAX_RESULTS, with_signals: bool = False):
    """Nearby users ranked by compatibility.
    Returns None if the user hasn't shared a location, [] if there is nobody to rank."""
    candidates = find_nearby_candidates(user_id, radius_m)
    if candidates is None:
        return None

    me = ensure_vector(users_collection.find_one(
        {"userId": user_id},
        {"_id": 0, "userId": 1, "scores": 1, "hobbyMap": 1, "vector": 1, "vectorModel": 1},
    ))
    if me is None or not me.get("vector"):
        return []

    candidate_ids = [c["userId"] for c in candidates]

    # Who do I already follow, and who have I blocked? One query each for the whole list.
    followed = {
        row["followeeId"]
        for row in follows_collection.find(
            {"followerId": user_id, "followeeId": {"$in": candidate_ids}}, {"followeeId": 1}
        )
    }
    blocked = {
        row["senderId"]
        for row in chat_links_collection.find(
            {"recipientId": user_id, "senderId": {"$in": candidate_ids}, "status": "blocked"},
            {"senderId": 1},
        )
    }

    scored = []
    for cand in candidates:
        if cand["userId"] in blocked:
            continue

        cand = ensure_vector(cand)
        if not cand.get("vector"):
            continue

        score, shared, signals = score_pair(me, cand, radius_m)

        # Built field by field on purpose: never expose vectors, coordinates,
        # or personality scores of other users.
        item = {
            "userId": cand["userId"],
            "displayName": name_of(cand),
            "distanceLabel": distance_label(cand["distanceM"]),
            "compatibility": round(score * 100),
            "sharedTags": shared[:MAX_SHARED_TAGS],
            "interests": [h["tag"] for h in cand["hobbyMap"][:MAX_SHOWN_INTERESTS]],
            "isFollowing": cand["userId"] in followed,
        }
        if with_signals:
            item["signals"] = signals
        scored.append((score, item))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in scored[:limit]]