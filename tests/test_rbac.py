import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User, UserRole
from app.security import create_access_token, get_password_hash


async def _create_user_with_token(
    db: AsyncSession,
    email: str,
    role: UserRole = UserRole.USER,
    is_superuser: bool = False,
) -> tuple[User, dict[str, str]]:
    user = User(
        email=email,
        hashed_password=get_password_hash("password123"),
        role=role,
        is_superuser=is_superuser,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    token = create_access_token(subject=user.id)
    return user, {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize(
    ("role", "is_superuser", "expected_status"),
    [
        (UserRole.USER, False, 403),
        (UserRole.MODERATOR, False, 200),
        (UserRole.ADMIN, False, 200),
        (UserRole.USER, True, 200),  # Superuser bypasses role restriction
    ],
)
async def test_list_users_rbac(
    client: AsyncClient,
    db_session: AsyncSession,
    role: UserRole,
    is_superuser: bool,
    expected_status: int,
):
    _, headers = await _create_user_with_token(
        db_session,
        email=f"{role}_{is_superuser}@example.com",
        role=role,
        is_superuser=is_superuser,
    )
    res = await client.get("/users/", headers=headers)
    assert res.status_code == expected_status


async def test_only_superuser_can_promote_roles(
    client: AsyncClient,
    db_session: AsyncSession,
):
    target_user, _ = await _create_user_with_token(db_session, "target@example.com")
    _, admin_headers = await _create_user_with_token(
        db_session, "admin@example.com", role=UserRole.ADMIN, is_superuser=False
    )
    _, super_headers = await _create_user_with_token(
        db_session, "super@example.com", role=UserRole.USER, is_superuser=True
    )

    # Regular admin without is_superuser is blocked (403)
    forbidden_res = await client.patch(
        f"/users/{target_user.id}/role",
        json={"role": UserRole.MODERATOR},
        headers=admin_headers,
    )
    assert forbidden_res.status_code == 403

    # Superuser succeeds (200)
    ok_res = await client.patch(
        f"/users/{target_user.id}/role",
        json={"role": UserRole.MODERATOR},
        headers=super_headers,
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["role"] == UserRole.MODERATOR
