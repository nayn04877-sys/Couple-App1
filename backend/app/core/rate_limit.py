from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import HTTPException, Request, status

from app.core.config import get_settings


class SlidingWindowLimiter:
    """Small in-process limiter. Use a shared store (Redis) when scaling out."""

    def __init__(self) -> None:
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window_seconds: int = 60) -> None:
        now = time.monotonic()
        bucket = self._hits[key]
        while bucket and now - bucket[0] > window_seconds:
            bucket.popleft()
        if len(bucket) >= limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please slow down.",
                headers={"Retry-After": str(window_seconds)},
            )
        bucket.append(now)


limiter = SlidingWindowLimiter()


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def limit_login(request: Request) -> None:
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return
    limiter.check(f"login:{client_ip(request)}", settings.login_rate_limit_per_minute)


def limit_sensitive(request: Request) -> None:
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return
    limiter.check(f"sensitive:{client_ip(request)}", 30)
