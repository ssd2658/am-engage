import os

from fastapi.testclient import TestClient

os.environ["ENGAGE_AUTH_BYPASS"] = "1"
os.environ["LINKEDIN_MOCK"] = "1"

from composition.app import app  # noqa: E402
from library.service import EXPORT_FIELDS  # noqa: E402

client = TestClient(app)


def test_library_crud_and_export():
    job = {
        "id": "100000001",
        "title": "Senior Software Engineer",
        "company": "Acme Labs",
        "location": "Bengaluru",
        "remote": True,
        "source": "linkedin",
        "published_at": "2026-03-15T10:00:00Z",
        "apply_url": "https://www.linkedin.com/jobs/view/100000001/",
        "easy_apply": True,
        "description": "Python FastAPI",
        "experience_level": "mid_senior",
        "job_type": "full_time",
    }
    save = client.post("/v1/library", json={"jobId": "100000001", "job": job})
    assert save.status_code == 200
    body = save.json()
    assert body["jobId"] == "100000001"

    listed = client.get("/v1/library")
    assert listed.status_code == 200
    assert listed.json()["count"] >= 1

    patched = client.patch(
        "/v1/library/100000001",
        json={"tags": ["target"], "notes": "follow up"},
    )
    assert patched.status_code == 200
    assert patched.json()["tags"] == ["target"]
    assert patched.json()["notes"] == "follow up"

    got = client.get("/v1/library/100000001")
    assert got.status_code == 200

    csv_resp = client.get("/v1/library/export", params={"format": "csv"})
    assert csv_resp.status_code == 200
    header = csv_resp.text.splitlines()[0]
    for field in EXPORT_FIELDS:
        assert field in header

    json_resp = client.get("/v1/library/export", params={"format": "json"})
    assert json_resp.status_code == 200
    assert "items" in json_resp.json()

    deleted = client.delete("/v1/library/100000001")
    assert deleted.status_code == 204
    assert client.get("/v1/library/100000001").status_code == 404
