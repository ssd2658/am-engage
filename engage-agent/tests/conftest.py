import os

import pytest


@pytest.fixture(autouse=True)
def _engage_test_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LINKEDIN_MOCK", "1")
    monkeypatch.setenv("ENGAGE_AUTH_BYPASS", "1")
    monkeypatch.delenv("MONGO_URI", raising=False)
    from applications.service import reset_applications_store
    from common.profile import reset_profiles
    from library.store import InMemoryStore, reset_store
    from linkedin import quota as quota_mod

    reset_store(InMemoryStore())
    reset_applications_store()
    reset_profiles()
    quota_mod.reset_state()
