"""Search filter helpers for LinkedIn guest job listings."""

from __future__ import annotations

from typing import Any

# LinkedIn guest filter codes
REMOTE_CODES = {
    "on-site": "1",
    "onsite": "1",
    "remote": "2",
    "hybrid": "3",
}

DATE_CODES = {
    "past_24_hours": "r86400",
    "past_day": "r86400",
    "past_week": "r604800",
    "past_month": "r2592000",
    "past_60_days": "r5184000",
    "past_two_months": "r5184000",
}

EXPERIENCE_CODES = {
    "internship": "1",
    "entry": "2",
    "associate": "3",
    "mid_senior": "4",
    "mid-senior": "4",
    "director": "5",
    "executive": "6",
}

JOB_TYPE_CODES = {
    "full_time": "F",
    "full-time": "F",
    "part_time": "P",
    "part-time": "P",
    "contract": "C",
    "temporary": "T",
    "internship": "I",
    "other": "O",
}


def build_guest_params(
    *,
    keywords: str,
    location: str = "",
    remote: bool | str | None = None,
    date_posted: str = "",
    easy_apply: bool | None = None,
    experience_level: str = "",
    job_type: str = "",
    start: int = 0,
    sort: str = "recent",
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "keywords": keywords.strip(),
        "start": max(0, int(start)),
    }
    loc = (location or "").strip()
    if loc:
        params["location"] = loc

    if remote is True:
        params["f_WT"] = REMOTE_CODES["remote"]
    elif isinstance(remote, str) and remote.strip():
        code = REMOTE_CODES.get(remote.strip().lower())
        if code:
            params["f_WT"] = code

    dp = (date_posted or "").strip().lower()
    if dp and dp in DATE_CODES:
        params["f_TPR"] = DATE_CODES[dp]

    if easy_apply is True:
        params["f_AL"] = "true"

    exp = (experience_level or "").strip().lower()
    if exp and exp in EXPERIENCE_CODES:
        params["f_E"] = EXPERIENCE_CODES[exp]

    jt = (job_type or "").strip().lower()
    if jt and jt in JOB_TYPE_CODES:
        params["f_JT"] = JOB_TYPE_CODES[jt]

    # LinkedIn guest: DD = date descending (most recent)
    sort_key = (sort or "recent").strip().lower()
    if sort_key in {"recent", "date", "dd"}:
        params["sortBy"] = "DD"

    return params


def validate_keywords(q: str) -> str:
    raw = (q or "").strip()
    if not raw:
        raise ValueError("keywords required")
    if len(raw) > 200:
        raise ValueError("keywords too long")
    return raw
