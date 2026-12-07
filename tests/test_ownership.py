from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Item, UserRole
from tests.test_rbac import _create_user_with_token

async def test_item_ownership_and_admin_override(
    client: AsyncClient,
    db_session: AsyncSession,
):
    owner, owner_headers = await _create_user_with_token(db_session, "owner@example.com")
    _, stranger_headers = await _create_user_with_token(db_session, "stranger@example.com")
    _, admin_headers = await _create_user_with_token(
        db_session, "admin@example.com", role=UserRole.ADMIN
    )

    # Seed an item owned by `owner`
    item = Item(title="Owner's Laptop", owner_id=owner.id)
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)

    # 1. Stranger cannot read or update owner's item (403)
    res_stranger = await client.patch(
        f"/items/{item.id}",
        json={"title": "Hacked"},
        headers=stranger_headers,
    )
    assert res_stranger.status_code == 403

    # 2. Owner can update their own item (200)
    res_owner = await client.patch(
        f"/items/{item.id}",
        json={"title": "Updated Laptop"},
        headers=owner_headers,
    )
    assert res_owner.status_code == 200
    assert res_owner.json()["title"] == "Updated Laptop"

    # 3. Admin can delete any user's item (204)
    res_admin = await client.delete(f"/items/{item.id}", headers=admin_headers)
    assert res_admin.status_code == 204
