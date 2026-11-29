import os
import config  # noqa: F401  (loads .env)
from pymongo import MongoClient

uri = os.getenv("MONGO_URI")
if not uri:
    raise RuntimeError(
        "MONGO_URI is not set. Check that .env exists in thirdspace-backend/, "
        "is named exactly '.env', and is saved as UTF-8."
    )

client = MongoClient(uri)
db = client["thirdspace"]
posts_collection = db["posts"]
users_collection = db["users"]
tag_embeddings_collection = db["tag_embeddings"]
follows_collection = db["follows"]
pending_messages_collection = db["pending_messages"]
chat_links_collection = db["chat_links"]
reports_collection = db["reports"]
hides_collection = db["hides"]
plans_collection = db["plans"]
groups_collection = db["groups"]
group_invites_collection = db["group_invites"]
group_pending_collection = db["group_pending"]
notifications_collection = db["notifications"]