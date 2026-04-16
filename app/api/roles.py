from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.deps import require_permission
from app.core.permissions import ROLE_CREATE, ROLE_ASSIGN, ROLE_READ, USER_READ
from app.models.user import User
from app.schemas.role import RoleCreate, RoleOut, AssignRoleRequest, UserPermissionsOut
from app.services import role_service

router = APIRouter(tags=["Roles & Permissions"])


@router.post(
    "/roles/create",
    response_model=RoleOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new role",
)
async def create_role(
    data: RoleCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(ROLE_CREATE)),
):
    role = await role_service.create_role(data, db)
    return RoleOut(
        id=str(role.id),
        name=role.name,
        description=role.description,
        permissions=[p.name for p in role.permissions],
        created_at=role.created_at,
    )


@router.post(
    "/users/assign-role",
    summary="Assign a role to a user",
)
async def assign_role(
    data: AssignRoleRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(ROLE_ASSIGN)),
):
    return await role_service.assign_role(data, db)


@router.get(
    "/users/{user_id}/roles",
    response_model=list[str],
    summary="Get roles assigned to a user",
)
async def get_user_roles(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(USER_READ)),
):
    return await role_service.get_user_roles(user_id, db)


@router.get(
    "/users/{user_id}/permissions",
    response_model=UserPermissionsOut,
    summary="View all permissions for a user",
)
async def get_user_permissions(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(USER_READ)),
):
    return await role_service.get_user_permissions(user_id, db)
