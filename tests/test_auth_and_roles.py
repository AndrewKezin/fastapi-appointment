import pytest
from httpx import AsyncClient

from src.schemas.users import UserRoleEnum
from tests.conftest import get_auth_headers


@pytest.mark.asyncio
async def test_login_success_and_me(client: AsyncClient, create_test_user):
    user = await create_test_user(email="client@test.com", password="mypassword")

    # 1. Логинимся через OAuth2 форму
    login_resp = await client.post(
        "/auth/login",
        data={"username": "client@test.com", "password": "mypassword"},
    )
    assert login_resp.status_code == 200
    tokens = login_resp.json()
    assert "access_token" in tokens
    assert "refresh_token" in tokens

    # 2. Запрашиваем свой профиль с полученным токеном
    me_resp = await client.post(
        "/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "client@test.com"


@pytest.mark.asyncio
async def test_login_wrong_password(client: AsyncClient, create_test_user):
    await create_test_user(email="client@test.com", password="mypassword")

    resp = await client.post(
        "/auth/login",
        data={"username": "client@test.com", "password": "wrongpassword"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_search_users_rbac(client: AsyncClient, create_test_user):
    regular_user = await create_test_user(email="user@test.com", role=UserRoleEnum.USER)
    manager = await create_test_user(
        email="manager@test.com", role=UserRoleEnum.MANAGER
    )

    # Обычному пользователю поиск по базе запрещен (403)
    resp_user = await client.get(
        "/users/search", headers=get_auth_headers(regular_user)
    )
    assert resp_user.status_code == 403

    # Менеджеру поиск разрешен (200)
    resp_manager = await client.get("/users/search", headers=get_auth_headers(manager))
    assert resp_manager.status_code == 200


@pytest.mark.asyncio
async def test_manager_cannot_delete_admin(client: AsyncClient, create_test_user):
    admin = await create_test_user(email="admin@test.com", role=UserRoleEnum.ADMIN)
    manager = await create_test_user(
        email="manager@test.com", role=UserRoleEnum.MANAGER
    )

    # Менеджер пытается удалить админа -> 403 Forbidden
    resp = await client.delete(f"/users/{admin.id}", headers=get_auth_headers(manager))
    assert resp.status_code == 403
