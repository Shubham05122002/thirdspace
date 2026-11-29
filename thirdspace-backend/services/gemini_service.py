import os
import json
import logging

import config  # noqa: F401  (loads .env)
import numpy as np
import google.generativeai as genai
from pymongo import UpdateOne

from db import tag_embeddings_collection
from services.tags_service import normalize_tag, normalize_tags

log = logging.getLogger(__name__)

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
model = genai.GenerativeModel("gemini-3.5-flash-lite")

EMBEDDING_MODEL = "models/gemini-embedding-001"
EMBEDDING_DIMS = 768
# Key for stored tag embeddings (raw API output). Unchanged, so nothing is re-embedded.
TAG_EMBEDDING_ID = f"gemini-embedding-001:{EMBEDDING_DIMS}"
# Stored next to every user vector. Bumped because user vectors are now built from
# unit-length tag vectors; old ones are rebuilt lazily on the next request.
VECTOR_MODEL_ID = f"{TAG_EMBEDDING_ID}:unit"
BATCH_SIZE = 100
MAX_TAGS_PER_POST = 8

_memory_cache: dict[str, np.ndarray] = {}  # holds unit-length vectors


def _unit(vec) -> np.ndarray:
    arr = np.asarray(vec, dtype=float)
    length = np.linalg.norm(arr)
    return arr / length if length else arr


def extract_hobbies(text: str):
    prompt = (
        "Extract hobby or interest tags from this post. "
        "Social activities count (for example hosting a party -> 'socializing', 'hosting'). "
        "Respond with ONLY a JSON array of lowercase short tags, "
        "or an empty array if there is truly no interest or activity. "
        f'Post: "{text}"'
    )

    try:
        response = model.generate_content(
            prompt,
            generation_config={"response_mime_type": "application/json"},
        )
        raw = response.text.strip()
    except Exception:
        log.exception("Gemini tag extraction failed")
        return []

    raw = raw.replace("```json", "").replace("```", "").strip()

    try:
        tags = json.loads(raw)
        if not isinstance(tags, list):
            raise ValueError("not a list")
    except Exception:
        log.warning("Could not parse tags from Gemini output: %r", raw)
        return []

    tags = normalize_tags(t for t in tags if isinstance(t, str))[:MAX_TAGS_PER_POST]
    if not tags:
        log.warning("Gemini returned no tags for post: %r", text[:60])
    return tags

def get_tag_embeddings(tags) -> dict[str, np.ndarray]:
    """Embed many tags at once: memory cache -> MongoDB -> one batched API call.
    Returned vectors are unit length."""
    wanted = normalize_tags(tags)
    result = {t: _memory_cache[t] for t in wanted if t in _memory_cache}

    missing = [t for t in wanted if t not in result]
    if missing:
        stored = tag_embeddings_collection.find(
            {"model": TAG_EMBEDDING_ID, "tag": {"$in": missing}}
        )
        for doc in stored:
            vec = _unit(doc["vector"])
            _memory_cache[doc["tag"]] = vec
            result[doc["tag"]] = vec
        missing = [t for t in wanted if t not in result]

    for start in range(0, len(missing), BATCH_SIZE):
        chunk = missing[start:start + BATCH_SIZE]
        response = genai.embed_content(
            model=EMBEDDING_MODEL,
            content=chunk,
            task_type="semantic_similarity",
            output_dimensionality=EMBEDDING_DIMS,
        )
        vectors = response["embedding"]
        if vectors and isinstance(vectors[0], (int, float)):
            vectors = [vectors]  # single item came back unwrapped

        ops = []
        for tag, vec in zip(chunk, vectors):
            unit = _unit(vec)
            _memory_cache[tag] = unit
            result[tag] = unit
            ops.append(UpdateOne(
                {"model": TAG_EMBEDDING_ID, "tag": tag},
                {"$set": {"vector": list(vec)}},  # store the raw API output
                upsert=True,
            ))
        tag_embeddings_collection.bulk_write(ops)

    return result


def get_tag_embedding(tag: str) -> np.ndarray:
    return get_tag_embeddings([tag])[normalize_tag(tag)]