from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from fastapi import HTTPException, status
from app.models.user import User
from app.models.role import Role
from app.core.security import hash_password, verify_password, create_access_token, create_refresh_token
from app.schemas.auth import UserRegister, UserLogin, Token
import structlog

logger = structlog.get_logger()


async def register_user(data: UserRegister, db: AsyncSession) -> User:
    # Check uniqueness
    result = await db.execute(select(User).where(
        (User.email == data.email) | (User.username == data.username)
    ))
    existing = result.scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email or username already registered",
        )

    user = User(
        email=data.email,
        username=data.username,
        hashed_password=hash_password(data.password),
        full_name=data.full_name,
        company_name=data.company_name,
    )

    # Auto-assign "client" role to new users
    role_result = await db.execute(select(Role).where(Role.name == "client"))
    client_role = role_result.scalar_one_or_none()
    if client_role:
        user.roles = [client_role]

    db.add(user)
    await db.flush()
    await db.refresh(user)
    logger.info("User registered", user_id=str(user.id), username=user.username)
    return user


async def authenticate_user(data: UserLogin, db: AsyncSession) -> Token:
    result = await db.execute(
        select(User)
        .options(selectinload(User.roles).selectinload(Role.permissions))
        .where((User.username == data.username) | (User.email == data.username))
    )
    user = result.scalar_one_or_none()

    if not user or not verify_password(data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account inactive")

    access_token = create_access_token(str(user.id))
    refresh_token = create_refresh_token(str(user.id))
    logger.info("User authenticated", user_id=str(user.id))
    return Token(access_token=access_token, refresh_token=refresh_token)
