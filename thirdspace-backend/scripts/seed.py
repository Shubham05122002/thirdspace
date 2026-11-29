"""Create fake users around a point so matching quality can be judged.

    python -m scripts.seed                       # centre = a real user's stored location
    python -m scripts.seed --lat 40.71 --lng -74.00 --count 40
    python -m scripts.seed --clear               # delete all seed users
"""
import argparse
import math
import random
from datetime import datetime, timezone

from db import users_collection
from services.gemini_service import get_tag_embeddings
from services.personality_service import score_bfi10
from services.similarity_service import refresh_user_vector

MAX_ABS_LAT = 85  # near the poles the longitude maths breaks down

CLUSTERS = {
    "outdoors": ["hiking", "trekking", "camping", "trail running", "rock climbing", "nature photography", "cycling"],
    "gaming": ["video games", "board games", "esports", "tabletop rpg", "anime", "pc building", "streaming"],
    "foodies": ["cooking", "baking", "coffee", "restaurants", "wine tasting", "food photography", "gardening"],
    "creative": ["painting", "sketching", "pottery", "live music", "guitar", "writing", "photography"],
    "fitness": ["yoga", "running", "gym", "pilates", "swimming", "meditation", "cycling"],
}


def valid_centre(lat, lng) -> bool:
    return abs(lat) <= MAX_ABS_LAT and abs(lng) <= 180


def make_user(i, cluster, rng, lat, lng, spread_m):
    interests = set(rng.sample(CLUSTERS[cluster], rng.randint(4, 6)))
    if rng.random() < 0.5:  # a little cross-over, like real people
        other = rng.choice([c for c in CLUSTERS if c != cluster])
        interests.add(rng.choice(CLUSTERS[other]))

    answers = [rng.randint(1, 5) for _ in range(10)]

    # Uniform random point within spread_m of the centre
    dist = spread_m * math.sqrt(rng.random())
    angle = rng.random() * 2 * math.pi
    dlat = dist * math.cos(angle) / 111_320
    dlng = dist * math.sin(angle) / (111_320 * math.cos(math.radians(lat)))

    new_lat = max(-90.0, min(90.0, lat + dlat))
    new_lng = ((lng + dlng + 180) % 360) - 180  # wrap across the antimeridian

    now = datetime.now(timezone.utc)
    return {
        "userId": f"seed-{i:03d}",
        "email": f"{cluster}{i}@seed.test",
        "username": f"{cluster}_{i:02d}",
        "answers": answers,
        "scores": score_bfi10(answers),
        "interests": sorted(interests),
        "cluster": cluster,
        "isSeed": True,
        "onboardedAt": now,
        "location": {
            "type": "Point",
            "coordinates": [round(new_lng, 3), round(new_lat, 3)],
        },
        "locationUpdatedAt": now,
    }


def pick_centre_from_real_user():
    candidates = users_collection.find(
        {"isSeed": {"$ne": True}, "location": {"$exists": True}}
    )
    for user in candidates:
        lng, lat = user["location"]["coordinates"]
        name = user.get("email", user["userId"])
        if valid_centre(lat, lng):
            print(f"Using {name}'s location as the centre.")
            return lat, lng
        print(f"Skipping {name}: stored location ({lat}, {lng}) looks invalid. "
              "Refresh it from the Nearby page.")
    return None, None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lat", type=float)
    parser.add_argument("--lng", type=float)
    parser.add_argument("--count", type=int, default=40)
    parser.add_argument("--spread", type=int, default=1500, help="metres around the centre")
    parser.add_argument("--clear", action="store_true")
    args = parser.parse_args()

    if args.clear:
        result = users_collection.delete_many({"isSeed": True})
        print(f"Deleted {result.deleted_count} seed users.")
        return

    lat, lng = args.lat, args.lng
    if lat is None or lng is None:
        lat, lng = pick_centre_from_real_user()
        if lat is None:
            print("No real user has a usable stored location. Open the Nearby page once, "
                  "or pass --lat and --lng.")
            return

    if not valid_centre(lat, lng):
        print(f"Centre ({lat}, {lng}) is out of range. Latitude must be within "
              f"+/-{MAX_ABS_LAT} and longitude within +/-180.")
        return

    users_collection.create_index([("location", "2dsphere")])

    rng = random.Random(42)  # deterministic: same seed users every run
    names = list(CLUSTERS)
    users = [
        make_user(i, names[i % len(names)], rng, lat, lng, args.spread)
        for i in range(args.count)
    ]

    all_tags = sorted({t for u in users for t in u["interests"]})
    print(f"Embedding {len(all_tags)} unique tags (one batched API call)...")
    get_tag_embeddings(all_tags)

    for u in users:
        users_collection.update_one({"userId": u["userId"]}, {"$set": u}, upsert=True)
        refresh_user_vector(u["userId"])

    print(f"Created {len(users)} seed users around ({lat:.3f}, {lng:.3f}). "
          "Remove them later with: python -m scripts.seed --clear")


if __name__ == "__main__":
    main()