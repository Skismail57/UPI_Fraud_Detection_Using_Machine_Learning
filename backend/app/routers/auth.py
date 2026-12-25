"""Authentication endpoints (RBAC login + identity).

Auth is only enforced when ``settings.auth_enabled`` (off by default so the
local demo stays open), but the login endpoints always work and can be verified.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..schemas import AuthUserOut, LoginOut, LoginRequest, MeOut
from ..security import (
    ROLE_PERMISSIONS,
    bearer_token,
    create_token,
    decode_token,
    verify_password,
)

router = APIRouter(tags=["auth"])

# The public demo is unauthenticated. We present a single honest, read-only
# identity -- "Fraud Analyst" -- so the console looks like a real signing-in
# experience without implying a real account exists (the UI shows a "Demo" badge).
_DEFAULT_IDENTITY = {"name": "Fraud Analyst", "role": "analyst"}


def _resolve_identity(request: Request, authorization: str | None) -> dict | None:
    """Decode the bearer token; return the identity payload or ``None``."""
    token = bearer_token(authorization)
    if not token:
        return None
    settings = request.app.state.settings
    payload = decode_token(token, settings.jwt_secret)
    if payload is None:
        return None
    return {"name": payload.get("sub", ""), "role": payload.get("role", "analyst")}


@router.post("/auth/login", response_model=LoginOut)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> LoginOut:
    """Validate credentials and issue a signed token."""
    settings = request.app.state.settings
    user = db.scalar(select(User).where(User.username == payload.username))
    if user is None or not verify_password(payload.password, user.salt, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    ttl = int(settings.token_ttl_minutes)
    token = create_token(user.username, user.role, ttl, settings.jwt_secret)
    return LoginOut(token=token, role=user.role, name=user.name, expires_in=ttl * 60)


@router.get("/auth/me", response_model=MeOut)
def me(
    request: Request,
    authorization: str | None = Header(default=None),
) -> MeOut:
    """Return the caller's identity and permissions."""
    identity = _resolve_identity(request, authorization)
    settings = request.app.state.settings
    if identity is None:
        if settings.auth_enabled:
            raise HTTPException(status_code=401, detail="Authentication required")
        identity = dict(_DEFAULT_IDENTITY)
    role = identity.get("role", "analyst")
    return MeOut(
        name=identity.get("name", ""),
        role=role,
        permissions=ROLE_PERMISSIONS.get(role, []),
    )


def require_auth(request: Request, authorization: str | None = Header(default=None)) -> dict | None:
    """Dependency: enforce a valid token only when auth is enabled."""
    if not request.app.state.settings.auth_enabled:
        return None
    identity = _resolve_identity(request, authorization)
    if identity is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    return identity


@router.get("/auth/users", response_model=list[AuthUserOut])
def list_users(
    db: Session = Depends(get_db),
    _: dict | None = Depends(require_auth),
) -> list[AuthUserOut]:
    """List the platform logins (requires auth when AUTH_ENABLED is on)."""
    users = list(db.scalars(select(User).order_by(User.role, User.username)).all())
    return [
        AuthUserOut(
            id=user.id,
            username=user.username,
            name=user.name,
            email=user.email,
            role=user.role,
            status=user.status,
        )
        for user in users
    ]
