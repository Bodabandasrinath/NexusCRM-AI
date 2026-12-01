"""Security utilities: password hashing, JWT tokens, reset tokens, and RBAC permission catalog."""

from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from typing import Any

import bcrypt
import jwt

from app.core.config import get_settings

ROLE_SUPER_ADMIN = "Super Admin"
ROLE_ADMIN = "Admin"
ROLE_SALES_MANAGER = "Sales Manager"
ROLE_SALES_REP = "Sales Representative"
ROLE_SUPPORT_EXEC = "Customer Support Executive"
ROLE_DATA_ANALYST = "Data Analyst"

ALL_ROLES: list[dict[str, str]] = [
    {"name": ROLE_SUPER_ADMIN, "description": "Full unrestricted system, RBAC, ML, and BI access"},
    {"name": ROLE_ADMIN, "description": "Organization administration, CRM management, and analytics"},
    {"name": ROLE_SALES_MANAGER, "description": "Sales team management, leads, deals, and revenue BI"},
    {"name": ROLE_SALES_REP, "description": "Assigned leads, customers, pipeline deals, and activities"},
    {"name": ROLE_SUPPORT_EXEC, "description": "Support tickets, customer feedback, and resolution analytics"},
    {"name": ROLE_DATA_ANALYST, "description": "Full EDA, ML training/evaluation, and BI dashboards"},
]

# Resource -> Action -> Scope matrix per role
ROLE_PERMISSIONS: dict[str, list[tuple[str, str, str]]] = {
    ROLE_SUPER_ADMIN: [
        ("*", "*", "all"),
    ],
    ROLE_ADMIN: [
        ("users", "read", "all"),
        ("users", "write", "all"),
        ("audit_logs", "read", "all"),
        ("customers", "read", "all"),
        ("customers", "write", "all"),
        ("customers", "delete", "all"),
        ("leads", "read", "all"),
        ("leads", "write", "all"),
        ("leads", "delete", "all"),
        ("deals", "read", "all"),
        ("deals", "write", "all"),
        ("deals", "delete", "all"),
        ("activities", "read", "all"),
        ("activities", "write", "all"),
        ("tasks", "read", "all"),
        ("tasks", "write", "all"),
        ("tickets", "read", "all"),
        ("tickets", "write", "all"),
        ("analytics", "read", "all"),
        ("ml", "read", "all"),
        ("ml", "train", "all"),
        ("ai", "read", "all"),
        ("ai", "write", "all"),
    ],
    ROLE_SALES_MANAGER: [
        ("users", "read", "team"),
        ("customers", "read", "all"),
        ("customers", "write", "all"),
        ("leads", "read", "all"),
        ("leads", "write", "all"),
        ("deals", "read", "all"),
        ("deals", "write", "all"),
        ("activities", "read", "all"),
        ("activities", "write", "all"),
        ("tasks", "read", "all"),
        ("tasks", "write", "all"),
        ("tickets", "read", "all"),
        ("analytics", "read", "sales"),
        ("ml", "read", "sales"),
        ("ai", "read", "sales"),
    ],
    ROLE_SALES_REP: [
        ("customers", "read", "assigned"),
        ("customers", "write", "assigned"),
        ("leads", "read", "assigned"),
        ("leads", "write", "assigned"),
        ("deals", "read", "assigned"),
        ("deals", "write", "assigned"),
        ("activities", "read", "own"),
        ("activities", "write", "own"),
        ("tasks", "read", "own"),
        ("tasks", "write", "own"),
        ("tickets", "read", "assigned"),
        ("analytics", "read", "own"),
        ("ml", "read", "assigned"),
        ("ai", "read", "assigned"),
    ],
    ROLE_SUPPORT_EXEC: [
        ("customers", "read", "all"),
        ("tickets", "read", "all"),
        ("tickets", "write", "all"),
        ("activities", "read", "own"),
        ("activities", "write", "own"),
        ("tasks", "read", "own"),
        ("tasks", "write", "own"),
        ("analytics", "read", "support"),
        ("ml", "read", "support"),
        ("ai", "read", "support"),
    ],
    ROLE_DATA_ANALYST: [
        ("customers", "read", "all"),
        ("leads", "read", "all"),
        ("deals", "read", "all"),
        ("activities", "read", "all"),
        ("tickets", "read", "all"),
        ("analytics", "read", "all"),
        ("ml", "read", "all"),
        ("ml", "train", "all"),
        ("ai", "read", "all"),
        ("ai", "write", "all"),
    ],
}


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(subject: str | int, role: str, extra_claims: dict[str, Any] | None = None) -> str:
    """Create a signed short-lived JWT access token."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": str(subject),
        "role": role,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)).timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(subject: str | int, role: str, jti: str) -> str:
    """Create a signed JWT refresh token bound to a session JTI."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(subject),
        "role": role,
        "type": "refresh",
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_REFRESH_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate an access JWT."""
    settings = get_settings()
    payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Invalid token type")
    return payload


def decode_refresh_token(token: str) -> dict[str, Any]:
    """Decode and validate a refresh JWT."""
    settings = get_settings()
    payload = jwt.decode(token, settings.JWT_REFRESH_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    if payload.get("type") != "refresh":
        raise jwt.InvalidTokenError("Invalid token type")
    return payload


def generate_reset_token() -> tuple[str, str]:
    """Return (raw_token, sha256_hex_hash) for password reset flows."""
    raw = secrets.token_urlsafe(32)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return raw, digest


def hash_reset_token(raw_token: str) -> str:
    """Hash a raw password reset token for DB comparison."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
