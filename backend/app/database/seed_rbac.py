"""Idempotent RBAC role and permission seeding."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import ALL_ROLES, ROLE_PERMISSIONS
from app.models.auth import Permission, Role


def seed_roles_and_permissions(db: Session) -> dict[str, Role]:
    """Ensure all 6 system roles and their permission records exist."""
    role_map: dict[str, Role] = {}

    for role_def in ALL_ROLES:
        role = db.scalar(select(Role).where(Role.name == role_def["name"]))
        if role is None:
            role = Role(name=role_def["name"], description=role_def["description"])
            db.add(role)
            db.flush()
        role_map[role.name] = role

        existing_perms = {
            (p.resource, p.action)
            for p in db.scalars(select(Permission).where(Permission.role_id == role.id)).all()
        }
        for resource, action, scope in ROLE_PERMISSIONS.get(role.name, []):
            if (resource, action) not in existing_perms:
                db.add(
                    Permission(
                        role_id=role.id,
                        resource=resource,
                        action=action,
                        scope=scope,
                    )
                )

    db.commit()
    return role_map
