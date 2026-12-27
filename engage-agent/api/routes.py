"""Compat MCP routes + /v1 extras."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response

from api.schemas import (
    LibraryListResponse,
    PatchJobIn,
    ProfileConfigIn,
    SaveAllSearchIn,
    SaveJobIn,
    SearchResponse,
)
from applications import service as apps_svc
from common.auth import AuthUser, get_current_user
from common.logging_setup import bind_request_id, get_logger
from common.profile import get_profile, put_profile
from library import jobs as save_all_jobs
from library import service as library_svc
from library.store import get_store
from linkedin import quota as quota_mod
from linkedin.client import LinkedInParseError, LinkedInThrottleError, get_job, search_jobs
from linkedin.filters import validate_keywords

log = get_logger("engage.api")

compat = APIRouter(tags=["compat"])
v1 = APIRouter(prefix="/v1", tags=["v1"])


def _request_id(request: Request) -> str:
    rid = request.headers.get("x-request-id") or str(uuid.uuid4())
    bind_request_id(rid)
    return rid


def _keywords(role: str | None, q: str | None) -> str:
    raw = (role or "").strip() or (q or "").strip()
    try:
        return validate_keywords(raw)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


def _parse_bool(value: Any) -> bool | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    s = str(value).strip().lower()
    if s in {"1", "true", "yes"}:
        return True
    if s in {"0", "false", "no"}:
        return False
    return None


async def _run_search(
    *,
    keywords: str,
    owner_sub: str,
    location: str = "",
    remote: bool | str | None = None,
    date_posted: str = "",
    easy_apply: bool | None = None,
    experience_level: str = "",
    job_type: str = "",
    start: int = 0,
    limit: int = 25,
    sort: str = "recent",
) -> dict[str, Any]:
    remote_key = ""
    if remote is True:
        remote_key = "remote"
    elif isinstance(remote, str):
        remote_key = remote.strip().lower()

    key = quota_mod.cache_key(
        keywords,
        location=location,
        remote=remote_key,
        date_posted=date_posted,
        start=start,
        limit=limit,
        sort=sort or "recent",
        easy_apply="1" if easy_apply is True else "",
    )
    cached = quota_mod.get_cached(key, date_posted=date_posted, sort=sort or "recent")
    if cached is not None:
        quota_mod.record_search(owner_sub, from_cache=True)
        return {**cached, "cached": True}

    try:
        quota_mod.check_rate_limit(owner_sub)
        quota_mod.ensure_quota_available()
    except quota_mod.RateLimitError as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except quota_mod.QuotaExceededError as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc

    try:
        result = await search_jobs(
            keywords,
            location=location,
            remote=remote,
            date_posted=date_posted,
            easy_apply=easy_apply,
            experience_level=experience_level,
            job_type=job_type,
            start=start,
            limit=limit,
            sort=sort or "recent",
        )
    except LinkedInThrottleError as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except LinkedInParseError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    except TimeoutError as exc:
        raise HTTPException(status.HTTP_504_GATEWAY_TIMEOUT, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    quota_mod.record_search(owner_sub, from_cache=False)
    quota_mod.set_cached(key, {k: v for k, v in result.items() if k != "cached"})
    return {**result, "cached": False}


# --- Compat (am-engage MCP) -------------------------------------------------


@compat.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "am-engage"}


@compat.get("/jobs")
async def list_jobs(
    request: Request,
    source: str = Query("linkedin"),
    role: str = Query(""),
    q: str = Query(""),
    remote: str | None = Query(None),
    limit: int = Query(20, ge=1, le=100),
    location: str = Query(""),
    datePosted: str = Query(""),
    easyApply: str | None = Query(None),
    experienceLevel: str = Query(""),
    start: int = Query(0, ge=0),
    sort: str = Query("recent"),
    user: AuthUser = Depends(get_current_user),
) -> list[dict[str, Any]]:
    """Return a plain JSON array for the am-engage MCP bridge."""
    _request_id(request)
    if (source or "linkedin").strip().lower() not in {"linkedin", ""}:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="only source=linkedin supported")
    keywords = _keywords(role, q)
    remote_val: bool | str | None = _parse_bool(remote)
    if remote_val is None and remote and remote.strip().lower() in {"remote", "hybrid", "onsite", "on-site"}:
        remote_val = remote.strip().lower()
    result = await _run_search(
        keywords=keywords,
        owner_sub=user.owner_sub,
        location=location,
        remote=remote_val,
        date_posted=datePosted,
        easy_apply=_parse_bool(easyApply),
        experience_level=experienceLevel,
        start=start,
        limit=limit,
        sort=sort,
    )
    return list(result.get("items") or [])


@compat.get("/jobs/{job_id}")
async def get_job_compat(
    job_id: str,
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict[str, Any]:
    _request_id(request)
    try:
        return await get_job(job_id)
    except LinkedInThrottleError as exc:
        # Prefer saved library snapshot when LinkedIn auth-walls / throttles
        saved = await library_svc.get_saved(user.owner_sub, job_id)
        if saved:
            out = dict(saved)
            out.setdefault("id", job_id)
            out["fromLibrary"] = True
            return out
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except LinkedInParseError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    except LookupError as exc:
        saved = await library_svc.get_saved(user.owner_sub, job_id)
        if saved:
            out = dict(saved)
            out.setdefault("id", job_id)
            out["fromLibrary"] = True
            return out
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@compat.get("/profile-config")
async def get_profile_config(
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict[str, Any]:
    _request_id(request)
    return get_profile(user.owner_sub)


@compat.put("/profile-config")
async def put_profile_config(
    body: ProfileConfigIn,
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict[str, Any]:
    _request_id(request)
    return put_profile(
        user.owner_sub,
        resume_text=body.resume_text,
        resume_structured=body.resume_structured,
    )


@compat.post("/applications/score/{job_id}")
async def score_application(
    job_id: str,
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict[str, Any]:
    _request_id(request)
    profile = get_profile(user.owner_sub)
    resume = (profile.get("resume_text") or "").strip()
    if not resume:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="resume_text required on profile")
    try:
        job = await get_job(job_id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except LinkedInThrottleError as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except LinkedInParseError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    return await apps_svc.score_job(user.owner_sub, job_id, job, resume)


@compat.get("/applications/by-job/{job_id}")
async def application_by_job(
    job_id: str,
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict[str, Any] | None:
    _request_id(request)
    return await apps_svc.get_by_job(user.owner_sub, job_id)


@compat.post("/applications/{application_id}/approve")
async def approve_application(
    application_id: str,
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict[str, Any]:
    _request_id(request)
    try:
        return await apps_svc.approve(application_id, owner=user.owner_sub)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@compat.post("/applications/{application_id}/mark-manual-done")
async def mark_manual_done(
    application_id: str,
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict[str, Any]:
    _request_id(request)
    try:
        return await apps_svc.mark_manual_done(application_id, owner=user.owner_sub)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


# --- v1 extras --------------------------------------------------------------


@v1.get("/quota")
async def get_quota(
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict[str, Any]:
    _request_id(request)
    return quota_mod.quota_status(user.owner_sub)


@v1.get("/jobs/search", response_model=SearchResponse)
async def jobs_search(
    request: Request,
    role: str = Query(""),
    q: str = Query(""),
    remote: str | None = Query(None),
    limit: int = Query(25, ge=1, le=100),
    location: str = Query(""),
    datePosted: str = Query(""),
    easyApply: str | None = Query(None),
    experienceLevel: str = Query(""),
    jobType: str = Query(""),
    start: int = Query(0, ge=0),
    sort: str = Query("recent"),
    user: AuthUser = Depends(get_current_user),
) -> dict[str, Any]:
    rid = _request_id(request)
    keywords = _keywords(role, q)
    remote_val: bool | str | None = _parse_bool(remote)
    if remote_val is None and remote and remote.strip().lower() in {"remote", "hybrid", "onsite", "on-site"}:
        remote_val = remote.strip().lower()
    result = await _run_search(
        keywords=keywords,
        owner_sub=user.owner_sub,
        location=location,
        remote=remote_val,
        date_posted=datePosted,
        easy_apply=_parse_bool(easyApply),
        experience_level=experienceLevel,
        job_type=jobType,
        start=start,
        limit=limit,
        sort=sort,
    )
    store = get_store()
    ids = [str(i.get("id") or "") for i in result.get("items") or []]
    saved = await store.existing_ids(user.owner_sub, ids)
    for item in result.get("items") or []:
        item["alreadySaved"] = str(item.get("id") or "") in saved
    log.info(
        "search",
        extra={
            "route": "/v1/jobs/search",
            "ownerSub": user.owner_sub,
            "request_id": rid,
            "quota_remaining": quota_mod._state.remaining,  # noqa: SLF001
        },
    )
    return result


@v1.post("/library")
async def save_library(
    body: SaveJobIn,
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict[str, Any]:
    _request_id(request)
    try:
        return await library_svc.save_job(
            user.owner_sub,
            body.jobId,
            job_snapshot=body.job,
        )
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except LinkedInThrottleError as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except LinkedInParseError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@v1.get("/library", response_model=LibraryListResponse)
async def list_library(
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict[str, Any]:
    _request_id(request)
    items = await library_svc.list_library(user.owner_sub)
    return {"items": items, "count": len(items)}


@v1.post("/library/save-all")
async def start_save_all_search(
    body: SaveAllSearchIn,
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict[str, Any]:
    _request_id(request)
    try:
        job = await save_all_jobs.start_save_all(
            user.owner_sub,
            body.q,
            max_pages=body.maxPages,
            max_results=body.maxResults,
            location=body.location or "",
            remote=body.remote,
            date_posted=body.datePosted or "",
            easy_apply=body.easyApply,
            sort=body.sort or "recent",
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return job.to_dict()


@v1.get("/library/save-all-active")
async def get_active_save_all(
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict[str, Any]:
    _request_id(request)
    job = await save_all_jobs.active_job_for_async(user.owner_sub)
    if not job or job.status not in {"queued", "running"}:
        return {"job": None}
    return {"job": job.to_dict()}


@v1.get("/library/save-all/{job_id}")
async def get_save_all_job(
    job_id: str,
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict[str, Any]:
    _request_id(request)
    job = await save_all_jobs.get_job_async(job_id)
    if not job or job.ownerSub != user.owner_sub:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Job not found")
    return job.to_dict()


@v1.post("/library/save-all/{job_id}/cancel")
async def cancel_save_all_job(
    job_id: str,
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict[str, Any]:
    _request_id(request)
    job = await save_all_jobs.request_cancel(job_id, user.owner_sub)
    if not job:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Job not found")
    return job.to_dict()


@v1.get("/library/export")
async def export_library(
    request: Request,
    format: str = Query("csv", pattern="^(csv|json)$"),
    user: AuthUser = Depends(get_current_user),
) -> Response:
    _request_id(request)
    items = await library_svc.list_library(user.owner_sub)
    if format == "json":
        body = library_svc.export_library_json(items)
        return Response(
            content=body,
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="engage-library.json"'},
        )
    body = library_svc.export_library_csv(items)
    return Response(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="engage-library.csv"'},
    )


@v1.get("/library/{job_id}")
async def get_library_item(
    job_id: str,
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict[str, Any]:
    _request_id(request)
    row = await library_svc.get_saved(user.owner_sub, job_id)
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Not found")
    return row


@v1.patch("/library/{job_id}")
async def patch_library_item(
    job_id: str,
    body: PatchJobIn,
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> dict[str, Any]:
    _request_id(request)
    row = await library_svc.patch_saved(
        user.owner_sub,
        job_id,
        tags=body.tags,
        notes=body.notes,
    )
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Not found")
    return row


@v1.delete("/library/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_library_item(
    job_id: str,
    request: Request,
    user: AuthUser = Depends(get_current_user),
) -> None:
    _request_id(request)
    ok = await library_svc.delete_saved(user.owner_sub, job_id)
    if not ok:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Not found")
