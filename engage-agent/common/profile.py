"""In-memory profile config (resume_text for scoring / apply)."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

_DEFAULT: dict[str, Any] = {
    "id": "default",
    "resume_text": "",
    "resume_structured": {},
    "updated_at": None,
}

_profiles: dict[str, dict[str, Any]] = {}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def reset_profiles() -> None:
    _profiles.clear()


def get_profile(owner_sub: str = "dev-user") -> dict[str, Any]:
    row = _profiles.get(owner_sub)
    if row is None:
        row = deepcopy(_DEFAULT)
        row["ownerSub"] = owner_sub
        _profiles[owner_sub] = row
    return deepcopy(row)


def put_profile(owner_sub: str, *, resume_text: str | None = None, resume_structured: dict[str, Any] | None = None) -> dict[str, Any]:
    row = get_profile(owner_sub)
    if resume_text is not None:
        row["resume_text"] = resume_text
    if resume_structured is not None:
        row["resume_structured"] = resume_structured
    row["updated_at"] = _now_iso()
    row["ownerSub"] = owner_sub
    _profiles[owner_sub] = row
    return deepcopy(row)
