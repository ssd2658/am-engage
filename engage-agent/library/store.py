"""Saved jobs store — Mongo or in-memory."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, Protocol
from uuid import uuid4

try:
    from motor.motor_asyncio import AsyncIOMotorClient
except ImportError:  # pragma: no cover
    AsyncIOMotorClient = None  # type: ignore[misc, assignment]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class LibraryStore(Protocol):
    async def upsert(self, doc: dict[str, Any]) -> dict[str, Any]: ...
    async def get(self, owner_sub: str, job_id: str) -> dict[str, Any] | None: ...
    async def list(self, owner_sub: str) -> list[dict[str, Any]]: ...
    async def existing_ids(self, owner_sub: str, job_ids: list[str]) -> set[str]: ...
    async def patch(self, owner_sub: str, job_id: str, patch: dict[str, Any]) -> dict[str, Any] | None: ...
    async def delete(self, owner_sub: str, job_id: str) -> bool: ...
    async def ensure_indexes(self) -> None: ...


class InMemoryStore:
    def __init__(self) -> None:
        self._rows: dict[tuple[str, str], dict[str, Any]] = {}

    async def ensure_indexes(self) -> None:
        return

    async def upsert(self, doc: dict[str, Any]) -> dict[str, Any]:
        key = (doc["ownerSub"], doc["jobId"])
        existing = self._rows.get(key)
        if existing:
            doc.setdefault("_id", existing.get("_id"))
            doc.setdefault("savedAt", existing.get("savedAt"))
        else:
            doc.setdefault("_id", str(uuid4()))
            doc.setdefault("savedAt", _now_iso())
        self._rows[key] = doc
        return doc

    async def get(self, owner_sub: str, job_id: str) -> dict[str, Any] | None:
        return self._rows.get((owner_sub, job_id))

    async def list(self, owner_sub: str) -> list[dict[str, Any]]:
        rows = [r for (o, _), r in self._rows.items() if o == owner_sub]
        rows.sort(key=lambda r: r.get("savedAt") or "", reverse=True)
        return rows

    async def existing_ids(self, owner_sub: str, job_ids: list[str]) -> set[str]:
        wanted = {jid for jid in job_ids if jid}
        if not wanted:
            return set()
        return {
            jid
            for (o, jid) in self._rows
            if o == owner_sub and jid in wanted
        }

    async def patch(self, owner_sub: str, job_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        row = await self.get(owner_sub, job_id)
        if not row:
            return None
        row.update(patch)
        self._rows[(owner_sub, job_id)] = row
        return row

    async def delete(self, owner_sub: str, job_id: str) -> bool:
        return self._rows.pop((owner_sub, job_id), None) is not None


class MongoStore:
    def __init__(self, uri: str) -> None:
        if AsyncIOMotorClient is None:
            raise RuntimeError("motor not installed")
        self._client = AsyncIOMotorClient(uri)
        db_name = (os.getenv("MONGO_DB") or "am_engage").strip() or "am_engage"
        self._col = self._client[db_name]["saved_jobs"]

    async def ensure_indexes(self) -> None:
        await self._col.create_index([("ownerSub", 1), ("jobId", 1)], unique=True)
        await self._col.create_index([("ownerSub", 1), ("savedAt", -1)])

    async def upsert(self, doc: dict[str, Any]) -> dict[str, Any]:
        key = {"ownerSub": doc["ownerSub"], "jobId": doc["jobId"]}
        existing = await self._col.find_one(key)
        if existing:
            doc.setdefault("_id", str(existing["_id"]))
            doc.setdefault("savedAt", existing.get("savedAt"))
        else:
            doc.setdefault("savedAt", _now_iso())
        await self._col.update_one(key, {"$set": doc}, upsert=True)
        saved = await self._col.find_one(key)
        if saved and "_id" in saved:
            saved["_id"] = str(saved["_id"])
        return saved or doc

    async def get(self, owner_sub: str, job_id: str) -> dict[str, Any] | None:
        row = await self._col.find_one({"ownerSub": owner_sub, "jobId": job_id})
        if row and "_id" in row:
            row["_id"] = str(row["_id"])
        return row

    async def list(self, owner_sub: str) -> list[dict[str, Any]]:
        cursor = self._col.find({"ownerSub": owner_sub}).sort("savedAt", -1)
        rows = []
        async for row in cursor:
            if "_id" in row:
                row["_id"] = str(row["_id"])
            rows.append(row)
        return rows

    async def existing_ids(self, owner_sub: str, job_ids: list[str]) -> set[str]:
        ids = [jid for jid in job_ids if jid]
        if not ids:
            return set()
        cursor = self._col.find(
            {"ownerSub": owner_sub, "jobId": {"$in": ids}},
            {"jobId": 1},
        )
        found: set[str] = set()
        async for row in cursor:
            jid = row.get("jobId")
            if jid:
                found.add(str(jid))
        return found

    async def patch(self, owner_sub: str, job_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        result = await self._col.find_one_and_update(
            {"ownerSub": owner_sub, "jobId": job_id},
            {"$set": patch},
            return_document=True,
        )
        if result and "_id" in result:
            result["_id"] = str(result["_id"])
        return result

    async def delete(self, owner_sub: str, job_id: str) -> bool:
        result = await self._col.delete_one({"ownerSub": owner_sub, "jobId": job_id})
        return result.deleted_count > 0


_store: LibraryStore | None = None


def get_store() -> LibraryStore:
    global _store
    if _store is None:
        uri = (os.getenv("MONGO_URI") or "").strip()
        _store = MongoStore(uri) if uri else InMemoryStore()
    return _store


def reset_store(store: LibraryStore | None = None) -> None:
    global _store
    _store = store
