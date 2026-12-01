"""FastAPI authentication and RBAC dependencies."""

from typing import Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.security import ROLE_SUPER_ADMIN, decode_access_token
from app.database.session import get_db
from app.models.auth import Permission, Role, User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve and validate the authenticated user from the Bearer JWT."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = db.scalar(
        select(User)
        .options(joinedload(User.role).joinedload(Role.permissions))
        .where(User.id == user_id)
    )
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or not found.",
        )
    return user


def get_user_scope(user: User, resource: str, action: str) -> str | None:
    """Return the permission scope ('all', 'team', 'assigned', 'own', etc.) or None if denied."""
    if user.role.name == ROLE_SUPER_ADMIN:
        return "all"
    for perm in user.role.permissions:
        if (perm.resource == "*" or perm.resource == resource) and (
            perm.action == "*" or perm.action == action
        ):
            return perm.scope
    return None


def require_permission(resource: str, action: str) -> Callable:
    """Dependency factory enforcing RBAC resource/action authorization."""

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        scope = get_user_scope(current_user, resource, action)
        if scope is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role.name}' lacks '{action}' permission on '{resource}'.",
            )
        return current_user

    return _checker


def require_roles(*allowed_roles: str) -> Callable:
    """Dependency factory restricting an endpoint to explicit role names."""

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role.name == ROLE_SUPER_ADMIN:
            return current_user
        if current_user.role.name not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role.name}' is not permitted for this operation.",
            )
        return current_user

    return _checker
