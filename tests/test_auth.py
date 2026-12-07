import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import RefreshToken, User

USER_EMAIL = "alice@example.com"
USER_PASSWORD = "strongpassword123"


@pytest.fixture
async def registered_user(client: AsyncClient) -> dict:
    res = await client.post(
        "/users/",
        json={"email": USER_EMAIL, "password": USER_PASSWORD},
    )
    assert res.status_code == 201
    return res.json()


async def test_login_issues_access_token_and_refresh_cookie(
    client: AsyncClient,
    registered_user: dict,
):
    res = await client.post(
        "/auth/token",
        data={"username": USER_EMAIL, "password": USER_PASSWORD},
    )
    assert res.status_code == 200
    body = res.json()
    assert "access_token" in body
    assert body["token_type"] == "bearer"

    # Verify HttpOnly refresh_token cookie was set
    assert "refresh_token" in res.cookies
    set_cookie_header = res.headers.get("set-cookie", "").lower()
    assert "httponly" in set_cookie_header
    assert "path=/auth" in set_cookie_header


async def test_refresh_rotates_token_and_grants_new_access_token(
    client: AsyncClient,
    registered_user: dict,
):
    login_res = await client.post(
        "/auth/token",
        data={"username": USER_EMAIL, "password": USER_PASSWORD},
    )
    first_refresh = login_res.cookies["refresh_token"]

    # Call /auth/refresh (client automatically sends the scoped /auth cookie)
    refresh_res = await client.post("/auth/refresh")
    assert refresh_res.status_code == 200
    assert "access_token" in refresh_res.json()

    second_refresh = refresh_res.cookies.get("refresh_token")
    assert second_refresh is not None
    assert second_refresh != first_refresh


async def test_refresh_token_reuse_revokes_all_user_sessions(
    client: AsyncClient,
    db_session: AsyncSession,
    registered_user: dict,
):
    # 1. Login to get initial refresh token (T1)
    login_res = await client.post(
        "/auth/token",
        data={"username": USER_EMAIL, "password": USER_PASSWORD},
    )
    stolen_t1 = login_res.cookies["refresh_token"]

    # 2. Legitimate user rotates T1 -> T2
    rotate_res = await client.post("/auth/refresh")
    assert rotate_res.status_code == 200

    # 3. Attacker replays already-used T1
    client.cookies.set("refresh_token", stolen_t1, path="/auth")
    replay_res = await client.post("/auth/refresh")
    assert replay_res.status_code == 401
    assert "reuse detected" in replay_res.json()["detail"].lower()

    # 4. Verify ALL refresh tokens for this user are now revoked in DB
    user = await db_session.scalar(select(User).where(User.email == USER_EMAIL))
    tokens = (
        await db_session.scalars(
            select(RefreshToken).where(RefreshToken.user_id == user.id)
        )
    ).all()
    assert len(tokens) == 2
    assert all(token.revoked for token in tokens)


async def test_logout_revokes_token_and_clears_cookie(
    client: AsyncClient,
    registered_user: dict,
):
    await client.post(
        "/auth/token",
        data={"username": USER_EMAIL, "password": USER_PASSWORD},
    )

    logout_res = await client.post("/auth/logout")
    assert logout_res.status_code == 204
    assert "refresh_token" not in client.cookies

    # Subsequent refresh attempt must fail
    refresh_res = await client.post("/auth/refresh")
    assert refresh_res.status_code == 401
