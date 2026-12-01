"""Authentication, session management, password reset, and user role administration routes."""

from datetime import datetime, timedelta, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_permission, require_roles
from app.core.config import get_settings
from app.core.security import (
    ROLE_ADMIN,
    ROLE_SALES_REP,
    ROLE_SUPER_ADMIN,
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    generate_reset_token,
    hash_password,
    hash_reset_token,
    verify_password,
)
from app.database.seed_rbac import seed_roles_and_permissions
from app.database.session import get_db
from app.models.auth import AuditLog, Role, User
from app.schemas.auth import (
    AuditLogOut,
    ForgotPasswordRequest,
    RefreshTokenRequest,
    ResetPasswordRequest,
    RoleOut,
    TokenResponse,
    UserLoginRequest,
    UserOut,
    UserRegisterRequest,
    UserRoleUpdateRequest,
)
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/auth", tags=["Authentication & RBAC"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: UserRegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Register a new user account. Self-registration defaults to Sales Representative unless bootstrap."""
    existing = db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    role_map = seed_roles_and_permissions(db)
    total_users = db.query(User).count()

    # First user created on a fresh system becomes Super Admin; subsequent public signups default to Sales Rep.
    if total_users == 0:
        assigned_role = role_map[ROLE_SUPER_ADMIN]
    else:
        requested = payload.role_name or ROLE_SALES_REP
        if requested in {ROLE_SUPER_ADMIN, ROLE_ADMIN}:
            assigned_role = role_map[ROLE_SALES_REP]
        else:
            assigned_role = role_map.get(requested, role_map[ROLE_SALES_REP])

    jti = uuid.uuid4().hex
    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role_id=assigned_role.id,
        is_active=True,
        refresh_token_jti=jti,
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.flush()

    record_audit_log(
        db,
        user_id=user.id,
        action="USER_REGISTER",
        resource_type="user",
        resource_id=user.id,
        details={"email": user.email, "role": assigned_role.name},
        request=request,
    )
    db.commit()
    db.refresh(user)
    user = db.scalar(select(User).options(joinedload(User.role)).where(User.id == user.id))

    settings = get_settings()
    return TokenResponse(
        access_token=create_access_token(user.id, user.role.name),
        refresh_token=create_refresh_token(user.id, user.role.name, jti),
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserOut.model_validate(user),
    )


@router.post("/login", response_model=TokenResponse)
def login(
    payload: UserLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Authenticate with email and password and issue access + refresh JWTs."""
    user = db.scalar(
        select(User).options(joinedload(User.role)).where(User.email == payload.email.lower())
    )
    if user is None or not verify_password(payload.password, user.hashed_password):
        record_audit_log(
            db,
            user_id=user.id if user else None,
            action="USER_LOGIN_FAILED",
            resource_type="user",
            details={"email": payload.email.lower()},
            request=request,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact your administrator.",
        )

    jti = uuid.uuid4().hex
    user.refresh_token_jti = jti
    user.last_login_at = datetime.now(timezone.utc)
    record_audit_log(
        db,
        user_id=user.id,
        action="USER_LOGIN",
        resource_type="user",
        resource_id=user.id,
        request=request,
    )
    db.commit()
    db.refresh(user)

    settings = get_settings()
    return TokenResponse(
        access_token=create_access_token(user.id, user.role.name),
        refresh_token=create_refresh_token(user.id, user.role.name, jti),
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserOut.model_validate(user),
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_session(
    payload: RefreshTokenRequest,
    db: Session = Depends(get_db),
):
    """Rotate refresh token and issue a fresh access token."""
    try:
        claims = decode_refresh_token(payload.refresh_token)
        user_id = int(claims["sub"])
        token_jti = claims["jti"]
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        ) from exc

    user = db.scalar(select(User).options(joinedload(User.role)).where(User.id == user_id))
    if user is None or not user.is_active or user.refresh_token_jti != token_jti:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session has been revoked or is invalid.",
        )

    new_jti = uuid.uuid4().hex
    user.refresh_token_jti = new_jti
    db.commit()
    db.refresh(user)

    settings = get_settings()
    return TokenResponse(
        access_token=create_access_token(user.id, user.role.name),
        refresh_token=create_refresh_token(user.id, user.role.name, new_jti),
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserOut.model_validate(user),
    )


@router.post("/logout")
def logout(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Invalidate the current user's active refresh session."""
    current_user.refresh_token_jti = None
    record_audit_log(
        db,
        user_id=current_user.id,
        action="USER_LOGOUT",
        resource_type="user",
        resource_id=current_user.id,
        request=request,
    )
    db.commit()
    return {"message": "Logged out successfully."}


@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Generate a time-limited password reset token (returned only in non-production environments)."""
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    response: dict[str, str] = {
        "message": "If an account exists for that email, a password reset token has been generated."
    }
    if user is not None and user.is_active:
        raw_token, token_hash = generate_reset_token()
        user.reset_token_hash = token_hash
        user.reset_token_expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
        record_audit_log(
            db,
            user_id=user.id,
            action="PASSWORD_RESET_REQUESTED",
            resource_type="user",
            resource_id=user.id,
            request=request,
        )
        db.commit()
        if get_settings().ENVIRONMENT != "production":
            response["reset_token"] = raw_token
    return response


@router.post("/reset-password")
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Reset user password using a valid unexpired reset token."""
    token_hash = hash_reset_token(payload.token)
    now = datetime.now(timezone.utc)
    user = db.scalar(select(User).where(User.reset_token_hash == token_hash))
    if user is None or user.reset_token_expires_at is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset token.",
        )

    expires_at = user.reset_token_expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset token has expired.",
        )

    user.hashed_password = hash_password(payload.new_password)
    user.reset_token_hash = None
    user.reset_token_expires_at = None
    user.refresh_token_jti = None
    record_audit_log(
        db,
        user_id=user.id,
        action="PASSWORD_RESET_COMPLETED",
        resource_type="user",
        resource_id=user.id,
        request=request,
    )
    db.commit()
    return {"message": "Password reset successfully."}


@router.get("/me", response_model=UserOut)
def read_me(current_user: User = Depends(get_current_user)):
    """Return the authenticated user's profile and role."""
    return UserOut.model_validate(current_user)


@router.get("/roles", response_model=list[RoleOut])
def list_roles(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all configured RBAC roles."""
    roles = db.scalars(select(Role).order_by(Role.id)).all()
    return [RoleOut.model_validate(r) for r in roles]


@router.get("/users", response_model=list[UserOut])
def list_users(
    current_user: User = Depends(require_permission("users", "read")),
    db: Session = Depends(get_db),
):
    """List platform users (for Admins, Super Admins, and Sales Managers)."""
    users = db.scalars(select(User).options(joinedload(User.role)).order_by(User.id)).all()
    return [UserOut.model_validate(u) for u in users]


@router.patch("/users/{user_id}/role", response_model=UserOut)
def update_user_role(
    user_id: int,
    payload: UserRoleUpdateRequest,
    request: Request,
    current_user: User = Depends(require_roles(ROLE_SUPER_ADMIN, ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    """Assign a role or toggle activation status for a user."""
    target = db.scalar(select(User).options(joinedload(User.role)).where(User.id == user_id))
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    if target.role.name == ROLE_SUPER_ADMIN and current_user.role.name != ROLE_SUPER_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only a Super Admin can modify another Super Admin.",
        )
    if payload.role_name == ROLE_SUPER_ADMIN and current_user.role.name != ROLE_SUPER_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only a Super Admin can grant the Super Admin role.",
        )

    new_role = db.scalar(select(Role).where(Role.name == payload.role_name))
    if new_role is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown role name.")

    target.role_id = new_role.id
    if payload.is_active is not None:
        target.is_active = payload.is_active

    record_audit_log(
        db,
        user_id=current_user.id,
        action="USER_ROLE_UPDATED",
        resource_type="user",
        resource_id=target.id,
        details={"new_role": new_role.name, "is_active": target.is_active},
        request=request,
    )
    db.commit()
    db.refresh(target)
    target = db.scalar(select(User).options(joinedload(User.role)).where(User.id == target.id))
    return UserOut.model_validate(target)


@router.get("/audit-logs", response_model=list[AuditLogOut])
def list_audit_logs(
    limit: int = 100,
    current_user: User = Depends(require_permission("audit_logs", "read")),
    db: Session = Depends(get_db),
):
    """Return recent security and operational audit logs."""
    logs = db.scalars(
        select(AuditLog).order_by(AuditLog.created_at.desc()).limit(min(limit, 500))
    ).all()
    return [AuditLogOut.model_validate(log) for log in logs]
