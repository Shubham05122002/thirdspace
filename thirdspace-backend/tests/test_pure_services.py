"""Pure functions: no database or network needed."""
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from services import gemini_service
from services.activity_service import activity_label
from services.location_service import distance_label
from services.matching_service import (
    combine,
    personality_signal,
    proximity_signal,
    semantic_signal,
    tag_signal,
)
from services.personality_service import score_bfi10
from services.plan_service import as_utc, compute_expiry, validate_start
from services.tags_service import normalize_tag, normalize_tags
from services.user_service import display_names, name_of, validate_username

NOW = datetime.now(timezone.utc)


# ---------------------------------------------------------------- tags

def test_normalize_tag_trims_lowercases_and_collapses_spaces():
    assert normalize_tag("  Rock   CLIMBING ") == "rock climbing"


def test_normalize_tag_truncates_to_40_characters():
    assert len(normalize_tag("x" * 100)) == 40


def test_normalize_tags_dedupes_in_order_and_drops_blanks():
    assert normalize_tags(["Hiking", "hiking ", " ", "Coffee", "HIKING"]) == ["hiking", "coffee"]


def test_normalize_tags_accepts_non_strings():
    assert normalize_tags([1, "1", 2]) == ["1", "2"]


# --------------------------------------------------------- personality

def test_neutral_answers_give_neutral_scores():
    assert set(score_bfi10([3] * 10).values()) == {3.0}


@pytest.mark.parametrize("trait,reversed_item,direct_item", [
    ("extraversion", 0, 5),
    ("agreeableness", 6, 1),
    ("conscientiousness", 2, 7),
    ("neuroticism", 3, 8),
    ("openness", 4, 9),
])
def test_each_trait_uses_its_reverse_scored_item(trait, reversed_item, direct_item):
    high = [3] * 10
    high[reversed_item], high[direct_item] = 1, 5
    low = [3] * 10
    low[reversed_item], low[direct_item] = 5, 1
    assert score_bfi10(high)[trait] == 5.0
    assert score_bfi10(low)[trait] == 1.0


@pytest.mark.parametrize("answer", [1, 5])
def test_scores_stay_between_one_and_five(answer):
    assert all(1 <= v <= 5 for v in score_bfi10([answer] * 10).values())


# -------------------------------------------------------------- usernames

@pytest.mark.parametrize("raw,expected", [
    ("maya", "maya"), ("Maya", "maya"), ("  maya  ", "maya"), ("trail_maya", "trail_maya"),
    ("a.b", "a.b"), ("abc", "abc"), ("a" * 20, "a" * 20), ("1abc", "1abc"),
])
def test_valid_usernames_are_normalised(raw, expected):
    assert validate_username(raw) == expected


@pytest.mark.parametrize("raw", [
    "", None, "ab", "a" * 21, "_abc", ".abc", "a..b", "has space", "bad!", "émile",
])
def test_invalid_usernames_are_rejected(raw):
    with pytest.raises(ValueError):
        validate_username(raw)


@pytest.mark.parametrize("raw", ["admin", "Support", "thirdspace", "ROOT", "anonymous"])
def test_reserved_usernames_are_rejected(raw):
    with pytest.raises(ValueError, match="not available"):
        validate_username(raw)


def test_name_of_falls_back_for_missing_username():
    assert name_of({"username": "maya"}) == "maya"
    assert name_of({}) == "new member"
    assert name_of(None) == "new member"


def test_display_names_batches_and_falls_back(make_user):
    make_user("u1", username="maya")
    make_user("u2", username=None)
    assert display_names(["u1", "u2", "ghost", None]) == {"u1": "maya", "u2": "new member"}
    assert display_names([]) == {}


# ---------------------------------------------------------- matching maths

def test_semantic_signal_identical_and_orthogonal():
    scaled, raw = semantic_signal([1, 0], [1, 0])
    assert (scaled, round(raw, 6)) == (1.0, 1.0)
    scaled, raw = semantic_signal([1, 0], [0, 1])
    assert (scaled, round(raw, 6)) == (0.0, 0.0)


def test_semantic_signal_scales_between_floor_and_ceiling():
    cos = 0.96  # halfway between the 0.93 floor and 0.99 ceiling
    scaled, raw = semantic_signal([1, 0], [cos, (1 - cos**2) ** 0.5])
    assert raw == pytest.approx(cos)
    assert scaled == pytest.approx(0.5)


def test_tag_signal_sums_the_smaller_weight_of_shared_tags():
    a = [{"tag": "a", "weight": 0.5}, {"tag": "b", "weight": 0.3}, {"tag": "c", "weight": 0.2}]
    b = [{"tag": "a", "weight": 0.2}, {"tag": "b", "weight": 0.6}]
    overlap, shared = tag_signal(a, b)
    assert overlap == pytest.approx(0.5)
    assert shared == ["b", "a"]  # strongest shared tag first


def test_tag_signal_with_nothing_in_common():
    assert tag_signal([{"tag": "a", "weight": 1}], [{"tag": "b", "weight": 1}]) == (0.0, [])


def test_personality_signal():
    same = {t: 3 for t in ("extraversion", "agreeableness", "conscientiousness", "neuroticism", "openness")}
    low = {k: 1 for k in same}
    high = {k: 5 for k in same}
    assert personality_signal(same, same) == 1.0
    assert personality_signal(low, high) == 0.0
    assert personality_signal(None, same) is None
    assert personality_signal({}, same) is None
    assert personality_signal({"extraversion": "x"}, same) is None


def test_proximity_signal():
    assert proximity_signal(0, 1000) == 1.0
    assert proximity_signal(500, 1000) == pytest.approx(0.5)
    assert proximity_signal(1000, 1000) == 0.0
    assert proximity_signal(5000, 1000) == 0.0
    assert proximity_signal(10, 0) is None


def test_combine_weights_the_available_signals():
    full = {"semantic": 1.0, "tags": 1.0, "personality": 1.0, "proximity": 1.0}
    assert combine(full) == pytest.approx(1.0)
    only_semantic = {"semantic": 1.0, "tags": 0.0, "personality": None, "proximity": None}
    assert combine(only_semantic) == pytest.approx(0.60 / 0.85)  # missing signals are skipped, not zeroed
    assert combine({"semantic": None, "tags": None, "personality": None, "proximity": None}) == 0.0


# ---------------------------------------------------------------- activity

def test_activity_label_buckets():
    assert activity_label({"lastActiveAt": NOW - timedelta(hours=1)}) == "Active today"
    assert activity_label({"lastActiveAt": NOW - timedelta(days=3)}) == "Active this week"
    assert activity_label({"lastActiveAt": NOW - timedelta(days=10)}) is None
    assert activity_label({}) is None
    assert activity_label(None) is None


def test_activity_label_handles_naive_datetimes():
    naive = (NOW - timedelta(hours=2)).replace(tzinfo=None)
    assert activity_label({"lastActiveAt": naive}) == "Active today"


def test_activity_label_respects_the_off_switch():
    profile = {"lastActiveAt": NOW, "settings": {"showActivity": False}}
    assert activity_label(profile) is None
    assert activity_label({"lastActiveAt": NOW, "settings": {"showActivity": True}}) == "Active today"


# ------------------------------------------------------------- plan helpers

def test_validate_start_window():
    validate_start(NOW + timedelta(hours=1), NOW)
    with pytest.raises(ValueError, match="10 minutes"):
        validate_start(NOW + timedelta(minutes=5), NOW)
    with pytest.raises(ValueError, match="14 days"):
        validate_start(NOW + timedelta(days=15), NOW)


def test_compute_expiry():
    start = NOW + timedelta(days=2)
    assert compute_expiry(start, "3d", NOW) == start + timedelta(hours=3)  # timed: 3h after it starts
    assert compute_expiry(None, "1d", NOW) == NOW + timedelta(days=1)
    assert compute_expiry(None, "7d", NOW) == NOW + timedelta(days=7)


def test_as_utc():
    assert as_utc(None) is None
    assert as_utc(datetime(2026, 1, 1)).tzinfo == timezone.utc
    ist = timezone(timedelta(hours=5, minutes=30))
    assert as_utc(datetime(2026, 1, 1, 5, 30, tzinfo=ist)) == datetime(2026, 1, 1, tzinfo=timezone.utc)


# ---------------------------------------------------------------- location

@pytest.mark.parametrize(
    ("meters", "expected"),
    [
        (0, "within 1 km"),
        (249, "within 1 km"),
        (250, "within 1 km"),
        (499, "within 1 km"),
        (500, "within 1 km"),
        (999, "within 1 km"),
        (1000, "within 1 km"),
        (1001, "within 2 km"),
        (2000, "within 2 km"),
        (2500, "within 3 km"),
    ],
)
def test_distance_label_never_reveals_exact_distance(
    meters, expected
):
    assert distance_label(meters) == expected

def test_unit_vector_helper():
    assert np.linalg.norm(gemini_service._unit([3.0, 4.0])) == pytest.approx(1.0)
    assert list(gemini_service._unit([0.0, 0.0])) == [0.0, 0.0]
