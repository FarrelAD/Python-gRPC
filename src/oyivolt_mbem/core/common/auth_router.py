"""Shared authentication endpoints (/api/auth/status, /login, /me) for Place 1 and Place 2."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from slowapi import Limiter  # type: ignore[import-untyped]

from oyivolt_mbem.core.common.auth import (
    AuthenticatedUser,
    SiteType,
    UserRecord,
    can_access_site,
    create_access_token,
    hash_password,
    verify_password,
)
from oyivolt_mbem.core.common.rate_limit import create_limiter
from oyivolt_mbem.core.common.user_store import UserStore


class LoginRequest(BaseModel):
    """Username and password credentials."""

    username: str = Field(min_length=1)
    password: str = Field(min_length=1)


class LoginResponse(BaseModel):
    """Issued JWT access token and user claims."""

    access_token: str
    token_type: str = "bearer"
    expires_in_s: int
    user: AuthenticatedUser


class AuthStatusResponse(BaseModel):
    """Public auth configuration status for frontend login gating."""

    auth_required: bool
    site: SiteType
    building_id: str | None = None


class ChangePasswordRequest(BaseModel):
    """Request body for changing the authenticated user's own password."""

    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=4, max_length=256)


class ChangePasswordResponse(BaseModel):
    """Confirmation payload after a password update."""

    updated: bool = True


def make_auth_router(
    *,
    auth_dep: Callable[[str | None, str | None], AuthenticatedUser],
    site: SiteType,
    building_id: str | None = None,
    limiter: Limiter | None = None,
    auth_rate_limit: str = "15/minute",
) -> APIRouter:
    """Create the shared /api/auth router for Place 1 or Place 2."""
    router = APIRouter(prefix="/api/auth", tags=["Auth"])
    active_limiter = limiter or create_limiter()

    @router.get("/status", response_model=AuthStatusResponse)
    async def auth_status(request: Request) -> AuthStatusResponse:
        jwt_secret: str | None = getattr(request.app.state, "jwt_secret", None)
        api_token: str | None = getattr(request.app.state, "api_auth_token", None)
        return AuthStatusResponse(
            auth_required=bool(jwt_secret or api_token),
            site=site,
            building_id=building_id,
        )

    @router.post("/login", response_model=LoginResponse)
    @active_limiter.limit(auth_rate_limit)
    async def login(request: Request, body: LoginRequest) -> LoginResponse:
        jwt_secret: str | None = getattr(request.app.state, "jwt_secret", None)
        if not jwt_secret:
            raise HTTPException(
                status_code=503,
                detail="JWT user authentication is not configured on this server",
            )

        user_store: UserStore = request.app.state.user_store
        record = await user_store.get_user(body.username.strip())
        if (
            record is None
            or not record.is_active
            or not verify_password(body.password, record.password_hash)
        ):
            raise HTTPException(
                status_code=401,
                detail="Invalid username or password",
            )

        user = AuthenticatedUser(
            username=record.username,
            role=record.role,
            allowed_buildings=record.allowed_buildings,
        )
        if not can_access_site(user, site=site, building_id=building_id):
            raise HTTPException(
                status_code=403,
                detail=f"Account role '{user.role}' is not authorized to access this site",
            )

        ttl_s: int = getattr(request.app.state, "auth_token_ttl_s", 3600)
        token = create_access_token(user, jwt_secret, expires_in_s=ttl_s)
        return LoginResponse(
            access_token=token,
            expires_in_s=ttl_s,
            user=user,
        )

    @router.get("/me", response_model=AuthenticatedUser)
    async def me(
        user: Annotated[AuthenticatedUser, Depends(auth_dep)],
    ) -> AuthenticatedUser:
        return user

    @router.post("/change-password", response_model=ChangePasswordResponse)
    @active_limiter.limit(auth_rate_limit)
    async def change_password(
        request: Request,
        body: ChangePasswordRequest,
        user: Annotated[AuthenticatedUser, Depends(auth_dep)],
    ) -> ChangePasswordResponse:
        if site == "place1":
            raise HTTPException(
                status_code=403,
                detail="Password changes must be performed on the Central portal",
            )

        user_store: UserStore = request.app.state.user_store
        record = await user_store.get_user(user.username)
        if record is None or not record.is_active:
            raise HTTPException(status_code=404, detail="User account not found")
        if not verify_password(body.current_password, record.password_hash):
            raise HTTPException(
                status_code=401,
                detail="Current password is incorrect",
            )

        await user_store.upsert_user(
            UserRecord(
                username=record.username,
                role=record.role,
                allowed_buildings=record.allowed_buildings,
                is_active=record.is_active,
                password_hash=hash_password(body.new_password),
            )
        )
        return ChangePasswordResponse(updated=True)

    return router
