from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Item, UserRole
from app.routers.auth import CurrentUser
from app.schemas import ItemCreate, ItemRead, ItemUpdate

router = APIRouter(prefix="/items", tags=["items"])
DbSession = Annotated[AsyncSession, Depends(get_db)]

async def get_owned_item(
    item_id: int,
    db: DbSession,
    current_user: CurrentUser,
) -> Item:
    item = await db.get(Item, item_id)
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Item not found",
        )

    is_admin = current_user.is_superuser or current_user.role == UserRole.ADMIN
    if item.owner_id != current_user.id and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this item",
        )
    return item

OwnedItem = Annotated[Item, Depends(get_owned_item)]

@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_item(
    item_in: ItemCreate,
    db: DbSession,
    current_user: CurrentUser,
) -> ItemRead:
    item = Item(**item_in.model_dump(), owner_id=current_user.id)
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item

@router.get("/")
async def list_items(
    db: DbSession,
    current_user: CurrentUser,
    skip: int = 0,
    limit: int = 100,
) -> list[ItemRead]:
    stmt = select(Item)
    # Regular users only see their own items; admins/superusers see all items
    if not (current_user.is_superuser or current_user.role == UserRole.ADMIN):
        stmt = stmt.where(Item.owner_id == current_user.id)

    result = await db.scalars(stmt.offset(skip).limit(limit))
    return list(result.all())

@router.get("/{item_id}")
async def get_item(item: OwnedItem) -> ItemRead:
    return item

@router.patch("/{item_id}")
async def update_item(
    item_in: ItemUpdate,
    item: OwnedItem,
    db: DbSession,
) -> ItemRead:
    for field, value in item_in.model_dump(exclude_unset=True).items():
        setattr(item, field, value)

    await db.commit()
    await db.refresh(item)
    return item

@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item(item: OwnedItem, db: DbSession) -> None:
    await db.delete(item)
    await db.commit()
