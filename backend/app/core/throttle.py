"""Small in-memory per-user rate limiter for the AI endpoints (free-tier protection)."""
from __future__ import annotations

import os
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Tuple

from fastapi import HTTPException

# requests allowed per user per minute, per bucket (override with env vars)
_DEFAULT_LIMITS = {"chat": 12, "generate": 6, "practice": 6, "feedback": 10}

_hits: Dict[Tuple[str, int], Deque[float]] = defaultdict(deque)


def _limit(bucket: str) -> int:
    env = os.environ.get(f"AI_{bucket.upper()}_PER_MINUTE")
    try:
        return int(env) if env else _DEFAULT_LIMITS.get(bucket, 10)
    except ValueError:
        return _DEFAULT_LIMITS.get(bucket, 10)


def enforce_ai_limit(user_id: int, bucket: str, window_s: float = 60.0) -> None:
    """Raise HTTP 429 with a Retry-After header when the user exceeds their AI quota."""
    limit = _limit(bucket)
    if limit <= 0:
        return
    now = time.monotonic()
    q = _hits[(bucket, user_id)]
    while q and now - q[0] > window_s:
        q.popleft()
    if len(q) >= limit:
        retry = int(window_s - (now - q[0])) + 1
        raise HTTPException(
            status_code=429,
            detail=f"You're sending AI requests too quickly. Please wait about {retry} seconds and try again.",
            headers={"Retry-After": str(retry)},
        )
    q.append(now)




# ── per-IP limits for unauthenticated endpoints (login, signup, invites) ────────

_ip_hits: Dict[Tuple[str, str], Deque[float]] = defaultdict(deque)


def client_ip(request) -> str:
    """Best-effort client address (first X-Forwarded-For hop when behind a proxy)."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def enforce_ip_limit(request, bucket: str, limit: int, window_s: float = 60.0) -> None:
    """429 when one address calls an unauthenticated endpoint more than ``limit`` times per window.

    Test hook: set env ``IP_LIMITS_DISABLED=1`` to switch it off."""
    if limit <= 0 or os.environ.get("IP_LIMITS_DISABLED") == "1":
        return
    ip = client_ip(request)
    now = time.monotonic()
    q = _ip_hits[(bucket, ip)]
    while q and now - q[0] > window_s:
        q.popleft()
    if len(q) >= limit:
        retry = int(window_s - (now - q[0])) + 1
        raise HTTPException(
            status_code=429,
            detail="Too many attempts. Please wait a moment and try again.",
            headers={"Retry-After": str(retry)},
        )
    q.append(now)


def reset() -> None:  # noqa: F811 - extends the earlier reset
    _hits.clear()
    _ip_hits.clear()
