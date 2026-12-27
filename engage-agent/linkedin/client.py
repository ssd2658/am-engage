"""LinkedIn guest jobs client — search + detail with mock mode."""

from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

GUEST_SEARCH_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
GUEST_DETAIL_URL = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"
TIMEOUT_SEC = 20.0
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)
MAX_SEARCH_AGE_DAYS = 60

_URN_RE = re.compile(r"urn:li:jobPosting:(\d+)")
_JOB_ID_RE = re.compile(r"/jobs/view/(\d+)")
_RELATIVE_AGE_RE = re.compile(
    r"(?P<n>\d+)\s*(?P<unit>minute|minutes|hour|hours|day|days|week|weeks|month|months)\s*ago",
    re.IGNORECASE,
)


class LinkedInThrottleError(Exception):
    """LinkedIn returned 429 / challenge / empty throttle page."""


class LinkedInParseError(Exception):
    """Failed to parse LinkedIn guest HTML."""


def _use_mock() -> bool:
    return (os.getenv("LINKEDIN_MOCK") or "").strip() in {"1", "true", "yes"}


def _mock_jobs() -> dict[str, dict[str, Any]]:
    return {
        "100000001": {
            "id": "100000001",
            "title": "Senior Software Engineer",
            "company": "Acme Labs",
            "company_logo": "",
            "location": "Bengaluru, Karnataka, India",
            "remote": True,
            "source": "linkedin",
            "published_at": "2026-03-15T10:00:00Z",
            "apply_url": "https://www.linkedin.com/jobs/view/100000001/",
            "linkedin_url": "https://www.linkedin.com/jobs/view/100000001/",
            "easy_apply": True,
            "description": (
                "Build backend services in Python and FastAPI. "
                "Experience with MongoDB, Kafka, and cloud deployments."
            ),
            "descriptionHtml": (
                "<p>Build backend services in <b>Python</b> and FastAPI. "
                "Experience with MongoDB, Kafka, and cloud deployments.</p>"
            ),
            "experience_level": "mid_senior",
            "job_type": "full_time",
        },
        "100000002": {
            "id": "100000002",
            "title": "Frontend Engineer",
            "company": "Orbit Systems",
            "company_logo": "",
            "location": "Remote — India",
            "remote": True,
            "source": "linkedin",
            "published_at": "2026-03-14T08:30:00Z",
            "apply_url": "https://www.linkedin.com/jobs/view/100000002/",
            "linkedin_url": "https://www.linkedin.com/jobs/view/100000002/",
            "easy_apply": False,
            "description": (
                "Ship Flutter and React UIs. Collaborate with design and product. "
                "Strong TypeScript preferred."
            ),
            "descriptionHtml": (
                "<p>Ship Flutter and React UIs. Collaborate with design and product. "
                "Strong TypeScript preferred.</p>"
            ),
            "experience_level": "associate",
            "job_type": "full_time",
        },
    }


def _headers() -> dict[str, str]:
    return {
        "User-Agent": USER_AGENT,
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml",
    }


def _text(el: Any) -> str:
    if el is None:
        return ""
    return " ".join(el.get_text(" ", strip=True).split())


def _extract_job_id(card: Any) -> str:
    urn = card.get("data-entity-urn") or card.get("data-job-id") or ""
    m = _URN_RE.search(str(urn))
    if m:
        return m.group(1)
    link = card.select_one("a.base-card__full-link, a.base-card--link, a[href*='/jobs/view/']")
    href = (link.get("href") if link else "") or ""
    m2 = _JOB_ID_RE.search(href)
    if m2:
        return m2.group(1)
    return ""


def _is_remote(location: str) -> bool:
    loc = (location or "").lower()
    return "remote" in loc or "work from home" in loc or "wfh" in loc


def _company_logo_from(el: Any) -> str:
    """Extract company logo URL from a BeautifulSoup element subtree."""
    if el is None:
        return ""
    img = el.select_one(
        "img.artdeco-entity-image, "
        ".base-search-card__image img, "
        ".search-entity-media img, "
        "img[data-delayed-url], "
        "img.lazy-load, "
        "img"
    )
    if img is None:
        return ""
    for attr in ("data-delayed-url", "data-ghost-url", "src"):
        raw = (img.get(attr) or "").strip()
        if not raw or raw.startswith("data:"):
            continue
        if raw.startswith("//"):
            return f"https:{raw}"
        if raw.startswith("http"):
            return raw
        return urljoin("https://www.linkedin.com", raw)
    return ""


def _clean_location(raw: str) -> str:
    """Strip hiring badges / relative time noise from location text."""
    loc = (raw or "").strip()
    if not loc:
        return ""
    for needle in (
        "actively hiring",
        "be an early applicant",
        "early applicant",
    ):
        idx = loc.lower().find(needle)
        if idx >= 0:
            loc = loc[:idx].strip()
    # Drop trailing " · 4 days ago" / " 3 hours ago" style suffixes
    loc = re.sub(
        r"[\s·,]*\b(\d+\s*(minute|minutes|hour|hours|day|days|week|weeks|month|months)\s*ago)\s*$",
        "",
        loc,
        flags=re.IGNORECASE,
    ).strip(" ·,")
    return loc


def parse_relative_age_days(text: str) -> float | None:
    """Parse LinkedIn relative age like '2 hours ago' into fractional days."""
    raw = (text or "").strip()
    if not raw:
        return None
    lower = raw.lower()
    if lower in {"just now", "today", "now", "moments ago"}:
        return 0.0
    match = _RELATIVE_AGE_RE.search(raw)
    if not match:
        return None
    n = int(match.group("n"))
    unit = match.group("unit").lower()
    if unit.startswith("minute"):
        return n / (60.0 * 24.0)
    if unit.startswith("hour"):
        return n / 24.0
    if unit.startswith("day"):
        return float(n)
    if unit.startswith("week"):
        return float(n * 7)
    if unit.startswith("month"):
        return float(n * 30)
    return None


def _age_from_published_at(published_at: str) -> float | None:
    raw = (published_at or "").strip()
    if not raw:
        return None
    try:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        return max(0.0, (now - dt.astimezone(timezone.utc)).total_seconds() / 86400.0)
    except ValueError:
        return None


def job_age_days(job: dict[str, Any]) -> float | None:
    """Prefer posted_relative over published_at (guest datetime is often stale)."""
    rel = parse_relative_age_days(str(job.get("posted_relative") or ""))
    if rel is not None:
        return rel
    return _age_from_published_at(str(job.get("published_at") or ""))


def drop_stale_search_items(
    items: list[dict[str, Any]],
    *,
    max_age_days: float = MAX_SEARCH_AGE_DAYS,
) -> list[dict[str, Any]]:
    """Drop search hits older than max_age_days; keep unknown-age items."""
    kept: list[dict[str, Any]] = []
    for item in items:
        age = job_age_days(item)
        if age is not None:
            item["age_days"] = age
            if age > max_age_days:
                continue
        kept.append(item)
    return kept


def _parse_search_card(card: Any) -> dict[str, Any] | None:
    job_id = _extract_job_id(card)
    if not job_id:
        return None

    title = _text(card.select_one("h3.base-search-card__title, .base-search-card__title, h3"))
    company = _text(
        card.select_one(
            "h4.base-search-card__subtitle, .base-search-card__subtitle, "
            "a.hidden-nested-link, h4"
        )
    )
    loc_el = card.select_one(
        "span.job-search-card__location, .job-search-card__location"
    )
    location = _clean_location(_text(loc_el) if loc_el is not None else "")
    if not location:
        location = _clean_location(
            _text(card.select_one(".base-search-card__metadata"))
        )
    time_el = card.select_one("time")
    published_at = ""
    posted_relative = ""
    if time_el is not None:
        published_at = (time_el.get("datetime") or "").strip() or _text(time_el)
        posted_relative = _text(time_el)

    link = card.select_one("a.base-card__full-link, a.base-card--link, a[href*='/jobs/view/']")
    href = (link.get("href") if link else "") or ""
    linkedin_url = urljoin("https://www.linkedin.com", href.split("?")[0]) if href else (
        f"https://www.linkedin.com/jobs/view/{job_id}/"
    )

    easy_blob = _text(card).lower()
    easy_apply = "easy apply" in easy_blob
    company_logo = _company_logo_from(card)

    row = {
        "id": job_id,
        "title": title,
        "company": company,
        "company_logo": company_logo,
        "location": location,
        "remote": _is_remote(location),
        "source": "linkedin",
        "published_at": published_at,
        "posted_relative": posted_relative,
        "apply_url": linkedin_url,
        "linkedin_url": linkedin_url,
        "easy_apply": easy_apply,
        "description": "",
        "descriptionHtml": "",
        "experience_level": "",
        "job_type": "",
    }
    age = job_age_days(row)
    if age is not None:
        row["age_days"] = age
    return row


def parse_search_html(html: str) -> list[dict[str, Any]]:
    if not (html or "").strip():
        return []
    try:
        soup = BeautifulSoup(html, "lxml")
    except Exception as exc:  # noqa: BLE001
        raise LinkedInParseError(f"search parse failed: {exc}") from exc

    cards = soup.select(
        "div.base-card[data-entity-urn], li div.base-card, "
        "div.job-search-card, li.jobs-search-results__list-item"
    )
    if not cards:
        cards = soup.select("[data-entity-urn*='jobPosting']")

    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for card in cards:
        try:
            row = _parse_search_card(card)
        except Exception as exc:  # noqa: BLE001
            raise LinkedInParseError(f"card parse failed: {exc}") from exc
        if not row or row["id"] in seen:
            continue
        seen.add(row["id"])
        items.append(row)
    return items


def parse_detail_html(html: str, job_id: str) -> dict[str, Any]:
    if not (html or "").strip():
        raise LinkedInParseError("empty detail html")
    try:
        soup = BeautifulSoup(html, "lxml")
    except Exception as exc:  # noqa: BLE001
        raise LinkedInParseError(f"detail parse failed: {exc}") from exc

    title = _text(
        soup.select_one(
            "h1.top-card-layout__title, h2.top-card-layout__title, "
            ".topcard__title, h1"
        )
    )
    company = _text(
        soup.select_one(
            "a.topcard__org-name-link, .topcard__flavor a, "
            ".top-card-layout__card .topcard__flavor--black-link, "
            "a.topcard__flavor--black-link"
        )
    )
    location = _text(
        soup.select_one(
            ".topcard__flavor--bullet, span.topcard__flavor--bullet, "
            ".top-card-layout__first-subline"
        )
    )

    desc_el = soup.select_one(
        "div.show-more-less-html__markup, "
        "div.description__text, "
        "section.description, "
        ".core-section-container__content"
    )
    description_html = ""
    description = ""
    if desc_el is not None:
        description_html = str(desc_el)
        description = _text(desc_el)

    easy_blob = _text(soup).lower()
    easy_apply = "easy apply" in easy_blob

    criteria: dict[str, str] = {}
    for item in soup.select("li.description__job-criteria-item, .description__job-criteria-item"):
        label = _text(item.select_one(".description__job-criteria-subheader, h3")).lower()
        value = _text(item.select_one(".description__job-criteria-text, span"))
        if "seniority" in label or "experience" in label:
            criteria["experience_level"] = value
        elif "employment" in label or "job type" in label or "type" in label:
            criteria["job_type"] = value

    linkedin_url = f"https://www.linkedin.com/jobs/view/{job_id}/"
    company_logo = _company_logo_from(
        soup.select_one(
            ".top-card-layout__card, .topcard__logo-container, "
            ".top-card-layout__entity-info-container, body"
        )
        or soup
    )
    return {
        "id": str(job_id),
        "title": title,
        "company": company,
        "company_logo": company_logo,
        "location": location,
        "remote": _is_remote(location),
        "source": "linkedin",
        "published_at": "",
        "apply_url": linkedin_url,
        "linkedin_url": linkedin_url,
        "easy_apply": easy_apply,
        "description": description,
        "descriptionHtml": description_html,
        "experience_level": criteria.get("experience_level") or "",
        "job_type": criteria.get("job_type") or "",
    }


async def _fetch(url: str, params: dict[str, Any] | None = None) -> str:
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=TIMEOUT_SEC) as client:
            resp = await client.get(url, params=params, headers=_headers())
    except httpx.TimeoutException as exc:
        raise TimeoutError("LinkedIn request timed out") from exc
    except httpx.HTTPError as exc:
        raise LinkedInThrottleError(f"LinkedIn request failed: {exc}") from exc

    if resp.status_code in {429, 999}:
        raise LinkedInThrottleError(f"LinkedIn throttled ({resp.status_code})")
    if resp.status_code >= 400:
        raise LinkedInThrottleError(f"LinkedIn HTTP {resp.status_code}")

    text = resp.text or ""
    low = text.lower()
    if "authwall" in low or "challenge" in low or "security verification" in low:
        raise LinkedInThrottleError("LinkedIn auth wall / challenge")
    return text


def _mock_search(
    keywords: str,
    *,
    remote: bool | str | None = None,
    limit: int = 20,
    start: int = 0,
    sort: str = "recent",
) -> dict[str, Any]:
    jobs = list(_mock_jobs().values())
    q = (keywords or "").strip().lower()
    if q:
        jobs = [
            j
            for j in jobs
            if q in (j["title"] + " " + j["company"] + " " + j["description"]).lower()
            or q in {"software", "engineer", "frontend", "backend"}
        ]
    if remote is True or (isinstance(remote, str) and remote.strip().lower() == "remote"):
        jobs = [j for j in jobs if j.get("remote")]
    if (sort or "recent").strip().lower() in {"recent", "date", "dd"}:
        jobs = sorted(jobs, key=lambda j: str(j.get("published_at") or ""), reverse=True)
    start = max(0, int(start))
    limit = max(1, min(int(limit), 100))
    page = jobs[start : start + limit]
    next_start = start + limit if start + limit < len(jobs) else None
    return {
        "items": page,
        "count": len(page),
        "nextStart": next_start,
        "start": start,
        "cached": False,
    }


async def search_jobs(
    keywords: str,
    *,
    location: str = "",
    remote: bool | str | None = None,
    date_posted: str = "",
    easy_apply: bool | None = None,
    experience_level: str = "",
    job_type: str = "",
    start: int = 0,
    limit: int = 25,
    sort: str = "recent",
) -> dict[str, Any]:
    """Search LinkedIn guest job listings. Returns {items, count, nextStart, start, cached}."""
    from linkedin.filters import build_guest_params

    if _use_mock():
        return _mock_search(keywords, remote=remote, limit=limit, start=start, sort=sort)

    params = build_guest_params(
        keywords=keywords,
        location=location,
        remote=remote,
        date_posted=date_posted,
        easy_apply=easy_apply,
        experience_level=experience_level,
        job_type=job_type,
        start=start,
        sort=sort,
    )
    html = await _fetch(GUEST_SEARCH_URL, params=params)
    items = drop_stale_search_items(parse_search_html(html))
    limit = max(1, min(int(limit), 100))
    items = items[:limit]
    # Guest HTML often returns ~10 cards even when limit=25; treat a "full"
    # guest page as more available and advance by the requested limit.
    guest_full = 10
    if len(items) >= min(guest_full, limit) or len(items) >= limit:
        next_start = start + limit
    else:
        next_start = None
    return {
        "items": items,
        "count": len(items),
        "nextStart": next_start,
        "start": start,
        "cached": False,
    }


async def get_job(job_id: str) -> dict[str, Any]:
    """Fetch one job posting by id."""
    jid = str(job_id or "").strip()
    if not jid:
        raise LinkedInParseError("job_id required")

    if _use_mock():
        job = _mock_jobs().get(jid)
        if not job:
            raise LookupError(f"Job not found: {jid}")
        return dict(job)

    url = GUEST_DETAIL_URL.format(job_id=jid)
    html = await _fetch(url)
    return parse_detail_html(html, jid)
