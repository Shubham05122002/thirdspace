from db import chat_links_collection


def blocked_between(me: str, others: list) -> set:
    """Of `others`, everyone I blocked plus everyone who blocked me (both directions)."""
    if not others:
        return set()
    i_blocked = {
        row["senderId"]
        for row in chat_links_collection.find(
            {"recipientId": me, "senderId": {"$in": others}, "status": "blocked"},
            {"senderId": 1},
        )
    }
    blocked_me = {
        row["recipientId"]
        for row in chat_links_collection.find(
            {"recipientId": {"$in": others}, "senderId": me, "status": "blocked"},
            {"recipientId": 1},
        )
    }
    return i_blocked | blocked_me


def all_blocked_ids(me: str) -> set:
    """Everyone I blocked plus everyone who blocked me, without needing a candidate list."""
    others = set()
    for row in chat_links_collection.find(
        {"status": "blocked", "$or": [{"recipientId": me}, {"senderId": me}]},
        {"recipientId": 1, "senderId": 1},
    ):
        others.add(row["senderId"] if row["recipientId"] == me else row["recipientId"])
    return others
