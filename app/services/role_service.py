from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from fastapi import HTTPException, status

from app.models.role import Role, Permission
from app.models.user import User
from app.schemas.role import RoleCreate, RoleOut, AssignRoleRequest, UserPermissionsOut
from app.core.permissions import ROLE_PERMISSIONS
import structlog

logger = structlog.get_logger()


async def create_role(data: RoleCreate, db: AsyncSession) -> Role:
    existing = await db.execute(select(Role).where(Role.name == data.name))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Role '{data.name}' already exists")

    role = Role(name=data.name, description=data.description)

    # Attach permissions
    if data.permission_names:
        perm_result = await db.execute(
            select(Permission).where(Permission.name.in_(data.permission_names))
        )
        permissions = perm_result.scalars().all()
        found_names = {p.name for p in permissions}
        missing = set(data.permission_names) - found_names
        if missing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown permissions: {list(missing)}",
            )
        role.permissions = list(permissions)

    db.add(role)
    await db.flush()
    await db.refresh(role)
    logger.info("Role created", role=data.name)
    return role


async def assign_role(data: AssignRoleRequest, db: AsyncSession) -> dict:
    user_result = await db.execute(
        select(User).options(selectinload(User.roles)).where(User.id == data.user_id)
    )
    user = user_result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    role_result = await db.execute(select(Role).where(Role.name == data.role_name))
    role = role_result.scalar_one_or_none()
    if not role:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Role '{data.role_name}' not found")

    if role in user.roles:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User already has this role")

    user.roles.append(role)
    await db.flush()
    logger.info("Role assigned", user_id=data.user_id, role=data.role_name)
    return {"message": f"Role '{data.role_name}' assigned to user successfully"}


async def get_user_roles(user_id: str, db: AsyncSession) -> list[str]:
    result = await db.execute(
        select(User).options(selectinload(User.roles)).where(User.id == user_id)
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return [r.name for r in user.roles]


async def get_user_permissions(user_id: str, db: AsyncSession) -> UserPermissionsOut:
    result = await db.execute(
        select(User)
        .options(selectinload(User.roles).selectinload(Role.permissions))
        .where(User.id == user_id)
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    return UserPermissionsOut(
        user_id=str(user.id),
        username=user.username,
        roles=[r.name for r in user.roles],
        permissions=sorted(user.permission_names),
    )


async def seed_default_roles(db: AsyncSession) -> None:
    """
    Seeds the four default roles and their permissions on first startup.
    Idempotent — safe to call on every boot.
    """
    all_perm_names = set()
    for perms in ROLE_PERMISSIONS.values():
        all_perm_names.update(perms)

    # Create permissions that don't exist yet
    existing_perms_result = await db.execute(select(Permission))
    existing_perms = {p.name: p for p in existing_perms_result.scalars().all()}

    for perm_name in all_perm_names:
        if perm_name not in existing_perms:
            resource, action = perm_name.split(":", 1)
            p = Permission(name=perm_name, description=f"Can {action} {resource}")
            db.add(p)
            existing_perms[perm_name] = p

    await db.flush()

    # Create / update roles
    for role_name, perm_names in ROLE_PERMISSIONS.items():
        role_result = await db.execute(select(Role).options(selectinload(Role.permissions)).where(Role.name == role_name))
        role = role_result.scalar_one_or_none()
        if not role:
            role = Role(name=role_name, description=f"Default {role_name} role")
            db.add(role)

        role.permissions = [existing_perms[n] for n in perm_names]

    await db.commit()
    logger.info("Default roles seeded")
