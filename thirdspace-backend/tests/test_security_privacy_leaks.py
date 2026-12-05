"""Privacy: what other people's data may appear in responses (security batch A).

A small world is built (two people who are nearby, follow each other, share a group,
have posted, planned and chatted). Then EVERY endpoint that returns other people's
data is called as one of them, and the raw response text is scanned for things that
must never leave the server: email addresses, coordinates, personality answers or
scores, matching vectors, internal timestamps.

If you add a new field to a response on purpose, the "contract" tests at the bottom
tell you which list to update. If a scan fails, a private value is leaking.
"""
import re
from datetime import datetime, timezone

import pytest

NOW = lambda: datetime.now(timezone.utc)  # noqa: E731

# Words that must never appear in any response about other people.
FORBIDDEN = [
    "@example.com",       # any email address
    "coordinates",        # stored location
    "locationupdatedat",
    "vector",             # matching vectors
    "answers",            # raw personality answers
    "hobbymap",
    "vectormodel",
    "lastactiveat",       # exact activity time (only a coarse label may be shown)
    '"email"',
]


@pytest.fixture
def world(make_user, make_post, make_plan, follow, geo):
    """alice and bob are nearby, mutual followers and in one group. Bob is the viewer."""
    from db import (
        group_pending_collection,
        groups_collection,
        notifications_collection,
        pending_messages_collection,
    )

    make_user("alice", located=True, vector=True, bio="I love hiking and tea",
              answers=[4] * 10, lastActiveAt=NOW())
    make_user("bob", located=True, vector=True, answers=[2] * 10)
    follow("bob", "alice")
    follow("alice", "bob")
    make_post("alice", text="hello from alice", tags=("hiking",))
    make_plan("alice", text="Sunrise hike", participants=["bob"])
    geo["near"] = {"alice": 400}

    group = {"name": "Hikers", "creatorId": "alice", "adminIds": ["alice"],
             "memberIds": ["alice", "bob"], "createdAt": NOW()}
    groups_collection.insert_one(group)
    pending_messages_collection.insert_one({
        "senderId": "alice", "recipientId": "bob", "msgId": "msg-alice-1",
        "text": "see you there", "createdAt": NOW(),
    })
    group_pending_collection.insert_one({
        "groupId": str(group["_id"]), "senderId": "alice", "recipientId": "bob",
        "msgId": "gmsg-alice-1", "text": "hello group", "createdAt": NOW(),
    })
    notifications_collection.insert_one({
        "userId": "bob", "type": "follow", "actorId": "alice", "key": "", "data": {},
        "createdAt": NOW(), "readAt": None,
    })
    return {"group_id": str(group["_id"])}


def _endpoints(group_id):
    return [
        "/users/alice/public",
        "/users/alice/followers",
        "/users/alice/following",
        "/posts?scope=everyone",
        "/posts?scope=following",
        "/posts?scope=nearby",
        "/me/recommendations",
        "/plans",
        f"/groups/{group_id}",
        "/groups",
        "/me/group-invites",
        "/me/group-inbox",
        "/chat/inbox",
        "/me/notifications",
        "/me/hidden",
    ]


def test_no_response_about_other_people_contains_private_data(act_as, world):
    client = act_as("bob")
    for path in _endpoints(world["group_id"]):
        response = client.get(path)
        assert response.status_code == 200, f"{path} -> {response.status_code}: {response.text[:200]}"
        text = response.text.lower()
        for word in FORBIDDEN:
            assert word not in text, f"{path} leaks {word!r}"


def test_the_scan_is_not_vacuous(act_as, world):
    """Proves the world really produces data, so an empty response cannot pass the scan above."""
    client = act_as("bob")
    assert "hello from alice" in client.get("/posts?scope=everyone").text
    assert "Sunrise hike" in client.get("/plans").text
    assert len(client.get("/me/recommendations").json()["recommendations"]) == 1
    assert "see you there" in client.get("/chat/inbox").text
    assert "hello group" in client.get("/me/group-inbox").text
    assert len(client.get("/me/notifications").json()["notifications"]) == 1


def test_my_own_profile_does_not_include_my_email(act_as, world):
    response = act_as("bob").get("/me/profile")
    assert response.status_code == 200
    assert "@example.com" not in response.text
    assert "email" not in response.json()


def test_other_peoples_personality_scores_are_never_shown(act_as, world):
    """scores are only returned to their owner, on /me/profile."""
    client = act_as("bob")
    for path in _endpoints(world["group_id"]):
        assert '"scores"' not in client.get(path).text, path


# --------------------------------------------------------------------------- distances stay coarse

COARSE = re.compile(r"^within \d+ km$")


def test_recommendation_distances_are_coarse(act_as, world):
    items = act_as("bob").get("/me/recommendations").json()["recommendations"]
    assert items
    for item in items:
        assert COARSE.match(item["distanceLabel"]), item["distanceLabel"]
        assert "distanceM" not in item


def test_plan_distances_are_coarse(act_as, world):
    plans = act_as("bob").get("/plans").json()["plans"]
    assert plans
    for plan in plans:
        assert COARSE.match(plan["distanceLabel"]), plan["distanceLabel"]
        assert "distanceM" not in plan


def test_stored_location_is_rounded_to_about_110_metres(act_as, make_user):
    from db import users_collection

    make_user("walker")
    response = act_as("walker").put("/me/location", json={"lat": 12.934567, "lng": 77.612345})
    assert response.status_code == 200
    coordinates = users_collection.find_one({"userId": "walker"})["location"]["coordinates"]
    assert coordinates == [77.612, 12.935]


def test_pausing_location_deletes_the_stored_position(act_as, make_user):
    from db import users_collection

    make_user("walker", located=True)
    assert act_as("walker").put("/me/settings", json={"locationPaused": True}).status_code == 200
    doc = users_collection.find_one({"userId": "walker"})
    assert "location" not in doc and "locationUpdatedAt" not in doc


def test_activity_is_only_a_coarse_label_and_can_be_switched_off(act_as, world):
    from db import users_collection

    item = act_as("bob").get("/me/recommendations").json()["recommendations"][0]
    assert item["activity"] in {"Active today", "Active this week", None}

    users_collection.update_one({"userId": "alice"}, {"$set": {"settings.showActivity": False}})
    item = act_as("bob").get("/me/recommendations").json()["recommendations"][0]
    assert item["activity"] is None


# --------------------------------------------------------------------------- response "contracts"
#
# These pin the exact set of fields. If you add one on purpose, add it here too, which
# forces a conscious decision that the field is safe to show to other people.

PUBLIC_PROFILE_FIELDS = {
    "userId", "displayName", "bio", "interests", "isSelf", "isFollowing",
    "followsYou", "isBlocked", "followerCount", "followingCount",
}
RECOMMENDATION_FIELDS = {
    "userId", "displayName", "distanceLabel", "compatibility", "sharedTags",
    "interests", "isFollowing", "activity",
}
POST_FIELDS = {"id", "text", "displayName", "tags", "createdAt", "authorId", "isSelf", "isFollowing"}
CONNECTION_FIELDS = {"userId", "displayName", "interests", "isFollowing", "isSelf"}


def test_public_profile_has_exactly_the_agreed_fields(act_as, world):
    assert set(act_as("bob").get("/users/alice/public").json()) == PUBLIC_PROFILE_FIELDS


def test_recommendations_have_exactly_the_agreed_fields(act_as, world):
    item = act_as("bob").get("/me/recommendations").json()["recommendations"][0]
    assert set(item) == RECOMMENDATION_FIELDS


def test_posts_have_exactly_the_agreed_fields(act_as, world):
    post = act_as("bob").get("/posts?scope=everyone").json()["posts"][0]
    assert set(post) == POST_FIELDS


def test_follower_lists_have_exactly_the_agreed_fields(act_as, world):
    for path in ("/users/alice/followers", "/users/alice/following"):
        users = act_as("bob").get(path).json()["users"]
        assert users and all(set(u) == CONNECTION_FIELDS for u in users)
