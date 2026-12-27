"""Save-all background job tests (mock LinkedIn)."""

from __future__ import annotations

import asyncio
import os

import pytest
from fastapi.testclient import TestClient

os.environ["ENGAGE_AUTH_BYPASS"] = "1"
os.environ["LINKEDIN_MOCK"] = "1"

from composition.app import app  # noqa: E402
from library import jobs as save_all_jobs  # noqa: E402

client = TestClient(app)


@pytest.fixture(autouse=True)
def _reset_jobs():
    save_all_jobs.reset_jobs()
    yield
    save_all_jobs.reset_jobs()


@pytest.mark.asyncio
async def test_save_all_job_completes_and_skips():
    job = await save_all_jobs.start_save_all("user-a", "software", max_pages=2, max_results=25)
    task = save_all_jobs._tasks.get(job.jobId)  # noqa: SLF001
    assert task is not None
    await task
    done = await save_all_jobs.get_job_async(job.jobId)
    assert done is not None
    assert done.status == "completed"
    assert done.saved >= 1
    assert done.pagesDone >= 1

    # Second run should skip already-saved
    job2 = await save_all_jobs.start_save_all("user-a", "software", max_pages=1, max_results=25)
    task2 = save_all_jobs._tasks.get(job2.jobId)  # noqa: SLF001
    await task2
    done2 = await save_all_jobs.get_job_async(job2.jobId)
    assert done2 is not None
    assert done2.status == "completed"
    assert done2.skipped >= 1


@pytest.mark.asyncio
async def test_save_all_cancel():
    job = await save_all_jobs.start_save_all("user-b", "engineer", max_pages=10, max_results=25)
    await save_all_jobs.request_cancel(job.jobId, "user-b")
    task = save_all_jobs._tasks.get(job.jobId)  # noqa: SLF001
    if task:
        await task
    done = await save_all_jobs.get_job_async(job.jobId)
    assert done is not None
    assert done.status in {"cancelled", "completed"}


def test_save_all_http_endpoints():
    import time

    resp = client.post(
        "/v1/library/save-all",
        json={"q": "software", "maxPages": 1, "maxResults": 25},
    )
    assert resp.status_code == 200
    data = resp.json()
    job_id = data["jobId"]
    assert data["status"] in {"queued", "running", "completed"}

    body = data
    for _ in range(40):
        st = client.get(f"/v1/library/save-all/{job_id}")
        assert st.status_code == 200
        body = st.json()
        if body["status"] in {"completed", "cancelled", "failed", "paused_quota"}:
            break
        time.sleep(0.05)
    else:
        pytest.fail("save-all did not finish")

    assert body["saved"] + body["skipped"] >= 1
    active = client.get("/v1/library/save-all-active")
    assert active.status_code == 200
    job = active.json().get("job")
    assert job is None or job["status"] in {"queued", "running"}
