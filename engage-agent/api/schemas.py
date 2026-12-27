from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class SaveJobIn(BaseModel):
    jobId: str
    job: dict[str, Any] | None = None


class PatchJobIn(BaseModel):
    tags: list[str] | None = None
    notes: str | None = None


class SearchResponse(BaseModel):
    items: list[dict[str, Any]]
    count: int = 0
    nextStart: int | None = None
    start: int = 0
    cached: bool = False


class LibraryListResponse(BaseModel):
    items: list[dict[str, Any]]
    count: int = 0


class ProfileConfigIn(BaseModel):
    resume_text: str | None = None
    resume_structured: dict[str, Any] | None = Field(default=None)


class SaveAllSearchIn(BaseModel):
    q: str
    location: str | None = None
    remote: bool | str | None = None
    datePosted: str | None = None
    easyApply: bool | None = None
    sort: str = "recent"
    maxResults: int | None = Field(default=25, ge=1, le=100)
    maxPages: int | None = Field(default=10, ge=1, le=10)
