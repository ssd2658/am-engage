from linkedin.client import drop_stale_search_items, parse_relative_age_days
from linkedin.filters import build_guest_params, validate_keywords


def test_validate_keywords_required():
    try:
        validate_keywords("")
        assert False, "expected ValueError"
    except ValueError as exc:
        assert "required" in str(exc).lower()


def test_validate_keywords_ok():
    assert validate_keywords("  python engineer ") == "python engineer"


def test_build_guest_params_remote_and_easy():
    params = build_guest_params(
        keywords="backend",
        location="India",
        remote=True,
        date_posted="past_week",
        easy_apply=True,
        experience_level="mid_senior",
        job_type="full_time",
        start=25,
    )
    assert params["keywords"] == "backend"
    assert params["location"] == "India"
    assert params["f_WT"] == "2"
    assert params["f_TPR"] == "r604800"
    assert params["f_AL"] == "true"
    assert params["f_E"] == "4"
    assert params["f_JT"] == "F"
    assert params["start"] == 25


def test_build_guest_params_past_60_days():
    params = build_guest_params(keywords="ai", date_posted="past_60_days")
    assert params["f_TPR"] == "r5184000"
    params2 = build_guest_params(keywords="ai", date_posted="past_two_months")
    assert params2["f_TPR"] == "r5184000"


def test_parse_relative_age_days():
    assert parse_relative_age_days("2 hours ago") == 2 / 24
    assert parse_relative_age_days("5 days ago") == 5
    assert parse_relative_age_days("3 weeks ago") == 21
    assert parse_relative_age_days("2 months ago") == 60
    assert parse_relative_age_days("just now") == 0.0
    assert parse_relative_age_days("") is None


def test_drop_stale_search_items_over_60_days():
    items = [
        {"id": "1", "posted_relative": "2 days ago", "published_at": "2024-01-01"},
        {"id": "2", "posted_relative": "70 days ago", "published_at": "2024-01-01"},
        {"id": "3", "posted_relative": "3 months ago"},
        {"id": "4", "posted_relative": "", "published_at": ""},
    ]
    kept = drop_stale_search_items(items, max_age_days=60)
    ids = [row["id"] for row in kept]
    assert ids == ["1", "4"]
    assert kept[0]["age_days"] == 2
