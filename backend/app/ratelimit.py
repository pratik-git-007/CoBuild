"""In-memory sliding-window rate limiter (NFR-8).

Limits sign-ups, swipes and messages to reduce spam. For a single-process
MVP deployment; swap for Redis when scaling horizontally.
"""
from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import HTTPException, status

from .config import get_settings

settings = get_settings()
_buckets: dict[str, deque[float]] = defaultdict(deque)


def rate_limit(key: str, max_calls: int, window_seconds: int) -> None:
    now = time.time()
    bucket = _buckets[key]
    cutoff = now - window_seconds
    while bucket and bucket[0] < cutoff:
        bucket.popleft()
    if len(bucket) >= max_calls:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many requests — please slow down.",
        )
    bucket.append(now)


def limit_auth(ip: str) -> None:
    rate_limit(f"auth:{ip}", settings.rate_limit_auth, 15 * 60)


def limit_swipe(user_id: int) -> None:
    rate_limit(f"swipe:{user_id}", settings.rate_limit_swipe, 60 * 60)


def limit_message(user_id: int) -> None:
    rate_limit(f"msg:{user_id}", settings.rate_limit_message, 60 * 60)


def limit_signup(ip: str) -> None:
    rate_limit(f"signup:{ip}", 10, 60 * 60)
