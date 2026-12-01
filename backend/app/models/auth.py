"""Identity, RBAC, and audit logging ORM models."""

from datetime import datetime, timezone
from typing import Any, List, Optional

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.types import JSONType, TimestampTZ


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role(Base):
    """System roles for role-based access control."""

    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)

    permissions: Mapped[List["Permission"]] = relationship(
        back_populates="role", cascade="all, delete-orphan"
    )
    users: Mapped[List["User"]] = relationship(back_populates="role")


class Permission(Base):
    """Granular permissions bound to roles."""

    __tablename__ = "permissions"
    __table_args__ = (
        UniqueConstraint("role_id", "resource", "action", name="uq_role_resource_action"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    role_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("roles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    resource: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    scope: Mapped[str] = mapped_column(String(32), default="all", nullable=False)
    created_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)

    role: Mapped["Role"] = relationship(back_populates="permissions")


class User(Base):
    """Authenticated platform users across CRM and BI roles."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    reset_token_hash: Mapped[Optional[str]] = mapped_column(String(128))
    reset_token_expires_at: Mapped[Optional[datetime]] = mapped_column(TimestampTZ)
    refresh_token_jti: Mapped[Optional[str]] = mapped_column(String(128))
    last_login_at: Mapped[Optional[datetime]] = mapped_column(TimestampTZ)
    created_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        TimestampTZ, default=utcnow, onupdate=utcnow, nullable=False
    )

    role: Mapped["Role"] = relationship(back_populates="users")


class AuditLog(Base):
    """Immutable audit trail for authentication, CRM edits, and ML triggers."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_resource", "resource_type", "resource_id"),
        Index("ix_audit_logs_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[Optional[str]] = mapped_column(String(64))
    details_json: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONType)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64))
    user_agent: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow, nullable=False)
