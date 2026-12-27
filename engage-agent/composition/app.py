"""FastAPI application for engage-agent."""

from __future__ import annotations

import os
import uuid

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
load_dotenv()

from api.routes import compat, v1  # noqa: E402
from common.logging_setup import bind_request_id, configure_logging, get_logger  # noqa: E402
from engage_mcp.control import mount_mcp  # noqa: E402
from linkedin.creds import load_asrax_creds  # noqa: E402
from library.store import get_store  # noqa: E402

load_asrax_creds()
configure_logging()
log = get_logger("engage.app")

ROOT_PATH = (os.getenv("ROOT_PATH") or "").rstrip("/")
app = FastAPI(
    title="AM Engage Agent",
    version="0.1.0",
    root_path=ROOT_PATH,
)

_cors_origins = [
    "http://localhost:4013",
    "http://127.0.0.1:4013",
]
_extra = (os.getenv("CORS_ORIGINS") or "").split(",")
_cors_origins.extend(o.strip() for o in _extra if o.strip())

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_origin_regex=r"^https?://((localhost|127\.0\.0\.1)(:\d+)?)$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
    rid = request.headers.get("x-request-id") or str(uuid.uuid4())
    bind_request_id(rid)
    response = await call_next(request)
    response.headers["x-request-id"] = rid
    return response


@app.on_event("startup")
async def startup() -> None:
    store = get_store()
    await store.ensure_indexes()
    log.info("engage-agent started", extra={"route": "startup"})


@app.exception_handler(Exception)
async def unhandled_exception(request: Request, exc: Exception) -> JSONResponse:
    rid = request.headers.get("x-request-id") or ""
    log.exception("unhandled", extra={"request_id": rid, "route": request.url.path})
    return JSONResponse(status_code=500, content={"detail": "Internal error", "request_id": rid})


app.include_router(compat)
app.include_router(v1)
mount_mcp(app)
