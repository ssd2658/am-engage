import os

from fastapi.testclient import TestClient

os.environ["ENGAGE_AUTH_BYPASS"] = "1"
os.environ["LINKEDIN_MOCK"] = "1"

from composition.app import app  # noqa: E402

client = TestClient(app)


def test_empty_keywords_400():
    resp = client.get("/jobs", params={"role": ""})
    assert resp.status_code == 400
    resp2 = client.get("/v1/jobs/search", params={"q": ""})
    assert resp2.status_code == 400


def test_search_mock_returns_jobs():
    resp = client.get("/jobs", params={"role": "software", "limit": 10})
    assert resp.status_code == 200
    jobs = resp.json()
    assert isinstance(jobs, list)
    assert len(jobs) >= 1
    ids = {j["id"] for j in jobs}
    assert "100000001" in ids or "100000002" in ids
    job = jobs[0]
    for key in (
        "id",
        "title",
        "company",
        "location",
        "remote",
        "source",
        "apply_url",
        "linkedin_url",
        "easy_apply",
    ):
        assert key in job
    assert job["source"] == "linkedin"


def test_v1_search_wrapped():
    resp = client.get("/v1/jobs/search", params={"role": "engineer"})
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert "count" in data
    assert "nextStart" in data or data.get("nextStart") is None


def test_get_job_mock():
    resp = client.get("/jobs/100000001")
    assert resp.status_code == 200
    job = resp.json()
    assert job["id"] == "100000001"
    assert job["description"]
    assert "descriptionHtml" in job


def test_quota_endpoint():
    resp = client.get("/v1/quota")
    assert resp.status_code == 200
    data = resp.json()
    assert data["remaining"] <= 200
    assert data["limit"] == 200
