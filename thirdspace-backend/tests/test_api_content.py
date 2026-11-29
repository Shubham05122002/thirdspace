"""Endpoints about other people and shared content: posts, feed, follows, hiding, recommendations, reports, notifications."""
from datetime import datetime, timezone

import pytest

from db import hides_collection, notifications_collection as notes, posts_collection, reports_collection

POST_KEYS = {"id", "text", "displayName", "tags", "createdAt", "authorId", "isSelf", "isFollowing"}


def texts(response):
    return [p["text"] for p in response.json()["posts"]]


# ----------------------------------------------------------------------- posts

def test_posting_needs_a_username(act_as, make_user):
    make_user("u1", username=None)
    assert act_as("u1").post("/posts", json={"text": "hi"}).status_code == 403


def test_a_post_is_tagged_and_exposes_no_private_data(act_as, make_user):
    make_user("u1", username="maya")
    body = {"text": "Went hiking today", "userId": "someone-else", "userEmail": "x@y.com"}
    r = act_as("u1").post("/posts", json=body)
    assert r.status_code == 200
    assert set(r.json()) == POST_KEYS
    assert (r.json()["tags"], r.json()["displayName"], r.json()["isSelf"]) == (["hiking"], "maya", True)

    saved = posts_collection.find_one({})
    assert saved["userId"] == "u1"                     # taken from the login, not the request
    assert "userEmail" not in saved and "email" not in saved


@pytest.mark.parametrize("text", ["", "   ", "x" * 501])
def test_posts_must_be_between_1_and_500_characters(act_as, make_user, text):
    make_user("u1")
    assert act_as("u1").post("/posts", json={"text": text}).status_code == 422
    assert posts_collection.count_documents({}) == 0


def test_posting_is_rate_limited(act_as, make_user):
    make_user("u1")
    c = act_as("u1")
    codes = [c.post("/posts", json={"text": f"post {i}"}).status_code for i in range(11)]
    assert codes == [200] * 10 + [429]


# ------------------------------------------------------------------------ feed

def test_everyone_shows_all_posts_newest_first(act_as, make_user, make_post):
    make_user("me"); make_user("a", username="amy")
    make_post("a", "old", minutes_ago=10); make_post("me", "new", minutes_ago=1)
    r = act_as("me").get("/posts?scope=everyone")
    assert texts(r) == ["new", "old"]
    assert all(set(p) == POST_KEYS for p in r.json()["posts"])
    assert "mail" not in r.text.lower()                 # no email addresses anywhere


def test_following_shows_the_people_you_follow_and_yourself(act_as, make_user, make_post, follow):
    for uid in ("me", "a", "b"):
        make_user(uid)
    make_post("me", "mine", minutes_ago=3); make_post("a", "followed", minutes_ago=2); make_post("b", "stranger", minutes_ago=1)
    follow("me", "a")
    r = act_as("me").get("/posts?scope=following")
    assert texts(r) == ["followed", "mine"]
    assert {p["text"]: p["isFollowing"] for p in r.json()["posts"]} == {"followed": True, "mine": False}


def test_nearby_shows_people_within_range_and_hides_blocked_ones(act_as, make_user, make_post, geo, block):
    make_user("me", located=True)
    for uid in ("near", "blocked", "far"):
        make_user(uid)
    make_post("me", "mine", minutes_ago=4); make_post("near", "nearby", minutes_ago=3)
    make_post("blocked", "blocked", minutes_ago=2); make_post("far", "faraway", minutes_ago=1)
    block("me", "blocked")
    geo["near"] = {"near": 100, "blocked": 100}
    assert texts(act_as("me").get("/posts?scope=nearby&radius=1000")) == ["nearby", "mine"]


def test_nearby_needs_a_recent_location(act_as, make_user):
    make_user("me")
    assert act_as("me").get("/posts?scope=nearby").status_code == 400


def test_paging_with_a_cursor_has_no_gaps_or_repeats(act_as, make_user, make_post):
    make_user("me")
    for i in range(5):
        make_post("me", f"p{i}", minutes_ago=i)
    c = act_as("me")
    first = c.get("/posts?limit=2").json()
    second = c.get(f"/posts?limit=2&cursor={first['nextCursor']}").json()
    third = c.get(f"/posts?limit=2&cursor={second['nextCursor']}").json()
    pages = [[p["text"] for p in page["posts"]] for page in (first, second, third)]
    assert pages == [["p0", "p1"], ["p2", "p3"], ["p4"]]
    assert third["nextCursor"] is None


@pytest.mark.parametrize("query", [
    "scope=nowhere", "limit=0", "limit=51", "radius=999", "radius=5001", "cursor=garbage", "cursor=12-zzz",
])
def test_feed_rejects_bad_parameters(act_as, query):
    assert act_as("me").get(f"/posts?{query}").status_code == 422


# ---------------------------------------------------------------- deleting posts

def test_you_can_delete_only_your_own_posts(act_as, make_user, make_post):
    make_user("me"); make_user("a")
    mine, theirs = make_post("me", "mine"), make_post("a", "theirs")
    c = act_as("me")
    assert c.delete(f"/posts/{theirs['_id']}").status_code == 404
    assert c.delete("/posts/not-an-id").status_code == 404
    assert c.delete(f"/posts/{mine['_id']}").json() == {"deleted": True}
    assert [p["text"] for p in posts_collection.find()] == ["theirs"]


def test_deleting_a_post_updates_your_hobby_map(act_as, make_user, make_post):
    make_user("me", interests=["cooking", "baking", "coffee"], vector=True)
    post = make_post("me", tags=["gaming"])
    from services.similarity_service import refresh_user_vector
    refresh_user_vector("me")
    act_as("me").delete(f"/posts/{post['_id']}")
    from db import users_collection
    assert "gaming" not in {h["tag"] for h in users_collection.find_one({"userId": "me"})["hobbyMap"]}


# ----------------------------------------------------------- public profiles

def test_public_profile_shows_no_private_data(act_as, make_user):
    make_user("me"); make_user("a", username="amy", bio="hello", location={"type": "Point", "coordinates": [1, 2]})
    r = act_as("me").get("/users/a/public")
    assert r.status_code == 200
    assert set(r.json()) == {
        "userId", "displayName", "bio", "interests", "isSelf", "isFollowing", "followsYou",
        "isBlocked", "followerCount", "followingCount",
    }
    assert "mail" not in r.text.lower() and "location" not in r.text and "scores" not in r.text


def test_public_profile_relationship_flags(act_as, make_user, follow, block):
    for uid in ("me", "a"):
        make_user(uid)
    follow("me", "a"); follow("a", "me"); block("me", "a")
    body = act_as("me").get("/users/a/public").json()
    assert (body["isFollowing"], body["followsYou"], body["isBlocked"]) == (True, True, True)
    assert act_as("me").get("/users/me/public").json()["isSelf"] is True
    assert act_as("me").get("/users/ghost/public").status_code == 404


# --------------------------------------------------------------------- follows

def test_follow_rules(act_as, make_user):
    c = act_as("ghost")
    assert c.put("/users/a/follow").status_code == 403      # you have no profile yet
    make_user("me"); make_user("a")
    c = act_as("me")
    assert c.put("/users/me/follow").status_code == 400
    assert c.put("/users/nobody/follow").status_code == 404
    assert c.put("/users/a/follow").json() == {"isFollowing": True, "followerCount": 1, "followingCount": 0}
    assert c.delete("/users/a/follow").json() == {"isFollowing": False, "followerCount": 0, "followingCount": 0}


def test_following_notifies_once_even_if_repeated(act_as, make_user):
    make_user("me", username="meg"); make_user("a")
    c = act_as("me")
    c.put("/users/a/follow"); c.delete("/users/a/follow"); c.put("/users/a/follow")
    assert notes.count_documents({"userId": "a", "type": "follow"}) == 1


def test_no_notification_when_the_other_person_blocked_you(act_as, make_user, block):
    make_user("me"); make_user("a")
    block("a", "me")
    act_as("me").put("/users/a/follow")
    assert notes.count_documents({}) == 0


def test_follower_and_following_lists(act_as, make_user, follow):
    for uid in ("me", "a", "b"):
        make_user(uid)
    follow("a", "me", minutes_ago=2); follow("b", "me", minutes_ago=1); follow("me", "a")
    c = act_as("me")
    assert [u["userId"] for u in c.get("/users/me/followers").json()["users"]] == ["b", "a"]
    assert [u["userId"] for u in c.get("/users/me/following").json()["users"]] == ["a"]
    assert [u["userId"] for u in c.get("/users/me/followers?limit=1&skip=1").json()["users"]] == ["a"]
    for query in ("limit=0", "limit=51", "skip=-1"):
        assert c.get(f"/users/me/followers?{query}").status_code == 422


# ---------------------------------------------------------------------- hiding

def test_hiding_people(act_as, make_user):
    c = act_as("ghost")
    assert c.put("/me/hidden/a").status_code == 403
    make_user("me"); make_user("a", username="amy")
    c = act_as("me")
    assert c.put("/me/hidden/me").status_code == 400
    assert c.put("/me/hidden/nobody").status_code == 404
    assert c.put("/me/hidden/a").json() == {"hidden": True}
    assert c.put("/me/hidden/a").status_code == 200           # twice is fine
    assert c.get("/me/hidden").json() == {"hidden": [{"userId": "a", "displayName": "amy"}]}
    assert c.delete("/me/hidden/a").json() == {"hidden": False}
    assert c.get("/me/hidden").json() == {"hidden": []}


# ------------------------------------------------------------- recommendations

@pytest.fixture
def around(make_user, geo):
    now = datetime.now(timezone.utc)
    make_user("me", interests=["hiking", "camping", "trekking"], located=True, vector=True)
    make_user("a", username="amy", interests=["hiking", "camping", "trekking"], vector=True, lastActiveAt=now)
    make_user("b", username="bob", interests=["gaming", "board games", "esports"], vector=True,
              lastActiveAt=now, settings={"showActivity": False})
    geo["near"] = {"a": 100, "b": 200}


def test_recommendations_are_ranked_and_labelled(act_as, around):
    r = act_as("me").get("/me/recommendations?radius=1000")
    assert r.status_code == 200 and r.json()["radius"] == 1000
    people = r.json()["recommendations"]
    assert [p["userId"] for p in people] == ["a", "b"]
    assert people[0]["distanceLabel"] == "within 1 km"
    assert [p["activity"] for p in people] == ["Active today", None]   # bob switched his off
    assert "vector" not in r.text and "mail" not in r.text.lower()


def test_hidden_and_blocked_people_are_left_out(act_as, around, block):
    c = act_as("me")
    c.put("/me/hidden/a")
    block("me", "b")
    assert c.get("/me/recommendations").json()["recommendations"] == []


def test_recommendations_need_a_location_and_a_sensible_radius(act_as, make_user):
    make_user("me")
    c = act_as("me")
    assert c.get("/me/recommendations").status_code == 400
    assert c.get("/me/recommendations?radius=500").status_code == 422     # nothing finer than 1 km
    assert c.get("/me/recommendations?radius=6000").status_code == 422


# --------------------------------------------------------------------- reports

def report(client, **fields):
    return client.post("/reports", json={"reason": "spam", **fields})


def test_reporting_a_user_keeps_a_snapshot(act_as, make_user):
    make_user("me"); make_user("a", username="amy", bio="buy my stuff")
    assert report(act_as("me"), targetType="user", targetId="a").json() == {"reported": True}
    saved = reports_collection.find_one({})
    assert saved["snapshot"] == {"username": "amy", "bio": "buy my stuff"}
    assert (saved["reporterId"], saved["targetUserId"], saved["status"]) == ("me", "a", "open")


def test_reporting_posts_and_plans(act_as, make_user, make_post, make_plan):
    make_user("me")
    post, plan = make_post("a", "spammy post"), make_plan("b", text="spammy plan")
    c = act_as("me")
    assert report(c, targetType="post", targetId=str(post["_id"])).status_code == 200
    assert report(c, targetType="plan", targetId=str(plan["_id"])).status_code == 200
    kinds = {r["targetType"]: (r["targetUserId"], r["snapshot"]["text"]) for r in reports_collection.find()}
    assert kinds == {"post": ("a", "spammy post"), "plan": ("b", "spammy plan")}


def test_only_members_can_report_a_group(act_as, make_user):
    from db import groups_collection
    make_user("me")
    group = {"name": "G", "creatorId": "boss", "adminIds": ["boss"], "memberIds": ["boss", "me"]}
    groups_collection.insert_one(group)
    assert report(act_as("outsider"), targetType="group", targetId=str(group["_id"])).status_code == 404
    assert report(act_as("me"), targetType="group", targetId=str(group["_id"])).status_code == 200
    assert reports_collection.find_one({})["snapshot"] == {"name": "G", "memberCount": 2}


def test_you_cannot_report_yourself_or_things_that_do_not_exist(act_as, make_user, make_post):
    make_user("me")
    mine = make_post("me")
    c = act_as("me")
    assert report(c, targetType="user", targetId="me").status_code == 400
    assert report(c, targetType="post", targetId=str(mine["_id"])).status_code == 400
    assert report(c, targetType="user", targetId="ghost").status_code == 404
    for kind in ("post", "plan", "group"):
        assert report(c, targetType=kind, targetId="not-an-id").status_code == 404
        assert report(c, targetType=kind, targetId="507f1f77bcf86cd799439011").status_code == 404
    assert reports_collection.count_documents({}) == 0


def test_reporting_twice_keeps_one_record_and_input_is_validated(act_as, make_user):
    make_user("me"); make_user("a")
    c = act_as("me")
    report(c, targetType="user", targetId="a"); report(c, targetType="user", targetId="a")
    assert reports_collection.count_documents({}) == 1
    assert report(c, targetType="user", targetId="a", reason="boring").status_code == 422
    assert report(c, targetType="comment", targetId="a").status_code == 422
    assert report(c, targetType="user", targetId="a", details="x" * 501).status_code == 422


def test_reporting_is_rate_limited(act_as, make_user):
    make_user("me"); make_user("a")
    c = act_as("me")
    codes = [report(c, targetType="user", targetId="a").status_code for _ in range(11)]
    assert codes == [200] * 10 + [429]


# --------------------------------------------------------------- notifications

def test_notification_lifecycle(act_as, make_user):
    make_user("a", username="amy"); make_user("b", username="bob")
    act_as("a").put("/users/b/follow")
    c = act_as("b")
    assert c.get("/me/notifications/unread").json() == {"unread": 1}
    data = c.get("/me/notifications").json()
    assert data["unread"] == 1
    assert (data["notifications"][0]["type"], data["notifications"][0]["actorName"]) == ("follow", "amy")
    assert c.put("/me/notifications/read").json() == {"unread": 0}
    assert c.get("/me/notifications").json()["notifications"][0]["read"] is True
    assert c.delete("/me/notifications").json() == {"cleared": True}
    assert c.get("/me/notifications").json() == {"notifications": [], "unread": 0}


def test_you_only_see_your_own_notifications(act_as, make_user):
    make_user("a"); make_user("b"); make_user("c")
    act_as("a").put("/users/b/follow")
    assert act_as("c").get("/me/notifications").json() == {"notifications": [], "unread": 0}