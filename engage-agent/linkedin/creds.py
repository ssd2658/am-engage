"""Load LinkedIn credentials from process env, .env, and ~/.asrax."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any


def _parse_env_file(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return {}
    out: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and v:
            out[k] = v
    return out


def load_asrax_creds() -> None:
    """Merge ~/.asrax credentials into os.environ without overwriting set vars."""
    home = Path(os.environ.get("ASRAX_HOME") or (Path.home() / ".asrax"))
    merged: dict[str, str] = {}
    merged.update(_parse_env_file(home / "credentials.vault.env"))
    merged.update(_parse_env_file(home / "credentials.env"))
    creds_d = home / "credentials.d"
    if creds_d.is_dir():
        for p in sorted(creds_d.glob("*.env")):
            merged.update(_parse_env_file(p))
    for k, v in merged.items():
        existing = os.environ.get(k)
        if existing is not None and str(existing).strip() != "":
            continue
        os.environ[k] = v


def active_profile() -> str:
    return (os.getenv("LINKEDIN_ACTIVE_PROFILE") or "personal").strip().lower() or "personal"


def access_token() -> str:
    profile = active_profile()
    if profile == "company":
        tok = (os.getenv("LINKEDIN_COMPANY_ACCESS_TOKEN") or "").strip()
        if tok:
            return tok
    tok = (os.getenv("LINKEDIN_PERSONAL_ACCESS_TOKEN") or "").strip()
    if tok:
        return tok
    return (os.getenv("LINKEDIN_ACCESS_TOKEN") or "").strip()


def token_status() -> dict[str, Any]:
    profile = active_profile()
    tok = access_token()
    return {
        "active_profile": profile,
        "token_set": bool(tok),
        "token_chars": len(tok),
        "personal_set": bool((os.getenv("LINKEDIN_PERSONAL_ACCESS_TOKEN") or "").strip()),
        "company_set": bool((os.getenv("LINKEDIN_COMPANY_ACCESS_TOKEN") or "").strip()),
        "org_urn": (os.getenv("LINKEDIN_COMPANY_ORG_URN") or "").strip() or None,
    }
