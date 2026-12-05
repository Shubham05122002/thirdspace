"""Additional API regression tests for Thirdspace.

These tests use the existing tests/conftest.py fixtures and mongomock database.
Run from thirdspace-backend/: pytest tests/test_api_profile_settings_location_account.py -q
"""
from datetime import datetime, timedelta, timezone

import pytest

from db import (
    chat_links_collection,
    follows_collection,
    group_invites_collection,
    group_pending_collection,
    groups_collection,
    hides_collection,
    notifications_collection,
    pending_messages_collection,
    plans_collection,
    posts_collection,
    reports_collection,
    users_collection,
)


VALID_PROFILE = {
    "answers": [3, 3, 3, 3, 3, 3, 3, 3, 3, 3],
    "interests": ["Hiking", "camping", "coffee"],
}


def test_onboarding_persists_profile_but_profile_api_does_not_expose_email(
    act_as, client, make_user
):
    response = act_as("new-user").post("/me/profile", json=VALID_PROFILE)

    assert response.status_code == 200
    body = response.json()
    assert body["onboarded"] is True
    assert body["interests"] == ["camping", "coffee", "hiking"]
    assert set(body["scores"]) == {
        "extraversion", "agreeableness", "conscientiousness", "neuroticism", "openness"
    }

    stored = users_collection.find_one({"userId": "new-user"})
    assert stored["email"] == "new-user@example.com"
    assert stored["answers"] == VALID_PROFILE["answers"]

    profile = act_as("new-user").get("/me/profile")
    assert profile.status_code == 200
    assert profile.json()["onboarded"] is True
    assert "email" not in profile.json()
    assert "answers" not in profile.json()


def test_onboarding_rejects_invalid_answer_count_and_duplicate_normalized_interests(act_as):
    too_few_answers = {**VALID_PROFILE, "answers": [3] * 9}
    assert act_as("u1").post("/me/profile", json=too_few_answers).status_code == 422

    invalid_answer = {**VALID_PROFILE, "answers": [3] * 9 + [6]}
    assert act_as("u2").post("/me/profile", json=invalid_answer).status_code == 422

    duplicate_interests = {
        **VALID_PROFILE,
        "interests": ["Hiking", " hiking ", "HIKING"],
    }
    assert act_as("u3").post("/me/profile", json=duplicate_interests).status_code == 422


def test_profile_mutations_require_an_existing_profile(act_as):
    client = act_as("missing-profile")
    assert client.put("/me/interests", json={"interests": ["hiking", "camping", "coffee"]}).status_code == 404
    assert client.put("/me/username", json={"username": "new_name"}).status_code == 404
    assert client.put("/me/bio", json={"bio": "hello"}).status_code == 404


def test_interests_are_normalized_and_need_three_distinct_values(act_as, make_user):
    make_user("me")
    client = act_as("me")

    response = client.put(
        "/me/interests", json={"interests": [" Hiking ", "COFFEE", "camping"]}
    )
    assert response.status_code == 200
    assert response.json()["interests"] == ["camping", "coffee", "hiking"]

    duplicate = client.put(
        "/me/interests", json={"interests": ["hiking", "HIKING", " hiking "]}
    )
    assert duplicate.status_code == 422


def test_username_is_trimmed_lowercased(act_as, make_user):
    make_user("me")
    client = act_as("me")

    response = client.put(
        "/me/username",
        json={"username": "  Shubham_02  "}
    )

    assert response.status_code == 200
    assert response.json() == {"username": "shubham_02"}


@pytest.mark.parametrize("invalid", [
    "ab",
    "admin",
    ".starts-with-dot",
    "two words",
    "double..dot",
])
def test_invalid_usernames_are_rejected(
    act_as, make_user, invalid
):
    make_user("me")
    client = act_as("me")

    response = client.put(
        "/me/username",
        json={"username": invalid}
    )

    assert response.status_code == 422

def test_bio_is_trimmed_and_saved(act_as, make_user):
    make_user("me")
    response = act_as("me").put("/me/bio", json={"bio": "  Weekend hiker  "})

    assert response.status_code == 200
    assert response.json() == {"bio": "Weekend hiker"}
    assert users_collection.find_one({"userId": "me"})["bio"] == "Weekend hiker"


def test_bio_length_is_limited_to_160_characters(act_as, make_user):
    make_user("me")
    response = act_as("me").put("/me/bio", json={"bio": "x" * 161})
    assert response.status_code == 422


def test_settings_defaults_and_partial_updates(act_as, make_user):
    make_user("me")
    client = act_as("me")

    assert client.get("/me/settings").json() == {
        "locationPaused": False,
        "messagePolicy": "everyone",
        "showActivity": True,
    }

    response = client.put("/me/settings", json={"messagePolicy": "following"})
    assert response.status_code == 200
    assert response.json() == {
        "locationPaused": False,
        "messagePolicy": "following",
        "showActivity": True,
    }

    assert client.put("/me/settings", json={"messagePolicy": "anyone"}).status_code == 422


def test_pausing_location_removes_the_stored_coordinates(act_as, make_user):
    make_user(
        "me",
        located=True,
        settings={"locationPaused": False, "messagePolicy": "everyone", "showActivity": True},
    )
    client = act_as("me")

    response = client.put("/me/settings", json={"locationPaused": True})
    assert response.status_code == 200
    assert response.json()["locationPaused"] is True
    stored = users_collection.find_one({"userId": "me"})
    assert "location" not in stored
    assert "locationUpdatedAt" not in stored


def test_location_is_saved_as_rounded_geojson_in_longitude_latitude_order(act_as, make_user):
    make_user("me")
    response = act_as("me").put("/me/location", json={"lat": 12.9716, "lng": 77.5946})

    assert response.status_code == 200
    assert response.json() == {"saved": True}
    stored = users_collection.find_one({"userId": "me"})
    assert stored["location"] == {
        "type": "Point",
        "coordinates": [77.595, 12.972],
    }
    assert isinstance(stored["locationUpdatedAt"], datetime)


def test_location_requires_profile_and_must_not_be_saved_when_paused(act_as, make_user):
    assert act_as("ghost").put(
        "/me/location", json={"lat": 12.9, "lng": 77.5}
    ).status_code == 404

    make_user("paused", settings={"locationPaused": True})
    response = act_as("paused").put(
        "/me/location", json={"lat": 12.9, "lng": 77.5}
    )
    assert response.status_code == 403
    assert "location" not in users_collection.find_one({"userId": "paused"})


def test_location_coordinates_outside_geographic_ranges_are_rejected(act_as, make_user):
    make_user("me")
    client = act_as("me")
    assert client.put("/me/location", json={"lat": 91, "lng": 77}).status_code == 422
    assert client.put("/me/location", json={"lat": 12, "lng": 181}).status_code == 422


def test_clearing_location_removes_both_location_fields(act_as, make_user):
    make_user("me", located=True)
    response = act_as("me").delete("/me/location")

    assert response.status_code == 200
    assert response.json() == {"cleared": True}
    stored = users_collection.find_one({"userId": "me"})
    assert "location" not in stored
    assert "locationUpdatedAt" not in stored


def test_account_deletion_removes_user_owned_and_relationship_data(
    act_as, make_user, make_post, make_plan
):
    make_user("me")
    make_user("peer")
    make_post("me", "my post")
    own_plan = make_plan("me")
    peer_plan = make_plan("peer", participants=["me"])

    follows_collection.insert_one({"followerId": "me", "followeeId": "peer"})
    follows_collection.insert_one({"followerId": "peer", "followeeId": "me"})
    pending_messages_collection.insert_one(
        {"senderId": "me", "recipientId": "peer", "msgId": "msg-delete-1", "text": "hello"}
    )
    chat_links_collection.insert_one(
        {"senderId": "me", "recipientId": "peer", "status": "blocked"}
    )
    hides_collection.insert_one({"userId": "me", "targetId": "peer"})

    group = {
        "name": "Shared group",
        "creatorId": "me",
        "adminIds": ["me"],
        "memberIds": ["me", "peer"],
        "createdAt": datetime.now(timezone.utc),
    }
    groups_collection.insert_one(group)
    group_id = str(group["_id"])
    group_invites_collection.insert_one(
        {"groupId": group_id, "inviterId": "me", "inviteeId": "peer"}
    )
    group_pending_collection.insert_one(
        {
            "groupId": group_id,
            "senderId": "me",
            "recipientId": "peer",
            "msgId": "group-delete-1",
            "text": "hello group",
        }
    )
    # Reports are safety records and are intentionally retained by the current implementation.
    reports_collection.insert_one(
        {"reporterId": "peer", "targetType": "user", "targetId": "me", "targetUserId": "me"}
    )

    response = act_as("me").delete("/me/account")
    assert response.status_code == 200
    assert response.json() == {"deleted": True}

    assert users_collection.count_documents({"userId": "me"}) == 0
    assert posts_collection.count_documents({"userId": "me"}) == 0
    assert plans_collection.count_documents({"authorId": "me"}) == 0
    assert "me" not in plans_collection.find_one({"_id": peer_plan["_id"]})["participantIds"]
    assert plans_collection.count_documents({"_id": own_plan["_id"]}) == 0
    assert follows_collection.count_documents(
        {"$or": [{"followerId": "me"}, {"followeeId": "me"}]}
    ) == 0
    assert pending_messages_collection.count_documents(
        {"$or": [{"senderId": "me"}, {"recipientId": "me"}]}
    ) == 0
    assert chat_links_collection.count_documents(
        {"$or": [{"senderId": "me"}, {"recipientId": "me"}]}
    ) == 0
    assert hides_collection.count_documents({"userId": "me"}) == 0
    remaining_group = groups_collection.find_one({"_id": group["_id"]})
    assert remaining_group["memberIds"] == ["peer"]
    assert remaining_group["adminIds"] == ["peer"]
    assert group_invites_collection.count_documents(
        {"$or": [{"inviterId": "me"}, {"inviteeId": "me"}]}
    ) == 0
    assert group_pending_collection.count_documents(
        {"$or": [{"senderId": "me"}, {"recipientId": "me"}]}
    ) == 0
    assert reports_collection.count_documents({"targetUserId": "me"}) == 1



def test_account_deletion_also_removes_the_deleted_users_notifications(act_as, make_user):
    make_user("me")
    notifications_collection.insert_one(
        {
            "userId": "me",
            "type": "follow",
            "actorId": "peer",
            "key": "",
            "data": {},
            "createdAt": datetime.now(timezone.utc),
            "readAt": None,
        }
    )

    assert act_as("me").delete("/me/account").status_code == 200
    assert notifications_collection.count_documents({"userId": "me"}) == 0

def test_account_deletion_also_removes_notifications_the_user_caused(act_as, make_user):
    make_user("me")
    make_user("peer")
    notifications_collection.insert_one(
        {
            "userId": "peer",
            "type": "follow",
            "actorId": "me",
            "key": "",
            "data": {},
            "createdAt": datetime.now(timezone.utc),
            "readAt": None,
        }
    )

    assert act_as("me").delete("/me/account").status_code == 200
    assert notifications_collection.count_documents({"actorId": "me"}) == 0