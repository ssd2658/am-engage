import os

from fastapi.testclient import TestClient

os.environ["ENGAGE_AUTH_BYPASS"] = "1"
os.environ["LINKEDIN_MOCK"] = "1"

from composition.app import app  # noqa: E402

client = TestClient(app)


def test_health_no_auth_required():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_auth_bypass_allows_jobs():
    resp = client.get("/jobs", params={"role": "software"})
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


def test_auth_required_without_bypass(monkeypatch):
    monkeypatch.setenv("ENGAGE_AUTH_BYPASS", "0")
    # Re-import dependency path uses env at call time
    resp = client.get("/jobs", params={"role": "software"})
    assert resp.status_code == 401
