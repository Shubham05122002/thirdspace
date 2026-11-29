import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException

from services.auth_service import current_user_id

# In memory: resets when the server restarts and is not shared between worker
# processes. Fine for one server; use a shared store (for example Redis) later.
_hits: dict[tuple[str, str], deque] = defaultdict(deque)


def rate_limit(name: str, max_calls: int, per_seconds: int):
    """Allow at most max_calls per user every per_seconds, for one named action."""

    def dependency(me: str = Depends(current_user_id)) -> None:
        now = time.monotonic()
        window = _hits[(name, me)]
        while window and now - window[0] > per_seconds:
            window.popleft()
        if len(window) >= max_calls:
            raise HTTPException(status_code=429, detail="Too many requests. Please slow down.")
        window.append(now)

    return dependency