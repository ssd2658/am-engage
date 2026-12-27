"""JWT Bearer auth with dev bypass."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

_bearer = HTTPBearer(auto_error=False)


@dataclass
class AuthUser:
    owner_sub: str
    roles: list[str] = field(default_factory=list)


def _auth_bypass() -> bool:
    return (os.getenv("ENGAGE_AUTH_BYPASS") or "").strip() in {"1", "true", "yes"}


def _decode_token(token: str) -> AuthUser:
    issuer = (os.getenv("JWT_ISSUER") or "").strip()
    audience = (os.getenv("JWT_AUDIENCE") or "").strip()
    options: dict[str, bool] = {"verify_signature": False}
    if issuer:
        options["verify_iss"] = True
    if audience:
        options["verify_aud"] = True
    try:
        payload = jwt.decode(
            token,
            options=options,
            algorithms=["RS256", "HS256"],
            issuer=issuer or None,
            audience=audience or None,
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from exc

    sub = str(payload.get("sub") or "")
    if not sub:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Missing sub")

    roles: list[str] = []
    realm = payload.get("realm_access") or {}
    if isinstance(realm, dict):
        roles.extend(str(r) for r in realm.get("roles") or [])
    resource = payload.get("resource_access") or {}
    if isinstance(resource, dict):
        for client_roles in resource.values():
            if isinstance(client_roles, dict):
                roles.extend(str(r) for r in client_roles.get("roles") or [])

    return AuthUser(owner_sub=sub, roles=roles)


async def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> AuthUser:
    if _auth_bypass():
        return AuthUser(owner_sub="dev-user", roles=["admin"])
    if creds is None or not creds.credentials:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Bearer token required")
    return _decode_token(creds.credentials)
