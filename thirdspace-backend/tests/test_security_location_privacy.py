"""Location privacy and who can reach a plan (security batch B).

THE ATTACK THESE TESTS GUARD AGAINST: "nearby" answers "is this person within R metres
of me?". Because the browser reports its own position, an attacker can send a fake
position, ask, move a little, ask again, and narrow down where a victim is to roughly
100 metres. Two fixes make that impractical, and both are described by tests below:
  1. searches start from a coarse grid cell, not from the exact reported point, so
     small moves change nothing
  2. positions cannot jump hundreds of kilometres within seconds

ASSUMED DESIGN (rename in one place if you choose differently):
  * the search origin is snapped to a 0.01 degree grid (about 1.1 km)
  * a position update that implies more than 300 km/h since the previous update is refused
    with 400, 403 or 429
  * services/location_service.py gets `purge_stale_locations() -> int`, which removes
    stored positions that are older than LOCATION_MAX_AGE and returns how many

`pending(...)` tests are strict xfail: they flip to a failure (XPASS strict) once you
build the fix, which is your cue to delete the marker. The other tests pin protections
that already work, so a later change cannot silently remove them.
"""
from datetime import datetime, timedelta, timezone

import pytest


def pending(item):
    return pytest.mark.xfail(strict=True, reason=f"pending: {item}")


def _origin(geo):
    """The exact point the last nearby search started from."""
    return geo["pipeline"][0]["$geoNear"]["near"]["coordinates"]


# --------------------------------------------------------------------------- triangulation

@pending("H2: snap the search origin to a coarse grid")
def test_moving_within_a_grid_cell_does_not_change_the_search_origin(act_as, make_user, geo):
    make_user("viewer")
    make_user("other", located=True)
    geo["near"] = {"other": 400}
    client = act_as("viewer")

    assert client.put("/me/location", json={"lat": 12.9340, "lng": 77.6120}).status_code == 200
    assert client.get("/plans").status_code == 200
    first = _origin(geo)

    # about 280 metres away, still inside the same 0.01 degree cell
    assert client.put("/me/location", json={"lat": 12.9358, "lng": 77.6139}).status_code == 200
    assert client.get("/plans").status_code == 200
    second = _origin(geo)

    assert first == second


@pending("H2: the search origin must not be more precise than the grid")
def test_the_search_origin_has_at_most_two_decimals(act_as, make_user, geo):
    make_user("viewer")
    make_user("other", located=True)
    geo["near"] = {"other": 400}
    client = act_as("viewer")
    assert client.put("/me/location", json={"lat": 12.934567, "lng": 77.612345}).status_code == 200
    assert client.get("/plans").status_code == 200

    for value in _origin(geo):
        decimals = len(repr(float(value)).split(".")[-1].rstrip("0"))
        assert decimals <= 2, value


@pending("H2: refuse positions that jump further than anyone could travel")
def test_a_position_cannot_teleport(act_as, make_user):
    make_user("traveller")
    client = act_as("traveller")
    assert client.put("/me/location", json={"lat": 12.97, "lng": 77.59}).status_code == 200  # Bengaluru
    response = client.put("/me/location", json={"lat": 19.07, "lng": 72.87})                 # Mumbai, ~840 km
    assert response.status_code in (400, 403, 429), response.text


def test_a_short_move_is_still_accepted(act_as, make_user):
    """The speed limit must never get in the way of normal use."""
    make_user("walker")
    client = act_as("walker")
    assert client.put("/me/location", json={"lat": 12.9700, "lng": 77.5900}).status_code == 200
    assert client.put("/me/location", json={"lat": 12.9720, "lng": 77.5920}).status_code == 200


# --------------------------------------------------------------------------- retention

@pending("H2: delete stored positions after the 7 day search window")
def test_old_locations_are_deleted(make_user):
    from db import users_collection
    from services.location_service import LOCATION_MAX_AGE, purge_stale_locations

    now = datetime.now(timezone.utc)
    make_user("fresh", located=True)
    make_user("stale", located=True, locationUpdatedAt=now - LOCATION_MAX_AGE - timedelta(hours=1))
    make_user("nostamp", located=True)
    users_collection.update_one({"userId": "nostamp"}, {"$unset": {"locationUpdatedAt": ""}})

    assert purge_stale_locations() == 2

    assert "location" in users_collection.find_one({"userId": "fresh"})
    assert "location" not in users_collection.find_one({"userId": "stale"})
    assert "location" not in users_collection.find_one({"userId": "nostamp"})


# --------------------------------------------------------------------------- protections that work today

def test_the_search_only_looks_at_recent_unpaused_people_and_never_the_searcher(act_as, make_user, geo):
    make_user("viewer", located=True)
    geo["near"] = {}
    assert act_as("viewer").get("/plans?radius=5000").status_code == 200

    stage = geo["pipeline"][0]["$geoNear"]
    assert stage["maxDistance"] == 5000
    assert stage["query"]["userId"] == {"$ne": "viewer"}
    assert stage["query"]["settings.locationPaused"] == {"$ne": True}
    assert "$gte" in stage["query"]["locationUpdatedAt"]


def test_a_search_never_reads_other_peoples_coordinates(act_as, make_user, geo):
    make_user("viewer", located=True)
    geo["near"] = {}
    assert act_as("viewer").get("/plans").status_code == 200
    projection = next(s["$project"] for s in geo["pipeline"] if "$project" in s)
    assert "location" not in projection


def test_a_search_is_capped_in_size(act_as, make_user, geo):
    make_user("viewer", located=True)
    geo["near"] = {}
    assert act_as("viewer").get("/plans").status_code == 200
    limits = [s["$limit"] for s in geo["pipeline"] if "$limit" in s]
    assert limits and max(limits) <= 200


@pytest.mark.parametrize("path", ["/plans", "/me/recommendations", "/posts?scope=nearby"])
@pytest.mark.parametrize("radius", [0, 1, 999, 5001, 100000, -5])
def test_the_search_radius_is_bounded(act_as, make_user, geo, path, radius):
    make_user("viewer", located=True)
    separator = "&" if "?" in path else "?"
    response = act_as("viewer").get(f"{path}{separator}radius={radius}")
    assert response.status_code == 422


@pytest.mark.parametrize("path", ["/plans", "/me/recommendations", "/posts?scope=nearby"])
def test_you_cannot_search_without_a_recent_position(act_as, make_user, path):
    old = datetime.now(timezone.utc) - timedelta(days=2)
    make_user("viewer", located=True, locationUpdatedAt=old)
    assert act_as("viewer").get(path).status_code == 400


@pytest.mark.parametrize("path", ["/plans", "/me/recommendations", "/posts?scope=nearby"])
def test_you_cannot_search_while_sharing_is_paused(act_as, make_user, path):
    make_user("viewer", located=True, settings={"locationPaused": True})
    assert act_as("viewer").get(path).status_code == 400


def test_a_paused_user_cannot_start_sharing_again_by_sending_a_position(act_as, make_user):
    make_user("viewer", settings={"locationPaused": True})
    assert act_as("viewer").put("/me/location", json={"lat": 12.9, "lng": 77.5}).status_code == 403


# --------------------------------------------------------------------------- plans must be reachable only from nearby

@pending("M4: you can only join a plan that is near you")
def test_you_cannot_join_a_plan_that_is_not_nearby(act_as, make_user, make_plan, geo):
    from db import plans_collection

    make_user("host")
    make_user("far", located=True)
    plan = make_plan("host")
    geo["near"] = {}                           # nobody is near "far"

    assert act_as("far").put(f"/plans/{plan['_id']}/join").status_code == 404
    assert plans_collection.find_one({"_id": plan["_id"]})["participantIds"] == []


def test_you_can_join_a_plan_that_is_nearby(act_as, make_user, make_plan, geo):
    make_user("host")
    make_user("neighbour", located=True)
    plan = make_plan("host")
    geo["near"] = {"host": 600}

    assert act_as("neighbour").put(f"/plans/{plan['_id']}/join").status_code == 200


@pending("M4: leaving a plan you never joined must not reveal the plan")
def test_a_stranger_learns_nothing_by_trying_to_leave_a_plan(act_as, make_user, make_plan):
    make_user("host")
    make_user("stranger")
    plan = make_plan("host", participants=[])

    assert act_as("stranger").delete(f"/plans/{plan['_id']}/join").status_code == 404


def test_a_joined_person_can_leave_a_plan(act_as, make_user, make_plan):
    from db import plans_collection

    make_user("host")
    make_user("member")
    plan = make_plan("host", participants=["member"])

    assert act_as("member").delete(f"/plans/{plan['_id']}/join").status_code == 200
    assert plans_collection.find_one({"_id": plan["_id"]})["participantIds"] == []
