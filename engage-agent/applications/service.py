"""In-memory applications store and scoring / Easy Apply handoff."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

_TOKEN_RE = re.compile(r"[a-z0-9+]{2,}", re.I)
_STOP = {
    "the",
    "and",
    "for",
    "with",
    "you",
    "are",
    "our",
    "your",
    "this",
    "that",
    "from",
    "will",
    "have",
    "has",
    "been",
    "job",
    "role",
    "team",
    "work",
    "etc",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _tokens(text: str) -> set[str]:
    return {t.lower() for t in _TOKEN_RE.findall(text or "") if t.lower() not in _STOP}


def fit_score(resume_text: str, job: dict[str, Any]) -> float:
    """Simple keyword overlap score 0..100."""
    resume = _tokens(resume_text)
    blob = " ".join(
        str(job.get(k) or "")
        for k in ("title", "company", "description", "experience_level", "job_type", "location")
    )
    job_toks = _tokens(blob)
    if not resume or not job_toks:
        return 0.0
    overlap = resume & job_toks
    return round(100.0 * len(overlap) / max(len(job_toks), 1), 1)


class ApplicationsStore:
    def __init__(self) -> None:
        self._by_id: dict[str, dict[str, Any]] = {}
        self._by_owner_job: dict[tuple[str, str], str] = {}

    def reset(self) -> None:
        self._by_id.clear()
        self._by_owner_job.clear()

    def upsert(self, app: dict[str, Any]) -> dict[str, Any]:
        aid = str(app["id"])
        self._by_id[aid] = app
        self._by_owner_job[(app["ownerSub"], str(app["job_id"]))] = aid
        return app

    def get(self, application_id: str) -> dict[str, Any] | None:
        return self._by_id.get(str(application_id))

    def get_by_job(self, owner_sub: str, job_id: str) -> dict[str, Any] | None:
        aid = self._by_owner_job.get((owner_sub, str(job_id)))
        if not aid:
            return None
        return self._by_id.get(aid)


_store = ApplicationsStore()


def get_applications_store() -> ApplicationsStore:
    return _store


def reset_applications_store() -> None:
    _store.reset()


async def score_job(
    owner: str,
    job_id: str,
    job: dict[str, Any],
    resume_text: str,
) -> dict[str, Any]:
    store = get_applications_store()
    existing = store.get_by_job(owner, job_id)
    score = fit_score(resume_text, job)
    status = "scored" if score > 0 else "needs_review"
    app: dict[str, Any] = {
        "id": (existing or {}).get("id") or str(uuid4()),
        "ownerSub": owner,
        "job_id": str(job_id),
        "job": {
            "id": job.get("id") or job_id,
            "title": job.get("title"),
            "company": job.get("company"),
            "apply_url": job.get("apply_url"),
            "easy_apply": job.get("easy_apply"),
            "source": job.get("source") or "linkedin",
        },
        "fit_score": score,
        "status": status,
        "failure_reason": None,
        "apply_url": job.get("apply_url") or job.get("linkedin_url"),
        "scored_at": _now_iso(),
        "updated_at": _now_iso(),
    }
    if existing:
        app["created_at"] = existing.get("created_at") or _now_iso()
    else:
        app["created_at"] = _now_iso()
    return store.upsert(app)


async def get_by_job(owner: str, job_id: str) -> dict[str, Any] | None:
    return get_applications_store().get_by_job(owner, job_id)


async def get_application(application_id: str) -> dict[str, Any] | None:
    return get_applications_store().get(application_id)


async def approve(application_id: str, owner: str | None = None) -> dict[str, Any]:
    store = get_applications_store()
    app = store.get(application_id)
    if not app:
        raise LookupError("Application not found")
    if owner and app.get("ownerSub") != owner:
        raise LookupError("Application not found")
    app = dict(app)
    app["status"] = "needs_manual"
    app["failure_reason"] = "linkedin_easy_apply_handoff"
    app["updated_at"] = _now_iso()
    return store.upsert(app)


async def mark_manual_done(application_id: str, owner: str | None = None) -> dict[str, Any]:
    store = get_applications_store()
    app = store.get(application_id)
    if not app:
        raise LookupError("Application not found")
    if owner and app.get("ownerSub") != owner:
        raise LookupError("Application not found")
    app = dict(app)
    app["status"] = "submitted"
    app["updated_at"] = _now_iso()
    app["submitted_at"] = _now_iso()
    return store.upsert(app)


async def apply_with_resume(
    owner: str,
    job_id: str,
    job: dict[str, Any],
    resume_text: str,
) -> dict[str, Any]:
    """Score if needed, then approve for LinkedIn Easy Apply handoff."""
    app = await get_by_job(owner, job_id)
    if not app or app.get("status") in {None, "needs_review"}:
        app = await score_job(owner, job_id, job, resume_text)
    status = str(app.get("status") or "")
    if status == "submitted":
        return app
    if status == "needs_manual" and app.get("failure_reason") == "linkedin_easy_apply_handoff":
        return app
    return await approve(str(app["id"]), owner=owner)
