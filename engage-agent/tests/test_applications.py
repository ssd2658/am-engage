import os

from fastapi.testclient import TestClient

os.environ["ENGAGE_AUTH_BYPASS"] = "1"
os.environ["LINKEDIN_MOCK"] = "1"

from composition.app import app  # noqa: E402

client = TestClient(app)


def test_score_approve_mark_done_flow():
    put = client.put(
        "/profile-config",
        json={
            "resume_text": (
                "Senior software engineer Python FastAPI MongoDB Kafka cloud "
                "backend services Flutter TypeScript"
            )
        },
    )
    assert put.status_code == 200
    assert put.json()["resume_text"]

    profile = client.get("/profile-config")
    assert profile.status_code == 200
    assert "Python" in profile.json()["resume_text"]

    scored = client.post("/applications/score/100000001")
    assert scored.status_code == 200
    app_body = scored.json()
    assert app_body["job_id"] == "100000001"
    assert app_body["fit_score"] > 0
    assert app_body["status"] in {"scored", "needs_review"}
    app_id = app_body["id"]

    by_job = client.get("/applications/by-job/100000001")
    assert by_job.status_code == 200
    assert by_job.json()["id"] == app_id

    approved = client.post(f"/applications/{app_id}/approve")
    assert approved.status_code == 200
    assert approved.json()["status"] == "needs_manual"
    assert approved.json()["failure_reason"] == "linkedin_easy_apply_handoff"

    done = client.post(f"/applications/{app_id}/mark-manual-done")
    assert done.status_code == 200
    assert done.json()["status"] == "submitted"


def test_score_requires_resume():
    resp = client.post("/applications/score/100000002")
    assert resp.status_code == 400
