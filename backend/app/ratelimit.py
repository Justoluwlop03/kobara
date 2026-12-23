"""Small in-memory sliding-window rate limiter.

Fine for one backend instance (Render). For several instances,
swap the store for Redis behind the same `hit()` function.
"""

import hmac
import ipaddress
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from app.config import get_settings

_lock = threading.Lock()
_hits: dict[str, deque[float]] = defaultdict(deque)


def _valid_ip(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def client_ip(request: Request) -> str:
    """The visitor's IP, for rate limits and the audit log.

    X-Forwarded-For is never trusted: Render's proxy appends to whatever the visitor sent, so anyone could fake it
    and dodge the limits. Instead:
    1. Requests through our website (the Next.js /api proxy) carry X-Kobara-Client-IP, which the website sets from
       the address Render's edge saw. It counts only with the shared PROXY_SECRET.
    2. Direct requests, when TRUST_TRUE_CLIENT_IP is on (Render, which sits behind Cloudflare): True-Client-IP.
    3. Otherwise the address of the connection itself (local development).
    """
    settings = get_settings()
    if settings.proxy_secret:
        sent = request.headers.get("x-kobara-proxy-secret", "")
        if sent and hmac.compare_digest(sent.encode(), settings.proxy_secret.encode()):
            ip = _valid_ip(request.headers.get("x-kobara-client-ip"))
            if ip:
                return ip
    if settings.trust_true_client_ip:
        ip = _valid_ip(request.headers.get("true-client-ip"))
        if ip:
            return ip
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
