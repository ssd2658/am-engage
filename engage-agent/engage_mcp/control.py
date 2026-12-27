"""FastMCP tools for am-engage — 1:1 with REST where possible."""

# Do NOT use `from __future__ import annotations` — FastMCP introspects annotations.

import json
from typing import Any, Optional

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from applications import service as apps_svc
from common.auth import AuthUser
from common.profile import get_profile
from library import service as library_svc
from linkedin import quota as quota_mod
from linkedin.client import LinkedInParseError, LinkedInThrottleError, get_job, search_jobs
from linkedin.filters import validate_keywords

mcp = FastMCP(
    "am-engage",
    instructions="AM Engage Agent — LinkedIn jobs search, library, and Easy Apply handoff.",
    streamable_http_path="/",
    stateless_http=True,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=False,
    ),
)

_DEV_USER = AuthUser(owner_sub="dev-user", roles=["admin"])


def _user() -> AuthUser:
    import os

    if (os.getenv("ENGAGE_AUTH_BYPASS") or "").strip() in {"1", "true", "yes"}:
        return _DEV_USER
    return _DEV_USER


@mcp.tool(name="engage_health")
def engage_health() -> dict[str, str]:
    return {"status": "ok", "service": "am-engage"}


@mcp.tool(name="quota")
def quota() -> dict[str, Any]:
    return quota_mod.quota_status(_user().owner_sub)


@mcp.tool(name="search_jobs")
async def search_jobs_tool(
    source: str = "linkedin",
    role: str = "",
    remote: Optional[bool] = None,
    limit: int = 20,
    location: str = "",
    datePosted: str = "",
    easyApply: Optional[bool] = None,
    experienceLevel: str = "",
    start: int = 0,
) -> dict[str, Any]:
    user = _user()
    if (source or "linkedin").strip().lower() not in {"linkedin", ""}:
        return {"error": "only source=linkedin supported", "status": 400}
    try:
        keywords = validate_keywords(role)
    except ValueError as exc:
        return {"error": str(exc), "status": 400}

    key = quota_mod.cache_key(
        keywords,
        location=location,
        remote="remote" if remote else "",
        date_posted=datePosted,
        start=start,
        limit=limit,
    )
    cached = quota_mod.get_cached(key)
    if cached is not None:
        quota_mod.record_search(user.owner_sub, from_cache=True)
        return {**cached, "cached": True}

    try:
        quota_mod.check_rate_limit(user.owner_sub)
        quota_mod.ensure_quota_available()
        result = await search_jobs(
            keywords,
            location=location,
            remote=remote,
            date_posted=datePosted,
            easy_apply=easyApply,
            experience_level=experienceLevel,
            start=start,
            limit=limit,
        )
    except quota_mod.RateLimitError as exc:
        return {"error": str(exc), "status": 429}
    except quota_mod.QuotaExceededError as exc:
        return {"error": str(exc), "status": 429, "quotaRemaining": 0}
    except LinkedInThrottleError as exc:
        return {"error": str(exc), "status": 429}
    except LinkedInParseError as exc:
        return {"error": str(exc), "status": 502}
    except TimeoutError as exc:
        return {"error": str(exc), "status": 504}

    quota_mod.record_search(user.owner_sub, from_cache=False)
    quota_mod.set_cached(key, result)
    return result


@mcp.tool(name="get_job")
async def get_job_tool(job_id: str) -> dict[str, Any]:
    try:
        return await get_job(job_id)
    except LookupError as exc:
        return {"error": str(exc), "status": 404}
    except LinkedInThrottleError as exc:
        return {"error": str(exc), "status": 429}
    except LinkedInParseError as exc:
        return {"error": str(exc), "status": 502}


@mcp.tool(name="get_profile")
def get_profile_tool() -> dict[str, Any]:
    return get_profile(_user().owner_sub)


@mcp.tool(name="preview_resume")
def preview_resume(max_chars: int = 4000) -> dict[str, Any]:
    profile = get_profile(_user().owner_sub)
    text = str(profile.get("resume_text") or "").strip()
    if not text:
        return {"error": "No resume_text on profile", "status": 400}
    limit = max(200, min(int(max_chars), 12000))
    return {
        "resume_chars": len(text),
        "truncated": len(text) > limit,
        "preview": text[:limit],
    }


@mcp.tool(name="score_job")
async def score_job_tool(job_id: str) -> dict[str, Any]:
    user = _user()
    profile = get_profile(user.owner_sub)
    resume = str(profile.get("resume_text") or "").strip()
    if not resume:
        return {"error": "resume_text required on profile", "status": 400}
    try:
        job = await get_job(job_id)
    except LookupError as exc:
        return {"error": str(exc), "status": 404}
    except (LinkedInThrottleError, LinkedInParseError) as exc:
        return {"error": str(exc), "status": 502}
    return await apps_svc.score_job(user.owner_sub, job_id, job, resume)


@mcp.tool(name="approve_application")
async def approve_application(application_id: str) -> dict[str, Any]:
    try:
        return await apps_svc.approve(application_id, owner=_user().owner_sub)
    except LookupError as exc:
        return {"error": str(exc), "status": 404}


@mcp.tool(name="mark_manual_done")
async def mark_manual_done(application_id: str) -> dict[str, Any]:
    try:
        return await apps_svc.mark_manual_done(application_id, owner=_user().owner_sub)
    except LookupError as exc:
        return {"error": str(exc), "status": 404}


@mcp.tool(name="apply_with_resume")
async def apply_with_resume(job_id: str) -> dict[str, Any]:
    user = _user()
    profile = get_profile(user.owner_sub)
    resume = str(profile.get("resume_text") or "").strip()
    if not resume:
        return {"error": "Upload a resume on Profile first (resume_text empty).", "status": 400}
    try:
        job = await get_job(job_id)
    except LookupError as exc:
        return {"error": str(exc), "status": 404}
    except (LinkedInThrottleError, LinkedInParseError) as exc:
        return {"error": str(exc), "status": 502}
    app = await apps_svc.apply_with_resume(user.owner_sub, job_id, job, resume)
    return {
        "step": "handoff" if app.get("status") == "needs_manual" else app.get("status"),
        "application": app,
        "apply_url": job.get("apply_url"),
        "fit_score": app.get("fit_score"),
        "status": app.get("status"),
        "next": "Open apply_url in browser, then mark_manual_done",
    }


@mcp.tool(name="library_list")
async def library_list() -> dict[str, Any]:
    items = await library_svc.list_library(_user().owner_sub)
    return {"items": items, "count": len(items)}


@mcp.tool(name="library_save")
async def library_save(jobId: str, job_json: Optional[str] = None) -> dict[str, Any]:
    snapshot = None
    if job_json:
        snapshot = json.loads(job_json) if isinstance(job_json, str) else job_json
    try:
        return await library_svc.save_job(_user().owner_sub, jobId, job_snapshot=snapshot)
    except LookupError as exc:
        return {"error": str(exc), "status": 404}
    except (LinkedInThrottleError, LinkedInParseError) as exc:
        return {"error": str(exc), "status": 502}


@mcp.tool(name="library_export")
async def library_export(format: str = "json") -> dict[str, Any]:
    fmt = (format or "json").lower().strip()
    if fmt not in {"csv", "json"}:
        return {"error": "format must be csv or json", "status": 400}
    items = await library_svc.list_library(_user().owner_sub)
    if fmt == "csv":
        return {"format": "csv", "content": library_svc.export_library_csv(items), "count": len(items)}
    return {
        "format": "json",
        "content": library_svc.export_library_json(items),
        "count": len(items),
    }


def mount_mcp(app: Any) -> None:
    """Expose MCP at /mcp without slash redirect."""
    import logging

    from starlette.routing import BaseRoute, Match, NoMatchFound, get_route_path
    from starlette.types import ASGIApp, Receive, Scope, Send

    log = logging.getLogger("engage.mcp")

    class _McpRoute(BaseRoute):
        def __init__(self, asgi: ASGIApp, *, name: str) -> None:
            self.app = asgi
            self.name = name

        def matches(self, scope: Scope) -> tuple[Match, dict[str, Any]]:
            if scope["type"] not in ("http", "websocket"):
                return Match.NONE, {}
            path = get_route_path(scope)
            if path == "/mcp" or path.startswith("/mcp/"):
                return Match.FULL, {"endpoint": self.app}
            return Match.NONE, {}

        async def handle(self, scope: Scope, receive: Receive, send: Send) -> None:
            scope = dict(scope)
            path = get_route_path(scope)
            rest = path[len("/mcp") :] or "/"
            if not rest.startswith("/"):
                rest = "/" + rest
            scope["path"] = rest
            scope["root_path"] = ""
            if "raw_path" in scope:
                scope["raw_path"] = rest.encode("utf-8")
            await self.app(scope, receive, send)

        def url_path_for(self, name: str, /, **path_params: Any) -> Any:
            raise NoMatchFound(name, path_params)

    def _attach(mcp_app: ASGIApp, name: str) -> None:
        app.router.routes.insert(0, _McpRoute(mcp_app, name=name))

    try:
        mcp_app = mcp.streamable_http_app()
        _attach(mcp_app, "engage_mcp")
        log.info("MCP mounted at /mcp")
    except Exception as exc:
        log.exception("MCP mount failed: %s", exc)
