from datetime import datetime, timedelta, timezone
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.users import UserModel
from src.schemas.appointments import AppointmentStatusEnum
from src.schemas.users import UserRoleEnum
from tests.conftest import get_auth_headers

from src.services.appointment_service import (
    MAX_ACTIVE_APPOINTMENTS,
    MIN_RATING_FOR_BOOKING,
    COMPLETE_RATING_BONUS,
)


def future_iso_time(days: int = 1) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


@pytest.mark.asyncio
async def test_cancel_appointment_decreases_rating_and_blocks_user(
    client: AsyncClient,
    db_session: AsyncSession,
    create_test_user,
    create_test_car,
):
    user = await create_test_user(email="bad_client@test.com", role=UserRoleEnum.USER)
    car = await create_test_car(owner=user)
    headers = get_auth_headers(user)

    # 1. Пользователь создает и отменяет 3 записи подряд (допустим, лимит отмен = 3)
    for i in range(3):
        create_resp = await client.post(
            "/appointments/",
            json={
                "car_id": car.id,
                "scheduled_at": future_iso_time(days=i + 1),
                "notes": f"Тестовая запись {i + 1}",
            },
            headers=headers,
        )
        assert create_resp.status_code == 201
        app_id = create_resp.json()["id"]

        cancel_resp = await client.post(
            f"/appointments/{app_id}/cancel",
            headers=headers,
        )
        assert cancel_resp.status_code == 200

    # Проверяем, что в БД обновились счетчик отмен и рейтинг
    await db_session.refresh(user)
    assert user.cancelled_count == 3
    assert user.rating < 5.0

    # 2. Попытка создать 4-ю запись самостоятельно -> 403 Forbidden
    blocked_resp = await client.post(
        "/appointments/",
        json={
            "car_id": car.id,
            "scheduled_at": future_iso_time(days=5),
            "notes": "Попытка записаться после блокировки",
        },
        headers=headers,
    )
    assert blocked_resp.status_code == 403


@pytest.mark.asyncio
async def test_manager_can_book_blocked_user_and_complete_restores_rating(
    client: AsyncClient,
    db_session: AsyncSession,
    create_test_user,
    create_test_car,
):
    user = await create_test_user(email="blocked@test.com", role=UserRoleEnum.USER)
    manager = await create_test_user(email="mgr@test.com", role=UserRoleEnum.MANAGER)
    car = await create_test_car(owner=user)

    # Искусственно портим репутацию клиента (имитируем прошлые отмены)
    user.rating = MIN_RATING_FOR_BOOKING - 0.1
    user.cancelled_count = 4
    await db_session.commit()

    # 1. Менеджер записывает заблокированного клиента по телефону -> 201 Created
    create_resp = await client.post(
        "/appointments/",
        json={
            "car_id": car.id,
            "scheduled_at": future_iso_time(days=2),
            "notes": "Запись через менеджера",
        },
        headers=get_auth_headers(manager),
    )
    assert create_resp.status_code == 201
    app_id = create_resp.json()["id"]

    # 2. Менеджер переводит запись в COMPLETED -> рейтинг растет, счетчик отмен сбрасывается
    complete_resp = await client.patch(
        f"/appointments/{app_id}",
        json={"status": AppointmentStatusEnum.COMPLETED.value},
        headers=get_auth_headers(manager),
    )
    assert complete_resp.status_code == 200

    await db_session.refresh(user)
    assert user.cancelled_count == 0
    expected_rating = round(MIN_RATING_FOR_BOOKING - 0.1 + COMPLETE_RATING_BONUS, 2)
    assert user.rating == expected_rating
    


@pytest.mark.asyncio
async def test_manager_cancel_does_not_penalize_user(
    client: AsyncClient,
    db_session: AsyncSession,
    create_test_user,
    create_test_car,
):
    user = await create_test_user(email="good@test.com", role=UserRoleEnum.USER)
    manager = await create_test_user(email="mgr2@test.com", role=UserRoleEnum.MANAGER)
    car = await create_test_car(owner=user)

    create_resp = await client.post(
        "/appointments/",
        json={
            "car_id": car.id,
            "scheduled_at": future_iso_time(days=1),
            "notes": "Запись на ТО",
        },
        headers=get_auth_headers(user),
    )
    app_id = create_resp.json()["id"]

    # Запись отменяет менеджер, а не клиент
    cancel_resp = await client.post(
        f"/appointments/{app_id}/cancel",
        headers=get_auth_headers(manager),
    )
    assert cancel_resp.status_code == 200

    # Рейтинг и счетчик отмен клиента не должны пострадать
    await db_session.refresh(user)
    assert user.cancelled_count == 0
    assert user.rating == 5.0
