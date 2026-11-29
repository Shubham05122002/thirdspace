"""Judge ranking quality on seed users and suggest calibration values.

    python -m scripts.eval_matching
"""
import statistics

from db import users_collection
from services.matching_service import recommend

TOP_K = 5
RADIUS_M = 5000


def summarize(values):
    return f"mean {statistics.mean(values):.3f}  min {min(values):.3f}  max {max(values):.3f}"


def main():
    seeds = list(users_collection.find({"isSeed": True}, {"_id": 0, "userId": 1, "cluster": 1}))
    if not seeds:
        print("No seed users found. Run: python -m scripts.seed")
        return

    cluster_of = {s["userId"]: s["cluster"] for s in seeds}
    precisions, same_cos, diff_cos = [], [], []

    for s in seeds:
        recs = recommend(s["userId"], RADIUS_M, limit=1000, with_signals=True) or []
        recs = [r for r in recs if r["userId"] in cluster_of]  # ignore real users

        for r in recs:
            bucket = same_cos if cluster_of[r["userId"]] == s["cluster"] else diff_cos
            bucket.append(r["signals"]["rawCosine"])

        top = recs[:TOP_K]
        if top:
            hits = sum(cluster_of[r["userId"]] == s["cluster"] for r in top)
            precisions.append(hits / len(top))

    if not precisions:
        print("No recommendations came back. Check that seed users have vectors and locations.")
        return

    print(f"Precision@{TOP_K}: {statistics.mean(precisions):.2f}   (random guessing is about 0.20)")
    print(f"Raw cosine, SAME cluster:      {summarize(same_cos)}")
    print(f"Raw cosine, DIFFERENT cluster: {summarize(diff_cos)}")

    if len(same_cos) > 1:
        floor = statistics.mean(diff_cos)
        ceiling = statistics.quantiles(same_cos, n=10)[-1]  # 90th percentile
        print(f"\nSuggested SEMANTIC_FLOOR   = {floor:.2f}")
        print(f"Suggested SEMANTIC_CEILING = {ceiling:.2f}")
        print("Edit these two constants in services/matching_service.py.")


if __name__ == "__main__":
    main()