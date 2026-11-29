import pytest

from db import posts_collection, tag_embeddings_collection, users_collection
from services import bio_service, gemini_service, similarity_service
from services.gemini_service import VECTOR_MODEL_ID, extract_hobbies, get_tag_embeddings
from services.similarity_service import (
    compute_hobby_map,
    cosine_similarity,
    ensure_vector,
    get_user_vector,
    refresh_user_vector,
    refresh_user_vector_safe,
)
from tests.conftest import fake_embedding


# ------------------------------------------------------- tag extraction

class FakeModel:
    def __init__(self, text=None, error=None):
        self.text, self.error, self.prompts = text, error, []

    def generate_content(self, prompt, **kwargs):
        self.prompts.append(prompt)
        if self.error:
            raise self.error
        return type("Response", (), {"text": self.text})()


@pytest.fixture
def use_model(monkeypatch):
    def _use(text=None, error=None):
        fake = FakeModel(text, error)
        monkeypatch.setattr(gemini_service, "model", fake)
        return fake

    return _use


def test_extract_hobbies_normalises_and_dedupes(use_model):
    use_model('["Hiking", "hiking ", "Rock  Climbing"]')
    assert extract_hobbies("post") == ["hiking", "rock climbing"]


def test_extract_hobbies_handles_markdown_fences(use_model):
    use_model('```json\n["baking"]\n```')
    assert extract_hobbies("post") == ["baking"]


@pytest.mark.parametrize("reply", ["not json at all", '{"tags": ["a"]}', '"hiking"', ""])
def test_extract_hobbies_returns_empty_for_unusable_replies(use_model, reply):
    use_model(reply)
    assert extract_hobbies("post") == []


def test_extract_hobbies_survives_api_errors(use_model):
    use_model(error=RuntimeError("rate limited"))
    assert extract_hobbies("post") == []


def test_extract_hobbies_drops_non_strings_and_caps_the_count(use_model):
    use_model('[1, null, "a", "b", "c", "d", "e", "f", "g", "h", "i", "j"]')
    assert extract_hobbies("post") == list("abcdefgh")


def test_extract_hobbies_sends_the_post_text(use_model):
    fake = use_model("[]")
    extract_hobbies("went hiking")
    assert "went hiking" in fake.prompts[0]


# ---------------------------------------------------------- embeddings

@pytest.fixture
def embed_api(monkeypatch):
    calls = []

    def fake_embed(model, content, task_type, output_dimensionality):
        calls.append(list(content))
        return {"embedding": [[3.0, 4.0] for _ in content]}  # length 5, not unit length

    monkeypatch.setattr(gemini_service.genai, "embed_content", fake_embed)
    return calls


def test_embeddings_are_returned_as_unit_vectors_and_stored_raw(embed_api):
    result = get_tag_embeddings(["Hiking"])
    assert list(result["hiking"]) == pytest.approx([0.6, 0.8])
    stored = tag_embeddings_collection.find_one({"tag": "hiking"})
    assert stored["vector"] == [3.0, 4.0]
    assert stored["model"] == gemini_service.TAG_EMBEDDING_ID


def test_embeddings_are_cached_in_memory(embed_api):
    get_tag_embeddings(["hiking"])
    get_tag_embeddings(["hiking", "Hiking "])
    assert embed_api == [["hiking"]]


def test_embeddings_fall_back_to_the_database_without_calling_the_api(embed_api):
    get_tag_embeddings(["hiking"])
    gemini_service._memory_cache.clear()  # simulates a server restart
    result = get_tag_embeddings(["hiking"])
    assert list(result["hiking"]) == pytest.approx([0.6, 0.8])
    assert len(embed_api) == 1


def test_only_missing_tags_are_requested(embed_api):
    get_tag_embeddings(["hiking"])
    get_tag_embeddings(["hiking", "coffee"])
    assert embed_api[1] == ["coffee"]


def test_large_requests_are_batched(embed_api):
    get_tag_embeddings([f"tag{i}" for i in range(150)])
    assert [len(c) for c in embed_api] == [100, 50]


def test_a_single_unwrapped_vector_is_handled(monkeypatch):
    monkeypatch.setattr(
        gemini_service.genai, "embed_content", lambda **kw: {"embedding": [3.0, 4.0]}
    )
    assert list(get_tag_embeddings(["solo"])["solo"]) == pytest.approx([0.6, 0.8])


# --------------------------------------------------------- hobby map

def test_hobby_map_counts_posts_interests_and_bio_tags(make_user, make_post):
    make_user("u1", interests=["Hiking", "coffee"], bioTags=["hiking"])
    make_post("u1", tags=["hiking", "baking"])
    result = {h["tag"]: h["count"] for h in compute_hobby_map("u1")}
    assert result == {"hiking": 3, "coffee": 1, "baking": 1}


def test_hobby_map_weights_sum_to_one_and_are_sorted(make_user, make_post):
    make_user("u1", interests=["a", "b", "c"])
    make_post("u1", tags=["a", "a"])
    hobbies = compute_hobby_map("u1")
    assert hobbies[0]["tag"] == "a"
    assert sum(h["weight"] for h in hobbies) == pytest.approx(1.0, abs=0.001)


def test_hobby_map_ignores_other_users_and_empty_profiles(make_user, make_post):
    make_user("u1", interests=[])
    make_post("u2", tags=["hiking"])
    assert compute_hobby_map("u1") == []
    assert compute_hobby_map("ghost") == []


# ------------------------------------------------------------- vectors

def test_user_vector_is_the_weighted_average_of_tag_vectors():
    hobbies = [{"tag": "hiking", "weight": 0.75}, {"tag": "gaming", "weight": 0.25}]
    expected = 0.75 * fake_embedding("hiking") + 0.25 * fake_embedding("gaming")
    assert list(get_user_vector(hobbies)) == pytest.approx(list(expected))
    assert get_user_vector([]) is None


def test_cosine_similarity():
    assert cosine_similarity([1, 0], [1, 0]) == pytest.approx(1.0)
    assert cosine_similarity([1, 0], [0, 1]) == pytest.approx(0.0)
    assert cosine_similarity([0, 0], [1, 0]) == 0.0


def test_refresh_stores_map_vector_and_model(make_user):
    make_user("u1")
    hobby_map, vector = refresh_user_vector("u1")
    doc = users_collection.find_one({"userId": "u1"})
    assert doc["vectorModel"] == VECTOR_MODEL_ID
    assert len(doc["vector"]) == 8
    assert {h["tag"] for h in doc["hobbyMap"]} == {"hiking", "camping", "coffee"}
    assert vector is not None and hobby_map


def test_refresh_never_creates_a_profile_for_a_stranger():
    refresh_user_vector("ghost")
    assert users_collection.count_documents({"userId": "ghost"}) == 0


def test_refresh_clears_stale_data_when_nothing_is_left(make_user):
    make_user("u1", interests=[], vector=False, vector_placeholder=1)
    users_collection.update_one(
        {"userId": "u1"}, {"$set": {"vector": [1], "hobbyMap": [1], "vectorModel": "old"}}
    )
    assert refresh_user_vector("u1") == ([], None)
    doc = users_collection.find_one({"userId": "u1"})
    assert not {"vector", "hobbyMap", "vectorModel"} & set(doc)


def test_refresh_safe_swallows_errors(monkeypatch):
    monkeypatch.setattr(similarity_service, "refresh_user_vector", lambda uid: 1 / 0)
    refresh_user_vector_safe("u1")  # must not raise


def test_ensure_vector_keeps_a_current_vector(make_user):
    make_user("u1", vector=True)
    doc = users_collection.find_one({"userId": "u1"})
    before = doc["vectorUpdatedAt"]
    assert ensure_vector(doc) is doc
    assert users_collection.find_one({"userId": "u1"})["vectorUpdatedAt"] == before


def test_ensure_vector_rebuilds_an_outdated_one(make_user):
    make_user("u1", vector=True)
    users_collection.update_one({"userId": "u1"}, {"$set": {"vectorModel": "old-model"}})
    doc = ensure_vector(users_collection.find_one({"userId": "u1"}))
    assert doc["vectorModel"] == VECTOR_MODEL_ID
    assert users_collection.find_one({"userId": "u1"})["vectorModel"] == VECTOR_MODEL_ID


def test_ensure_vector_builds_a_missing_one_and_handles_none(make_user):
    make_user("u1")
    assert len(ensure_vector({"userId": "u1"})["vector"]) == 8
    assert ensure_vector(None) is None
    make_user("u2", interests=[])
    assert "vector" not in ensure_vector({"userId": "u2", "vector": [1]})


# ------------------------------------------------------------ bio tags

def test_bio_tags_are_stored_and_feed_the_vector(make_user):
    make_user("u1", interests=["coffee", "camping", "hiking"], bio="I love to climb")
    bio_service.refresh_bio_tags_safe("u1", "I love to climb")
    doc = users_collection.find_one({"userId": "u1"})
    assert doc["bioTags"] == ["rock climbing"]
    assert "rock climbing" in {h["tag"] for h in doc["hobbyMap"]}


def test_blank_bio_clears_the_tags(make_user):
    make_user("u1", bio="", bioTags=["gaming"])
    bio_service.refresh_bio_tags_safe("u1", "")  # the route strips whitespace, so a blank bio arrives as ""
    assert users_collection.find_one({"userId": "u1"})["bioTags"] == []


def test_a_slow_task_cannot_overwrite_a_newer_bio(make_user):
    make_user("u1", bio="new bio about baking", bioTags=[])
    bio_service.refresh_bio_tags_safe("u1", "old bio about climbing")  # bio changed meanwhile
    assert users_collection.find_one({"userId": "u1"})["bioTags"] == []


def test_bio_tagging_swallows_errors(monkeypatch):
    monkeypatch.setattr(bio_service, "extract_hobbies", lambda text: 1 / 0)
    bio_service.refresh_bio_tags_safe("u1", "anything")  # must not raise
