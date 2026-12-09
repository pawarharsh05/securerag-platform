"""JWT issuing and verification shared by every service.

Every service verifies the caller's token itself (defense in depth); the tenant
is always taken from the verified token and never from the request body.
"""
from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass

import jwt
from fastapi import Depends, Header, HTTPException, status

ISSUER = "securerag-gateway"
AUDIENCE = "securerag"
TENANT_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,31}$")
ALGORITHM = "HS256"


@dataclass(frozen=True)
class Claims:
    subject: str
    tenant: str
    scopes: frozenset[str]


def _secret() -> str:
    secret = os.environ.get("JWT_SECRET", "")
    if len(secret) < 32:
        raise RuntimeError("JWT_SECRET must be set and at least 32 characters long")
    return secret


def issue_token(subject: str, tenant: str, scopes: list[str], ttl_seconds: int = 3600) -> str:
    if not TENANT_RE.match(tenant):
        raise ValueError("invalid tenant id")
    now = int(time.time())
    payload = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": subject,
        "tenant": tenant,
        "scopes": sorted(scopes),
        "iat": now,
        "exp": now + ttl_seconds,
    }
    return jwt.encode(payload, _secret(), algorithm=ALGORITHM)


def decode_token(token: str) -> Claims:
    """Verify signature, expiry, issuer and audience; raise ValueError otherwise."""
    try:
        data = jwt.decode(
            token,
            _secret(),
            algorithms=[ALGORITHM],  # never accept the algorithm named in the token header
            audience=AUDIENCE,
            issuer=ISSUER,
            options={"require": ["exp", "iat", "sub"]},
        )
    except jwt.PyJWTError as exc:
        raise ValueError(f"invalid token: {exc}") from exc
    tenant = data.get("tenant", "")
    if not isinstance(tenant, str) or not TENANT_RE.match(tenant):
        raise ValueError("invalid tenant claim")
    return Claims(subject=str(data["sub"]), tenant=tenant, scopes=frozenset(data.get("scopes", [])))


def authenticate(authorization: str | None = Header(default=None)) -> Claims:
    """FastAPI dependency: returns verified claims or raises 401."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")
    try:
        return decode_token(authorization.split(" ", 1)[1].strip())
    except ValueError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or expired token") from None


def require_scope(scope: str):
    """FastAPI dependency factory: authenticated caller must hold `scope`."""

    def _dependency(claims: Claims = Depends(authenticate)) -> Claims:
        if scope not in claims.scopes:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"missing scope: {scope}")
        return claims

    return _dependency
