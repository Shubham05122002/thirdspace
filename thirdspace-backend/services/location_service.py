import math
from datetime import datetime, timedelta, timezone

from db import users_collection

LOCATION_MAX_AGE = timedelta(days=7)    # how long other people can find you after your last update
VIEWER_MAX_AGE = timedelta(hours=24)    # how recent YOUR location must be to see what's nearby
MIN_RADIUS_M = 1000
MAX_RADIUS_M = 5000
MAX_CANDIDATES = 200


def _round_coord(value: float) -> float:
    return round(value, 3)  # ~110 m precision


def _utc(dt):
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def save_location(user_id: str, lat: float, lng: float) -> str:
    """Returns 'saved', 'no_profile' (not onboarded yet) or 'paused'."""
    profile = users_collection.find_one({"userId": user_id}, {"settings": 1})
    if profile is None:
        return "no_profile"
    if (profile.get("settings") or {}).get("locationPaused"):
        return "paused"

    users_collection.update_one(
        {"userId": user_id},
        {"$set": {
            # GeoJSON order is [longitude, latitude]
            "location": {
                "type": "Point",
                "coordinates": [_round_coord(lng), _round_coord(lat)],
            },
            "locationUpdatedAt": datetime.now(timezone.utc),
        }},
    )
    return "saved"


def clear_location(user_id: str) -> None:
    """Remove the stored position. No upsert: a missing profile stays missing."""
    users_collection.update_one(
        {"userId": user_id},
        {"$unset": {"location": "", "locationUpdatedAt": ""}},
    )


def distance_label(meters: float) -> str:
    if meters < 1000:
        return "within 1 km"
    return f"within {math.ceil(meters / 1000)} km"

def _viewer_location(user_id: str):
    """Your stored position, but only if it is recent and sharing isn't paused."""
    me = users_collection.find_one(
        {"userId": user_id}, {"location": 1, "locationUpdatedAt": 1, "settings": 1}
    )
    if not me or "location" not in me:
        return None
    if (me.get("settings") or {}).get("locationPaused"):
        return None

    updated = _utc(me.get("locationUpdatedAt"))
    if updated is None or datetime.now(timezone.utc) - updated > VIEWER_MAX_AGE:
        return None
    return me["location"]


def has_fresh_location(user_id: str) -> bool:
    return _viewer_location(user_id) is not None


def _geo_near(user_id: str, radius_m: int, project: dict):
    """Nearby users, nearest first. None if you have no recent location to search from."""
    near = _viewer_location(user_id)
    if near is None:
        return None

    cutoff = datetime.now(timezone.utc) - LOCATION_MAX_AGE

    pipeline = [
        {"$geoNear": {  # must be the first stage
            "near": near,
            "distanceField": "distanceM",
            "maxDistance": radius_m,
            "spherical": True,
            "query": {
                "userId": {"$ne": user_id},
                "locationUpdatedAt": {"$gte": cutoff},
                "settings.locationPaused": {"$ne": True},
            },
        }},
        {"$limit": MAX_CANDIDATES},
        {"$project": project},
    ]
    return list(users_collection.aggregate(pipeline))


def find_nearby_candidates(user_id: str, radius_m: int):
    """Raw candidate documents (internal use only: contains vectors/scores)."""
    return _geo_near(user_id, radius_m, {
        "_id": 0, "userId": 1, "username": 1, "interests": 1, "scores": 1,
        "hobbyMap": 1, "vector": 1, "vectorModel": 1, "distanceM": 1,
    })


def find_nearby_distances(user_id: str, radius_m: int):
    """{userId: distance in metres}, nearest first. None if you have no recent location."""
    docs = _geo_near(user_id, radius_m, {"_id": 0, "userId": 1, "distanceM": 1})
    if docs is None:
        return None
    return {d["userId"]: d["distanceM"] for d in docs}


def find_nearby_user_ids(user_id: str, radius_m: int):
    """Just the IDs, for features that only need to know who is nearby."""
    distances = find_nearby_distances(user_id, radius_m)
    if distances is None:
        return None
    return list(distances)