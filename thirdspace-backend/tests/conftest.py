"""Shared test setup.

The real MongoDB, Gemini and Firebase are never touched:
  * `db` is replaced by an in-memory mongomock database BEFORE any app code is imported
  * Gemini calls (tags, embeddings) are replaced by small deterministic fakes
  * logins are faked by overriding the `current_user` dependency

$geoNear is not supported by mongomock, so nearby searches use the `geo` fixture,
which feeds a fixed set of distances through the real service code.
"""
import hashlib
import os
import sys
import types
from datetime import datetime, timedelta, timezone

os.environ["MONGO_URI"] = "mongodb://unused.invalid"
os.environ["GEMINI_API_KEY"] = "test-key"
os.environ["FIREBASE_PROJECT_ID"] = "test-project"

import mongomock
import numpy as np
import pytest

_database = mongomock.MongoClient()["thirdspace_test"]

_COLLECTIONS = {
    "posts_collection": "posts",
    "users_collection": "users",
    "tag_embeddings_collection": "tag_embeddings",
    "follows_collection": "follows",
    "pending_messages_collection": "pending_messages",
    "chat_links_collection": "chat_links",
    "reports_collection": "reports",
    "hides_collection": "hides",
    "plans_collection": "plans",
    "groups_collection": "groups",
    "group_invites_collection": "group_invites",
    "group_pending_collection": "group_pending",
    "notifications_collection": "notifications",
}

fake_db = types.ModuleType("db")
for _attr, _name in _COLLECTIONS.items():
    setattr(fake_db, _attr, _database[_name])
sys.modules["db"] = fake_db

# The unique indexes the real app creates at startup, so duplicate handling can be tested
fake_db.users_collection.create_index("userId", unique=True)
fake_db.follows_collection.create_index([("followerId", 1), ("followeeId", 1)], unique=True)
fake_db.pending_messages_collection.create_index([("senderId", 1), ("msgId", 1)], unique=True)
fake_db.chat_links_collection.create_index([("recipientId", 1), ("senderId", 1)], unique=True)
fake_db.reports_collection.create_index(
    [("reporterId", 1), ("targetType", 1), ("targetId", 1)], unique=True
)
fake_db.tag_embeddings_collection.create_index([("model", 1), ("tag", 1)], unique=True)
fake_db.hides_collection.create_index([("userId", 1), ("targetId", 1)], unique=True)
fake_db.group_invites_collection.create_index([("groupId", 1), ("inviteeId", 1)], unique=True)
fake_db.group_pending_collection.create_index(
    [("groupId", 1), ("senderId", 1), ("msgId", 1), ("recipientId", 1)], unique=True
)
fake_db.notifications_collection.create_index(
    [("userId", 1), ("type", 1), ("actorId", 1), ("key", 1)], unique=True
)

TRAITS = ("extraversion", "agreeableness", "conscientiousness", "neuroticism", "openness")

CONCEPTS = {
    "outdoors": {"hiking", "trekking", "camping", "rock climbing", "cycling"},
    "games": {"gaming", "board games", "esports"},
    "food": {"cooking", "baking", "coffee"},
}

KEYWORD_TAGS = {
    "hik": "hiking",
    "climb": "rock climbing",
    "bak": "baking",
    "coffee": "coffee",
    "game": "gaming",
}


def fake_embedding(tag: str) -> np.ndarray:
    """Tags in the same concept point the same way; unrelated concepts are orthogonal."""
    axis = 3
    for i, tags in enumerate(CONCEPTS.values()):
        if tag in tags:
            axis = i
    vec = np.zeros(8)
    vec[axis] = 1.0
    seed = int(hashlib.md5(tag.encode()).hexdigest()[:8], 16)
    vec[4:] = np.random.default_rng(seed).normal(0, 0.05, 4)
    return vec / np.linalg.norm(vec)


def fake_get_tag_embeddings(tags):
    from services.tags_service import normalize_tags

    return {t: fake_embedding(t) for t in normalize_tags(tags)}


def fake_extract_hobbies(text: str):
    lower = text.lower()
    return [tag for key, tag in KEYWORD_TAGS.items() if key in lower]


@pytest.fixture(autouse=True)
def _isolate(monkeypatch):
    for name in _database.list_collection_names():
        _database[name].delete_many({})

    from services import gemini_service, rate_limit_service

    gemini_service._memory_cache.clear()
    rate_limit_service._hits.clear()

    # mongomock's bulk_write does not understand newer pymongo operations, so apply them one by one
    def bulk_write(ops, **kwargs):
        for op in ops:
            fake_db.tag_embeddings_collection.update_one(op._filter, op._doc, upsert=op._upsert)

    monkeypatch.setattr(fake_db.tag_embeddings_collection, "bulk_write", bulk_write)

    monkeypatch.setattr("services.similarity_service.get_tag_embeddings", fake_get_tag_embeddings)
    monkeypatch.setattr("routes.posts.extract_hobbies", fake_extract_hobbies)
    monkeypatch.setattr("routes.plans.extract_hobbies", fake_extract_hobbies)
    monkeypatch.setattr("services.bio_service.extract_hobbies", fake_extract_hobbies)
    yield


@pytest.fixture
def app():
    from main import app as _app

    yield _app
    _app.dependency_overrides.clear()


@pytest.fixture
def client(app):
    from fastapi.testclient import TestClient

    return TestClient(app)


@pytest.fixture
def act_as(app, client):
    """Log in as someone for the following requests: c = act_as('u1')."""
    from services.auth_service import CurrentUser, current_user

    def _login(uid, email=None):
        app.dependency_overrides[current_user] = lambda: CurrentUser(
            uid=uid, email=email or f"{uid}@example.com"
        )
        return client

    return _login


_UNSET = object()


@pytest.fixture
def make_user():
    from db import users_collection

    def _make(uid, username=_UNSET, interests=("hiking", "camping", "coffee"),
              located=False, vector=False, **extra):
        doc = {
            "userId": uid,
            "email": f"{uid}@example.com",
            "interests": list(interests),
            "scores": {t: 3.0 for t in TRAITS},
            "onboardedAt": datetime.now(timezone.utc),
        }
        if username is _UNSET:
            username = uid
        if username is not None:
            doc["username"] = username
        if located:
            doc["location"] = {"type": "Point", "coordinates": [77.5, 12.9]}
            doc["locationUpdatedAt"] = datetime.now(timezone.utc)
        doc.update(extra)
        users_collection.insert_one(doc)
        if vector:
            from services.similarity_service import refresh_user_vector

            refresh_user_vector(uid)
        return doc

    return _make


@pytest.fixture
def make_post():
    from db import posts_collection

    def _make(uid, text="a post", tags=(), minutes_ago=0):
        doc = {
            "userId": uid,
            "text": text,
            "tags": list(tags),
            "createdAt": datetime.now(timezone.utc) - timedelta(minutes=minutes_ago),
        }
        posts_collection.insert_one(doc)
        return doc

    return _make


@pytest.fixture
def make_plan():
    from db import plans_collection

    def _make(author, text="Sunrise hike", tags=("hiking",), participants=(), spots=None,
              starts_in=None, expires_in=timedelta(days=3), minutes_ago=0):
        now = datetime.now(timezone.utc)
        doc = {
            "authorId": author,
            "text": text,
            "tags": list(tags),
            "startsAt": None if starts_in is None else now + starts_in,
            "expiresAt": now + expires_in,
            "spots": spots,
            "participantIds": list(participants),
            "createdAt": now - timedelta(minutes=minutes_ago),
        }
        plans_collection.insert_one(doc)
        return doc

    return _make


@pytest.fixture
def follow():
    from db import follows_collection

    def _follow(follower, followee, minutes_ago=0):
        follows_collection.insert_one({
            "followerId": follower,
            "followeeId": followee,
            "createdAt": datetime.now(timezone.utc) - timedelta(minutes=minutes_ago),
        })

    return _follow


@pytest.fixture
def mutual(follow):
    def _mutual(a, b):
        follow(a, b)
        follow(b, a)

    return _mutual


@pytest.fixture
def block():
    """block(a, b): a has blocked b."""
    from db import chat_links_collection

    def _block(blocker, blocked):
        chat_links_collection.insert_one(
            {"recipientId": blocker, "senderId": blocked, "status": "blocked"}
        )

    return _block


@pytest.fixture
def geo(monkeypatch):
    """Stands in for MongoDB's $geoNear. Set geo['near'] = {userId: metres} per test."""
    from db import users_collection

    state = {"near": {}, "pipeline": None}

    def aggregate(pipeline, *args, **kwargs):
        state["pipeline"] = pipeline
        stage = pipeline[0]["$geoNear"]
        project = next(s["$project"] for s in pipeline if "$project" in s)
        docs = []
        for uid, distance in state["near"].items():
            if distance > stage["maxDistance"]:
                continue
            doc = users_collection.find_one({"userId": uid}) or {}
            out = {k: doc[k] for k, v in project.items() if v == 1 and k in doc}
            out["userId"] = uid
            out["distanceM"] = distance
            docs.append(out)
        return iter(sorted(docs, key=lambda d: d["distanceM"]))

    monkeypatch.setattr(users_collection, "aggregate", aggregate)
    return state
