"""Small in-memory sliding-window rate limiter.

Good enough for a single-instance demo on Render. For several instances,
swap the store for Redis behind the same `hit()` function.
"""

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

_lock = threading.Lock()
_hits: dict[str, deque[float]] = defaultdict(deque)


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def hit(bucket: str, key: str, limit: int, window_seconds: int) -> None:
    now = time.monotonic()
    k = f"{bucket}:{key}"
    with _lock:
        q = _hits[k]
        while q and now - q[0] > window_seconds:
            q.popleft()
        if len(q) >= limit:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Too many attempts. Please wait a moment and try again.",
            )
        q.append(now)


def rate_limit(bucket: str, limit: int, window_seconds: int):
    """FastAPI dependency: limit requests per client IP."""

    def dep(request: Request) -> None:
        hit(bucket, client_ip(request), limit, window_seconds)

    return dep


def reset() -> None:
    with _lock:
        _hits.clear()
