"""In-process LinkedIn guest search quota, cache, and per-user rate limits."""

from __future__ import annotations

import hashlib
import os
import time
from dataclasses import dataclass, field
from typing import Any

CACHE_TTL_SEC = 900
CACHE_TTL_FRESH_SEC = 60
HOUR_LIMIT = 30
SEARCH_COST = 1
DEFAULT_DAILY_LIMIT = 200


@dataclass
class QuotaState:
    daily_limit: int = DEFAULT_DAILY_LIMIT
    remaining: int = DEFAULT_DAILY_LIMIT
    searches_by_user: dict[str, list[float]] = field(default_factory=dict)
    search_cache: dict[str, tuple[float, Any]] = field(default_factory=dict)

    @classmethod
    def from_env(cls) -> QuotaState:
        limit = int(os.getenv("LINKEDIN_DAILY_QUOTA") or DEFAULT_DAILY_LIMIT)
        return cls(daily_limit=limit, remaining=limit)


_state = QuotaState.from_env()


def reset_state(state: QuotaState | None = None) -> None:
    global _state
    _state = state or QuotaState.from_env()


def cache_key(
    keywords: str,
    location: str = "",
    remote: str = "",
    date_posted: str = "",
    start: int = 0,
    limit: int = 20,
    sort: str = "recent",
    easy_apply: str = "",
) -> str:
    raw = (
        f"{keywords}|{location}|{remote}|{date_posted}|{start}|{limit}"
        f"|{sort}|{easy_apply}"
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def _cache_ttl(*, date_posted: str = "", sort: str = "") -> int:
    dp = (date_posted or "").strip().lower()
    sk = (sort or "").strip().lower()
    if dp in {"past_24_hours", "past_day"} or sk in {"recent", "date", "dd"}:
        return CACHE_TTL_FRESH_SEC
    return CACHE_TTL_SEC


def get_cached(
    key: str,
    *,
    date_posted: str = "",
    sort: str = "",
) -> Any | None:
    row = _state.search_cache.get(key)
    if not row:
        return None
    ts, payload = row
    ttl = _cache_ttl(date_posted=date_posted, sort=sort)
    if time.time() - ts > ttl:
        _state.search_cache.pop(key, None)
        return None
    return payload


def set_cached(key: str, payload: Any) -> None:
    _state.search_cache[key] = (time.time(), payload)


def _prune_user_searches(owner_sub: str, now: float) -> list[float]:
    window = _state.searches_by_user.get(owner_sub, [])
    window = [t for t in window if now - t < 3600]
    _state.searches_by_user[owner_sub] = window
    return window


def check_rate_limit(owner_sub: str) -> None:
    now = time.time()
    window = _prune_user_searches(owner_sub, now)
    if len(window) >= HOUR_LIMIT:
        raise RateLimitError("Too many searches this hour")


def record_search(owner_sub: str, *, from_cache: bool, count_hourly: bool = True) -> None:
    if from_cache:
        return
    now = time.time()
    if count_hourly:
        window = _prune_user_searches(owner_sub, now)
        window.append(now)
        _state.searches_by_user[owner_sub] = window
    _state.remaining = max(_state.remaining - SEARCH_COST, 0)


def searches_this_hour(owner_sub: str) -> int:
    now = time.time()
    return len(_prune_user_searches(owner_sub, now))


def quota_status(owner_sub: str) -> dict[str, Any]:
    return {
        "remaining": max(_state.remaining, 0),
        "limit": _state.daily_limit,
        "searchesThisHour": searches_this_hour(owner_sub),
        "hourLimit": HOUR_LIMIT,
    }


def ensure_quota_available() -> None:
    if _state.remaining < SEARCH_COST:
        raise QuotaExceededError("LinkedIn daily search limit — try later")


class QuotaExceededError(Exception):
    pass


class RateLimitError(Exception):
    pass
