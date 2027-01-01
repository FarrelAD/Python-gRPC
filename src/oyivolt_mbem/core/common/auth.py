"""Authentication, password hashing, HS256 JWT, and RBAC helpers for Place 1 and Place 2."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import Depends, Header, HTTPException
from pydantic import BaseModel, Field

UserRole = Literal["admin", "company_manager", "building_manager", "operator"]
SiteType = Literal["place1", "place2"]


class AuthenticatedUser(BaseModel):
    """Authenticated user identity and role claims."""

    username: str
    role: UserRole
    allowed_buildings: list[str] = Field(default_factory=lambda: ["*"])


class UserRecord(AuthenticatedUser):
    """Stored user record including scrypt password hash."""

    password_hash: str
    is_active: bool = True


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + padding).encode("ascii"))


def hash_password(password: str) -> str:
    """Hash a password using stdlib scrypt with a random 16-byte salt."""
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
    return f"scrypt${_b64url_encode(salt)}${_b64url_encode(dk)}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored scrypt hash."""
    parts = stored_hash.split("$")
    if len(parts) != 3 or parts[0] != "scrypt":
        return False
    try:
        salt = _b64url_decode(parts[1])
        expected_dk = _b64url_decode(parts[2])
    except Exception:
        return False
    actual_dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
    return hmac.compare_digest(actual_dk, expected_dk)


def create_access_token(
    user: AuthenticatedUser,
    secret: str,
    *,
    expires_in_s: int = 3600,
) -> str:
    """Create a signed HS256 JWT for the given user."""
    now = int(time.time())
    header = _b64url_encode(
        json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode()
    )
    payload = _b64url_encode(
        json.dumps(
            {
                "sub": user.username,
                "role": user.role,
                "buildings": user.allowed_buildings,
                "iat": now,
                "exp": now + expires_in_s,
            },
            separators=(",", ":"),
        ).encode()
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_encode(sig)}"


def decode_access_token(token: str, secret: str) -> AuthenticatedUser | None:
    """Verify an HS256 JWT and return its AuthenticatedUser, or None if invalid/expired."""
    parts = token.split(".")
    if len(parts) != 3:
        return None
    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(
        secret.encode("utf-8"), signing_input, hashlib.sha256
    ).digest()
    try:
        actual_sig = _b64url_decode(sig_b64)
    except Exception:
        return None
    if not hmac.compare_digest(actual_sig, expected_sig):
        return None

    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        exp = int(payload["exp"])
        if exp < int(time.time()):
            return None
        return AuthenticatedUser(
            username=str(payload["sub"]),
            role=payload["role"],
            allowed_buildings=[str(b) for b in payload.get("buildings", ["*"])],
        )
    except Exception:
        return None


def can_access_site(
    user: AuthenticatedUser,
    *,
    site: SiteType,
    building_id: str | None = None,
) -> bool:
    """Enforce Place 1 vs Place 2 site and building perimeter rules."""
    if site == "place2":
        return user.role in ("admin", "company_manager")

    # Place 1 (local site)
    if user.role in ("admin", "company_manager"):
        return True
    if "*" in user.allowed_buildings:
        return True
    if building_id is None:
        return False
    return building_id in user.allowed_buildings


def make_api_auth_dependency(
    expected_token: str | None = None,
    *,
    jwt_secret: str | None = None,
    site: SiteType = "place2",
    building_id: str | None = None,
    auth_required: bool = False,
) -> Callable[[str | None, str | None], AuthenticatedUser]:
    """Create a FastAPI dependency enforcing JWT or static Bearer/X-API-Key auth."""

    def _verify(
        authorization: Annotated[str | None, Header()] = None,
        x_api_key: Annotated[str | None, Header()] = None,
    ) -> AuthenticatedUser:
        auth_active = auth_required or bool(expected_token) or bool(jwt_secret)
        if not auth_active:
            return AuthenticatedUser(
                username="anonymous",
                role="admin",
                allowed_buildings=["*"],
            )

        candidate: str | None = None
        if authorization and authorization.lower().startswith("bearer "):
            candidate = authorization[7:].strip()
        elif x_api_key:
            candidate = x_api_key.strip()

        if not candidate:
            raise HTTPException(
                status_code=401,
                detail="Invalid or missing API authentication token",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if jwt_secret:
            user = decode_access_token(candidate, jwt_secret)
            if user is not None:
                if not can_access_site(user, site=site, building_id=building_id):
                    raise HTTPException(
                        status_code=403,
                        detail=f"Role '{user.role}' is not permitted on this site",
                    )
                return user

        if expected_token and hmac.compare_digest(candidate, expected_token):
            return AuthenticatedUser(
                username="api-token",
                role="admin",
                allowed_buildings=["*"],
            )

        raise HTTPException(
            status_code=401,
            detail="Invalid or expired API authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return _verify


def require_roles(
    auth_dep: Callable[[str | None, str | None], AuthenticatedUser],
    *roles: UserRole,
) -> Callable[..., AuthenticatedUser]:
    """Create a FastAPI dependency requiring one of the specified roles."""

    def _check(
        user: AuthenticatedUser = Depends(auth_dep),  # noqa: B008
    ) -> AuthenticatedUser:
        if user.role not in roles:
            raise HTTPException(
                status_code=403,
                detail=f"Role '{user.role}' lacks permission for this action",
            )
        return user

    return _check
