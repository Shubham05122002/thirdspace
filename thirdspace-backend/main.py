import os
from contextlib import asynccontextmanager

import config  # noqa: F401  (loads .env)
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from db import (
    chat_links_collection,
    follows_collection,
    hides_collection,
    pending_messages_collection,
    plans_collection,
    posts_collection,
    reports_collection,
    tag_embeddings_collection,
    users_collection,
    group_invites_collection,
    group_pending_collection,
    groups_collection,
    notifications_collection,
)
from routes import (
    chat,
    follows,
    hidden,
    location,
    plans,
    posts,
    profile,
    recommendations,
    reports,
    settings,
    users,
    groups,
    notifications,
)
from services.chat_service import PENDING_TTL_SECONDS

ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")
    if o.strip()
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Safe to run on every startup (no-ops if the indexes exist)
    users_collection.create_index("userId", unique=True)
    users_collection.create_index(
        "username", unique=True, partialFilterExpression={"username": {"$type": "string"}}
    )
    users_collection.create_index([("location", "2dsphere")])
    tag_embeddings_collection.create_index([("model", 1), ("tag", 1)], unique=True)

    posts_collection.create_index([("createdAt", -1)])
    posts_collection.create_index([("createdAt", -1), ("_id", -1)])
    posts_collection.create_index([("userId", 1), ("createdAt", -1)])

    follows_collection.create_index([("followerId", 1), ("followeeId", 1)], unique=True)
    follows_collection.create_index([("followeeId", 1), ("createdAt", -1)])
    follows_collection.create_index([("followerId", 1), ("createdAt", -1)])

    # Undelivered messages vanish by themselves after 7 days
    pending_messages_collection.create_index("createdAt", expireAfterSeconds=PENDING_TTL_SECONDS)
    pending_messages_collection.create_index([("recipientId", 1), ("createdAt", 1)])
    pending_messages_collection.create_index([("senderId", 1), ("msgId", 1)], unique=True)
    chat_links_collection.create_index([("recipientId", 1), ("senderId", 1)], unique=True)
    chat_links_collection.create_index("senderId")

    reports_collection.create_index(
        [("reporterId", 1), ("targetType", 1), ("targetId", 1)], unique=True
    )
    reports_collection.create_index([("status", 1), ("createdAt", 1)])

    hides_collection.create_index([("userId", 1), ("targetId", 1)], unique=True)
    hides_collection.create_index("targetId")

    # Expired plans are hidden by every query; this also deletes them a day after they end
    plans_collection.create_index("expiresAt", expireAfterSeconds=24 * 60 * 60)
    plans_collection.create_index([("authorId", 1), ("expiresAt", 1)])
    plans_collection.create_index([("createdAt", -1)])
    
    groups_collection.create_index("memberIds")
    group_invites_collection.create_index([("groupId", 1), ("inviteeId", 1)], unique=True)
    group_invites_collection.create_index("inviteeId")
    group_pending_collection.create_index("createdAt", expireAfterSeconds=PENDING_TTL_SECONDS)
    group_pending_collection.create_index([("recipientId", 1), ("createdAt", 1)])
    group_pending_collection.create_index(
        [("groupId", 1), ("senderId", 1), ("msgId", 1), ("recipientId", 1)], unique=True
    )

    notifications_collection.create_index("createdAt", expireAfterSeconds=30 * 24 * 60 * 60)
    notifications_collection.create_index(
        [("userId", 1), ("type", 1), ("actorId", 1), ("key", 1)], unique=True
    )
    notifications_collection.create_index([("userId", 1), ("createdAt", -1)])
    notifications_collection.create_index([("userId", 1), ("readAt", 1)])

    yield


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(posts.router)
app.include_router(users.router)
app.include_router(profile.router)
app.include_router(location.router)
app.include_router(recommendations.router)
app.include_router(follows.router)
app.include_router(chat.router)
app.include_router(reports.router)
app.include_router(settings.router)
app.include_router(hidden.router)
app.include_router(plans.router)
app.include_router(groups.router)
app.include_router(notifications.router)