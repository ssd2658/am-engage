"""Library business logic — save, patch, export jobs."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from library.store import LibraryStore, get_store

EXPORT_FIELDS = (
    "id",
    "title",
    "company",
    "company_logo",
    "location",
    "remote",
    "source",
    "published_at",
    "posted_relative",
    "apply_url",
    "easy_apply",
    "description",
    "experience_level",
    "job_type",
    "tags",
    "notes",
    "savedAt",
)


def _saved_from_job(
    job: dict[str, Any],
    *,
    owner_sub: str,
    existing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    job_id = str(job.get("id") or job.get("jobId") or "")
    logo = (
        job.get("company_logo")
        or job.get("companyLogo")
        or (existing or {}).get("company_logo")
        or ""
    )
    doc: dict[str, Any] = {
        "jobId": job_id,
        "id": job_id,
        "title": job.get("title") or "",
        "company": job.get("company") or "",
        "company_logo": str(logo or ""),
        "location": job.get("location") or "",
        "remote": bool(job.get("remote")),
        "source": job.get("source") or "linkedin",
        "published_at": job.get("published_at") or "",
        "posted_relative": job.get("posted_relative")
        or (existing or {}).get("posted_relative")
        or "",
        "apply_url": job.get("apply_url") or job.get("linkedin_url") or "",
        "linkedin_url": job.get("linkedin_url") or job.get("apply_url") or "",
        "easy_apply": bool(job.get("easy_apply")),
        "description": job.get("description") or "",
        "descriptionHtml": job.get("descriptionHtml") or "",
        "experience_level": job.get("experience_level") or "",
        "job_type": job.get("job_type") or "",
        "tags": (existing or {}).get("tags") or [],
        "notes": (existing or {}).get("notes") or "",
        "ownerSub": owner_sub,
    }
    age = job.get("age_days")
    if age is not None:
        try:
            doc["age_days"] = float(age)
        except (TypeError, ValueError):
            pass
    if existing:
        doc["savedAt"] = existing.get("savedAt")
        if existing.get("_id"):
            doc["_id"] = existing["_id"]
    return doc


def _export_row(item: dict[str, Any]) -> dict[str, Any]:
    tags = item.get("tags") or []
    return {
        "id": item.get("id") or item.get("jobId") or "",
        "title": item.get("title") or "",
        "company": item.get("company") or "",
        "company_logo": item.get("company_logo") or "",
        "location": item.get("location") or "",
        "remote": item.get("remote", False),
        "source": item.get("source") or "",
        "published_at": item.get("published_at") or "",
        "posted_relative": item.get("posted_relative") or "",
        "apply_url": item.get("apply_url") or "",
        "easy_apply": item.get("easy_apply", False),
        "description": item.get("description") or "",
        "experience_level": item.get("experience_level") or "",
        "job_type": item.get("job_type") or "",
        "tags": ",".join(str(t) for t in tags),
        "notes": item.get("notes") or "",
        "savedAt": item.get("savedAt") or "",
    }


def export_library_csv(items: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(EXPORT_FIELDS), extrasaction="ignore")
    writer.writeheader()
    for item in items:
        writer.writerow(_export_row(item))
    return buf.getvalue()


def export_library_json(items: list[dict[str, Any]]) -> str:
    rows = [_export_row(item) for item in items]
    return json.dumps({"items": rows, "count": len(rows)}, default=str, indent=2)


async def save_job(
    owner_sub: str,
    job_id: str,
    store: LibraryStore | None = None,
    *,
    job_snapshot: dict[str, Any] | None = None,
) -> dict[str, Any]:
    from linkedin.client import get_job

    st = store or get_store()
    job: dict[str, Any] | None = None
    if job_snapshot and (job_snapshot.get("id") or job_snapshot.get("jobId")):
        job = dict(job_snapshot)
        job.setdefault("id", job_id)
        job.setdefault("jobId", job_id)
    else:
        job = await get_job(job_id)
    if not job:
        raise LookupError("Job not found")

    needs_enrich = not (
        str(job.get("description") or "").strip()
        and str(job.get("experience_level") or "").strip()
        and str(job.get("job_type") or "").strip()
    )
    if needs_enrich:
        try:
            detail = await get_job(job_id)
        except Exception:  # noqa: BLE001 — keep snapshot if detail fails
            detail = None
        if detail:
            for key in (
                "description",
                "descriptionHtml",
                "experience_level",
                "job_type",
                "location",
                "company",
                "title",
                "company_logo",
                "easy_apply",
                "remote",
                "apply_url",
                "linkedin_url",
                "published_at",
            ):
                incoming = detail.get(key)
                if incoming is None or incoming == "":
                    continue
                current = job.get(key)
                # Prefer detail for empty enrichment fields; keep non-empty snapshot logo/title
                if key in {"description", "descriptionHtml", "experience_level", "job_type"}:
                    if not str(current or "").strip():
                        job[key] = incoming
                elif key == "location" and (
                    not str(current or "").strip()
                    or "actively hiring" in str(current).lower()
                    or "early applicant" in str(current).lower()
                ):
                    job[key] = incoming
                elif not str(current or "").strip():
                    job[key] = incoming

    existing = await st.get(owner_sub, job_id)
    doc = _saved_from_job(job, owner_sub=owner_sub, existing=existing)
    return await st.upsert(doc)


async def list_library(owner_sub: str, store: LibraryStore | None = None) -> list[dict[str, Any]]:
    st = store or get_store()
    return await st.list(owner_sub)


async def get_saved(owner_sub: str, job_id: str, store: LibraryStore | None = None) -> dict[str, Any] | None:
    st = store or get_store()
    return await st.get(owner_sub, job_id)


async def patch_saved(
    owner_sub: str,
    job_id: str,
    *,
    tags: list[str] | None = None,
    notes: str | None = None,
    store: LibraryStore | None = None,
) -> dict[str, Any] | None:
    st = store or get_store()
    row = await st.get(owner_sub, job_id)
    if not row:
        return None
    patch: dict[str, Any] = {}
    if tags is not None:
        patch["tags"] = tags
    if notes is not None:
        patch["notes"] = notes
    if not patch:
        return row
    return await st.patch(owner_sub, job_id, patch)


async def delete_saved(owner_sub: str, job_id: str, store: LibraryStore | None = None) -> bool:
    st = store or get_store()
    return await st.delete(owner_sub, job_id)
