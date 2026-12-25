"""Security helpers.

Contains everything the platform needs for responsible local operation without
adding third-party dependencies:

* PBKDF2 password hashing with a per-user salt (``hashlib.pbkdf2_hmac``).
* Compact HMAC-signed bearer tokens (signature + expiry).
* Identifier masking for UPI ids / account identifiers.
* An in-memory token-bucket rate limiter exposed as ASGI middleware.

Nothing here ever stores or logs a real PIN / OTP / bank secret.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass, field

from fastapi import Header, HTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from .services.team import ROLE_CATALOG

_PBKDF2_ITERATIONS = 120_000
_HASH_ALGO = "sha256"

# Roles that never need an explicit token for read-only access in the demo.
ROLE_PERMISSIONS: dict[str, list[str]] = {
    role["key"]: list(role["permissions"]) for role in ROLE_CATALOG
}
DEFAULT_ROLE = "analyst"


# --------------------------------------------------------------------------- #
# Password hashing
# --------------------------------------------------------------------------- #
def make_salt() -> str:
    """Return a fresh random hex salt."""
    return os.urandom(16).hex()


def hash_password(password: str, salt: str) -> str:
    """Derive a PBKDF2 hash for ``password`` using the per-user ``salt``."""
    derived = hashlib.pbkdf2_hmac(
        _HASH_ALGO, password.encode("utf-8"), bytes.fromhex(salt), _PBKDF2_ITERATIONS
    )
    return derived.hex()


def verify_password(password: str, salt: str, password_hash: str) -> bool:
    """Constant-time comparison of a candidate password against a stored hash."""
    try:
        candidate = hash_password(password, salt)
    except Exception:  # noqa: BLE001 - malformed salt must never leak
        return False
    return hmac.compare_digest(candidate, password_hash or "")


# --------------------------------------------------------------------------- #
# Signed tokens
# --------------------------------------------------------------------------- #
def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64d(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def create_token(username: str, role: str, ttl_minutes: int, secret: str) -> str:
    """Return a compact signed token encoding subject, role and expiry."""
    payload = {
        "sub": username,
        "role": role,
        "exp": int(time.time()) + max(1, int(ttl_minutes)) * 60,
    }
    body = _b64e(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signature = hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{body}.{signature}"


def decode_token(token: str, secret: str) -> dict | None:
    """Validate and decode a token, returning its payload or ``None``."""
    if not token or "." not in token:
        return None
    body, _, signature = token.rpartition(".")
    expected = hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        payload = json.loads(_b64d(body).decode("utf-8"))
    except Exception:  # noqa: BLE001 - tampered/garbled body
        return None
    if not isinstance(payload, dict) or int(payload.get("exp", 0)) < int(time.time()):
        return None
    return payload


def bearer_token(authorization: str | None) -> str | None:
    """Extract the token from an ``Authorization: Bearer <token>`` header."""
    if not authorization:
        return None
    parts = authorization.split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return authorization.strip() or None


# --------------------------------------------------------------------------- #
# Identifier masking
# --------------------------------------------------------------------------- #
def mask_identifier(value: str | None) -> str | None:
    """Mask a UPI id / account identifier, e.g. ``user123@upi`` -> ``u***3@upi``."""
    if not value:
        return value
    if "@" in value:
        local, _, domain = value.partition("@")
        if len(local) >= 2:
            masked_local = f"{local[0]}***{local[-1]}"
        else:
            masked_local = f"{local}***"
        return f"{masked_local}@{domain}"
    text = str(value)
    if len(text) >= 2:
        return f"{text[0]}***{text[-1]}"
    return f"{text}***"


# --------------------------------------------------------------------------- #
# Rate limiting
# --------------------------------------------------------------------------- #
@dataclass
class _Bucket:
    tokens: float
    last: float = field(default_factory=time.monotonic)


class RateLimiter:
    """In-memory token bucket keyed by an arbitrary string (client IP)."""

    def __init__(self, per_minute: int) -> None:
        self.capacity = max(1, int(per_minute))
        self.refill_per_sec = self.capacity / 60.0
        self._buckets: dict[str, _Bucket] = {}

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        bucket = self._buckets.get(key)
        if bucket is None:
            self._buckets[key] = _Bucket(tokens=self.capacity - 1.0, last=now)
            return True
        elapsed = max(0.0, now - bucket.last)
        bucket.tokens = min(float(self.capacity), bucket.tokens + elapsed * self.refill_per_sec)
        bucket.last = now
        if bucket.tokens >= 1.0:
            bucket.tokens -= 1.0
            return True
        return False


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Reject overwhelming clients with HTTP 429, always skipping health checks."""

    _SKIP_PATHS = {"/api/health"}

    def __init__(self, app, per_minute: int) -> None:
        super().__init__(app)
        self.limiter = RateLimiter(per_minute)

    async def dispatch(self, request: Request, call_next):
        # Never throttle CORS pre-flight or the health probe.
        if request.method == "OPTIONS" or request.url.path in self._SKIP_PATHS:
            return await call_next(request)
        client_ip = request.client.host if request.client else "unknown"
        if not self.limiter.allow(client_ip):
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Try again shortly."},
                headers={"Retry-After": "1"},
            )
        return await call_next(request)


# --------------------------------------------------------------------------- #
# Backend RBAC enforcement
# --------------------------------------------------------------------------- #
# Configuration endpoints and the permission a caller must hold to mutate them.
# Enforcement lives here in the backend -- hiding a button is never enough.
PERMISSION_RULES: tuple[tuple[str, str], ...] = (
    ("/api/rules", "manage_rules"),
    ("/api/threats", "manage_threats"),
    ("/api/team", "manage_team"),
    ("/api/auth/users", "manage_team"),
)

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

# Header carrying the owner's configuration override key.
ADMIN_KEY_HEADER = "x-admin-key"


def _configured_admin_key(request: Request) -> str:
    """Return the configured admin key (empty when the owner has not set one)."""
    settings = getattr(request.app.state, "settings", None)
    return (getattr(settings, "admin_key", "") or "") if settings else ""


def is_admin_request(request: Request) -> bool:
    """True when the request presents the owner's configured admin key."""
    expected = _configured_admin_key(request)
    if not expected:
        return False
    presented = request.headers.get(ADMIN_KEY_HEADER, "")
    return bool(presented) and hmac.compare_digest(presented, expected)


def require_admin(request: Request, x_admin_key: str = Header(default="")) -> None:
    """FastAPI dependency: allow only a caller presenting the owner's admin key.

    Attach to any route that mutates configuration (rules, threat feed,
    team/RBAC) so the restriction is enforced in the *backend*: hiding a button
    is never enough, because the API can always be called directly. When no
    ``ADMIN_KEY`` is configured, every such write is refused.
    """
    expected = _configured_admin_key(request)
    if not expected or not x_admin_key or not hmac.compare_digest(x_admin_key, expected):
        raise HTTPException(status_code=403, detail="Admin access only")


def _required_permission(path: str) -> str | None:
    """Return the permission needed to mutate ``path``, or ``None`` if unmapped."""
    for prefix, permission in PERMISSION_RULES:
        if path.startswith(prefix):
            return permission
    return None


class PermissionMiddleware(BaseHTTPMiddleware):
    """Enforce role permissions for configuration mutations server-side.

    * ``auth_enabled`` on  -> a valid token whose role holds the permission is
      required for every mapped configuration write (401 without one, 403 when
      the role lacks the permission).
    * ``auth_enabled`` off + ``demo_readonly`` on -> mapped writes are rejected
      with 403 so an anonymous visitor can never reconfigure the platform, while
      the simulation / investigation flows keep working.
    """

    async def dispatch(self, request: Request, call_next):
        permission = _required_permission(request.url.path)
        if permission is None or request.method in _SAFE_METHODS:
            return await call_next(request)

        settings = getattr(request.app.state, "settings", None)
        if settings is None:
            return await call_next(request)

        # Owner override: a caller presenting the correct ``X-Admin-Key`` may
        # perform configuration writes even while the public demo is read-only.
        if is_admin_request(request):
            return await call_next(request)

        identity = None
        token = bearer_token(request.headers.get("authorization"))
        if token:
            payload = decode_token(token, settings.jwt_secret)
            if payload is not None:
                identity = {"name": payload.get("sub", ""), "role": payload.get("role", "")}

        if not settings.auth_enabled:
            if settings.demo_readonly:
                return JSONResponse(
                    status_code=403,
                    content={
                        "detail": (
                            "The public demo is read-only. Configuration changes "
                            "(rules, threat feeds, team/RBAC) are disabled."
                        )
                    },
                )
            return await call_next(request)

        if identity is None:
            return JSONResponse(
                status_code=401, content={"detail": "Authentication required"}
            )
        if permission not in ROLE_PERMISSIONS.get(identity.get("role", ""), []):
            return JSONResponse(
                status_code=403,
                content={"detail": f"Role '{identity.get('role')}' lacks '{permission}'"},
            )
        return await call_next(request)
