import re

MAX_TAG_LENGTH = 40


def normalize_tag(tag) -> str:
    return re.sub(r"\s+", " ", str(tag).strip().lower())[:MAX_TAG_LENGTH]


def normalize_tags(tags) -> list[str]:
    seen, cleaned = set(), []
    for tag in tags:
        norm = normalize_tag(tag)
        if norm and norm not in seen:
            seen.add(norm)
            cleaned.append(norm)
    return cleaned