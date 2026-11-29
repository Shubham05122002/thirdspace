"""List open reports grouped by target, most-reported first.

    python -m scripts.review_reports
"""
from collections import defaultdict

from db import reports_collection


def main():
    groups = defaultdict(list)
    for report in reports_collection.find({"status": "open"}).sort("createdAt", 1):
        groups[(report["targetType"], report["targetId"])].append(report)

    if not groups:
        print("No open reports.")
        return

    for (target_type, target_id), reports in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        first = reports[0]
        plural = "" if len(reports) == 1 else "s"
        print(f"\n{target_type} {target_id}  ({len(reports)} report{plural})")
        print("  reasons:", ", ".join(sorted({r["reason"] for r in reports})))
        print("  target user id:", first.get("targetUserId"))
        print("  snapshot:", first.get("snapshot"))
        for r in reports:
            if r.get("details"):
                print("  note:", r["details"])


if __name__ == "__main__":
    main()