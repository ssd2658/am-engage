"""Background Save-all-search jobs — walk LinkedIn guest pages, upsert new jobs."""

from __future__ import annotations

import asyncio
import time
from dataclasses import asdict, dataclass, field
from typing import Any
from uuid import uuid4

from common.logging_setup import get_logger
from library import service as library_svc
from library.store import get_store
from linkedin import quota as quota_mod
from linkedin.client import LinkedInParseError, LinkedInThrottleError, search_jobs
from linkedin.filters import validate_keywords

log = get_logger("engage.save_all")

DEFAULT_MAX_PAGES = 10
PAGE_SIZE = 25
PAGE_PAUSE_SEC = 0.2

_TERMINAL = frozenset({"completed", "cancelled", "failed", "paused_quota"})
_ACTIVE = frozenset({"queued", "running"})


@dataclass
class SaveAllJob:
    jobId: str
    ownerSub: str
    q: str
    status: str = "queued"
    message: str = ""
    pagesDone: int = 0
    maxPages: int = DEFAULT_MAX_PAGES
    pageSize: int = PAGE_SIZE
    estimatedPages: int = 0
    jobsSeen: int = 0
    saved: int = 0
    skipped: int = 0
    errors: int = 0
    nextStart: int | None = 0
    location: str = ""
    remote: bool | str | None = None
    datePosted: str = ""
    easyApply: bool | None = None
    sort: str = "recent"
    startedAt: float = field(default_factory=time.time)
    finishedAt: float | None = None
    cancelRequested: bool = False

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("cancelRequested", None)
        d["elapsedSec"] = int((self.finishedAt or time.time()) - self.startedAt)
        d["channelsSeen"] = self.jobsSeen  # mkt-shaped alias for UI progress
        return d


_jobs: dict[str, SaveAllJob] = {}
_tasks: dict[str, asyncio.Task[None]] = {}
_owner_active: dict[str, str] = {}


def reset_jobs() -> None:
    """Test helper — clear in-memory job state."""
    for task in list(_tasks.values()):
        task.cancel()
    _jobs.clear()
    _tasks.clear()
    _owner_active.clear()


def get_job(job_id: str) -> SaveAllJob | None:
    return _jobs.get(job_id)


async def get_job_async(job_id: str) -> SaveAllJob | None:
    return _jobs.get(job_id)


def active_job_for(owner_sub: str) -> SaveAllJob | None:
    jid = _owner_active.get(owner_sub)
    if jid:
        job = _jobs.get(jid)
        if job and job.status in _ACTIVE:
            return job
    for job in _jobs.values():
        if job.ownerSub == owner_sub and job.status in _ACTIVE:
            return job
    return None


async def active_job_for_async(owner_sub: str) -> SaveAllJob | None:
    return active_job_for(owner_sub)


async def request_cancel(job_id: str, owner_sub: str) -> SaveAllJob | None:
    job = await get_job_async(job_id)
    if not job or job.ownerSub != owner_sub:
        return None
    job.cancelRequested = True
    if job.status in _ACTIVE:
        job.message = "Cancel requested — finishing current page…"
    return job


async def start_save_all(
    owner_sub: str,
    q: str,
    *,
    max_pages: int | None = None,
    max_results: int | None = None,
    location: str = "",
    remote: bool | str | None = None,
    date_posted: str = "",
    easy_apply: bool | None = None,
    sort: str = "recent",
) -> SaveAllJob:
    existing = await active_job_for_async(owner_sub)
    if existing and existing.status in _ACTIVE and existing.jobId in _tasks:
        raise RuntimeError(f"Save-all already running ({existing.jobId})")

    raw = validate_keywords(q)
    limit = max(1, min(int(max_results or PAGE_SIZE), 100))
    pages = max(1, min(DEFAULT_MAX_PAGES, int(max_pages or DEFAULT_MAX_PAGES)))

    job = SaveAllJob(
        jobId=str(uuid4()),
        ownerSub=owner_sub,
        q=raw,
        maxPages=pages,
        pageSize=limit,
        estimatedPages=pages,
        nextStart=0,
        location=(location or "").strip(),
        remote=remote,
        datePosted=(date_posted or "").strip(),
        easyApply=easy_apply,
        sort=(sort or "recent").strip() or "recent",
        message="Starting — walking search pages and saving jobs",
    )
    _jobs[job.jobId] = job
    _owner_active[owner_sub] = job.jobId
    _tasks[job.jobId] = asyncio.create_task(_run_job(job))
    return job


async def _persist_page(owner_sub: str, items: list[dict[str, Any]]) -> tuple[int, int]:
    if not items:
        return 0, 0
    store = get_store()
    ids = [str(j.get("id") or j.get("jobId") or "") for j in items]
    existing = await store.existing_ids(owner_sub, ids)
    saved = 0
    skipped = 0
    for item in items:
        jid = str(item.get("id") or item.get("jobId") or "")
        if not jid:
            continue
        if jid in existing:
            skipped += 1
            continue
        try:
            await library_svc.save_job(owner_sub, jid, job_snapshot=item)
            existing.add(jid)
            saved += 1
        except Exception:  # noqa: BLE001
            log.exception("save-all item failed", extra={"jobId": jid})
    return saved, skipped


async def _run_job(job: SaveAllJob) -> None:
    job.status = "running"
    start = int(job.nextStart or 0)
    try:
        while job.pagesDone < job.maxPages:
            if job.cancelRequested:
                job.status = "cancelled"
                job.message = (
                    f"Cancelled at page {job.pagesDone}. "
                    f"Saved {job.saved} · skipped {job.skipped}."
                )
                break

            try:
                quota_mod.check_rate_limit(job.ownerSub)
                quota_mod.ensure_quota_available()
            except quota_mod.QuotaExceededError:
                job.status = "paused_quota"
                job.message = (
                    "Paused — LinkedIn daily quota exhausted. "
                    f"Saved {job.saved} so far; skipped {job.skipped}."
                )
                break
            except quota_mod.RateLimitError:
                job.status = "paused_quota"
                job.message = (
                    "Paused — hourly rate limit. "
                    f"Saved {job.saved} so far; skipped {job.skipped}."
                )
                break

            try:
                page = await search_jobs(
                    job.q,
                    location=job.location,
                    remote=job.remote,
                    date_posted=job.datePosted,
                    easy_apply=job.easyApply,
                    start=start,
                    limit=job.pageSize,
                    sort=job.sort,
                )
                quota_mod.record_search(job.ownerSub, from_cache=False)
            except LinkedInThrottleError as exc:
                job.status = "paused_quota"
                job.message = f"Paused — LinkedIn throttle: {exc}"
                break
            except (LinkedInParseError, TimeoutError, LookupError) as exc:
                job.errors += 1
                job.status = "failed"
                job.message = f"Search failed: {exc}"
                break

            items = list(page.get("items") or [])
            job.jobsSeen += len(items)
            s, sk = await _persist_page(job.ownerSub, items)
            job.saved += s
            job.skipped += sk
            job.pagesDone += 1
            next_start = page.get("nextStart")
            job.nextStart = int(next_start) if next_start is not None else None
            job.message = (
                f"Page {job.pagesDone}/{job.maxPages} · "
                f"saved {job.saved} · skipped {job.skipped} · seen {job.jobsSeen}"
            )

            if next_start is None or not items:
                job.status = "completed"
                job.message = (
                    f"Done. Saved {job.saved} · skipped {job.skipped} · "
                    f"seen {job.jobsSeen} across {job.pagesDone} page(s)."
                )
                break

            start = int(next_start)
            await asyncio.sleep(PAGE_PAUSE_SEC)
        else:
            job.status = "completed"
            job.message = (
                f"Reached max pages ({job.maxPages}). "
                f"Saved {job.saved} · skipped {job.skipped} · seen {job.jobsSeen}."
            )
    except Exception as exc:  # noqa: BLE001
        log.exception("save-all failed", extra={"jobId": job.jobId})
        job.status = "failed"
        job.message = f"Failed: {exc}"
        job.errors += 1
    finally:
        job.finishedAt = time.time()
        if job.status not in _TERMINAL:
            job.status = "completed"
        _tasks.pop(job.jobId, None)
        if _owner_active.get(job.ownerSub) == job.jobId:
            _owner_active.pop(job.ownerSub, None)
