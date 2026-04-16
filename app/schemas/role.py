from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class RoleCreate(BaseModel):
    name: str
    description: Optional[str] = None
    permission_names: list[str] = []


class RoleOut(BaseModel):
    id: str
    name: str
    description: Optional[str]
    permissions: list[str] = []
    created_at: datetime

    model_config = {"from_attributes": True}


class AssignRoleRequest(BaseModel):
    user_id: str
    role_name: str


class UserPermissionsOut(BaseModel):
    user_id: str
    username: str
    roles: list[str]
    permissions: list[str]


class PermissionCreate(BaseModel):
    name: str          # format: "resource:action" e.g. "document:upload"
    description: Optional[str] = None
