import numpy as np

from db import tag_embeddings_collection, users_collection
from services.gemini_service import TAG_EMBEDDING_ID, VECTOR_MODEL_ID

norms = [
    np.linalg.norm(d["vector"])
    for d in tag_embeddings_collection.find({"model": TAG_EMBEDDING_ID})
]
print(f"Stored tag vectors: {len(norms)}")
print(f"Raw vector length: min {min(norms):.3f}  max {max(norms):.3f}")
print("Current VECTOR_MODEL_ID:", VECTOR_MODEL_ID)

seed = users_collection.find_one({"isSeed": True}, {"vectorModel": 1})
print("A seed user's vectorModel:", seed.get("vectorModel") if seed else "no seed users")