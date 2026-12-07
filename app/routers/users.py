
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import User, UserRole
from app.routers.auth import CurrentUser, SuperUser, require_roles
from app.schemas import UserAdminUpdate, UserCreate, UserRead, UserUpdate
from app.security import get_password_hash

router = APIRouter(prefix="/users", tags=["users"])
DbSession = Annotated[AsyncSession, Depends(get_db)]

@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_user(
    request: Request,
    user_in: UserCreate,
    db: DbSession,
) -> UserRead:
    existing = await db.scalar(select(User).where(User.email == user_in.email))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    user = User(
        email=user_in.email,
        hashed_password=get_password_hash(user_in.password),
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    await request.app.state.arq.enqueue_job(
        "send_welcome_email",
        user.id,
        user.email,
    )
    return user

@router.get("/me")
async def read_users_me(current_user: CurrentUser) -> UserRead:
    return current_user


@router.patch("/me")
async def update_user_me(
    user_in: UserUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> UserRead:
    update_data = user_in.model_dump(exclude_unset=True)
    if "password" in update_data:
        current_user.hashed_password = get_password_hash(update_data.pop("password"))

    for field, value in update_data.items():
        setattr(current_user, field, value)

    await db.commit()
    await db.refresh(current_user)
    return current_user


@router.get(
    "/",
    dependencies=[Depends(require_roles(UserRole.MODERATOR, UserRole.ADMIN))],
)
async def list_users(
    db: DbSession,
    skip: int = 0,
    limit: int = 100,
) -> list[UserRead]:
    result = await db.scalars(select(User).offset(skip).limit(limit))
    return list(result.all())


@router.patch("/{user_id}/role")
async def update_user_role(
    user_id: int,
    user_in: UserAdminUpdate,
    db: DbSession,
    _admin: SuperUser,  # Enforces is_superuser=True
) -> UserRead:
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    update_data = user_in.model_dump(exclude_unset=True)
    if "password" in update_data:
        user.hashed_password = get_password_hash(update_data.pop("password"))

    for field, value in update_data.items():
        setattr(user, field, value)

    await db.commit()
    await db.refresh(user)
    return user
