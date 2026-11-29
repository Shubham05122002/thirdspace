"""Tag bios that were saved before bio tagging existed.

    python -m scripts.backfill_bio_tags
"""
from db import users_collection
from services.bio_service import refresh_bio_tags_safe


def main():
    users = users_collection.find(
        {"bio": {"$type": "string", "$ne": ""}}, {"_id": 0, "userId": 1, "bio": 1}
    )
    count = 0
    for user in users:
        refresh_bio_tags_safe(user["userId"], user["bio"])
        count += 1
        print("Updated", user["userId"])
    print(f"Done: {count} bios tagged.")


if __name__ == "__main__":
    main()