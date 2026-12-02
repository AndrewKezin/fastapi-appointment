from typing import List
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import check_car_owner_or_manager, check_car_owner_or_staff
from src.models.appointments import AppointmentModel
from src.models.cars import CarModel
from src.models.users import UserModel
from src.repositories.appointment_repo import AppointmentRepository
from src.repositories.car_repo import CarRepository
from src.repositories.user_repo import UserRepository
from src.schemas.appointments import (
    AppointmentCreateSchema,
    AppointmentSearchQueryParams,
    AppointmentUpdateSchema,
    AppointmentStatusEnum,
)
from src.schemas.users import UserRoleEnum

# константы для рейтинга клиентов
MIN_RATING_FOR_BOOKING = 2.0
MAX_CANCELLED_COUNT = 3
CANCEL_RATING_PENALTY = 0.5
COMPLETE_RATING_BONUS = 0.2
MAX_ACTIVE_APPOINTMENTS = 2


class AppointmentService:
    def __init__(self, session: AsyncSession):
        self.repo = AppointmentRepository(session)
        self.car_repo = CarRepository(session)
        self.user_repo = UserRepository(session)

    async def _get_appointment_and_car(
        self, appointment_id: str
    ) -> tuple[CarModel, AppointmentModel]:
        appointment = await self.repo.get_app_by_id(appointment_id)
        if not appointment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Запись не найдена"
            )
        car = await self.car_repo.get_car_by_id_with_owners(appointment.car_id)
        if not car:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Автомобиль не найден"
            )
        return car, appointment

    async def create_appointment(
        self,
        data: AppointmentCreateSchema,
        current_user: UserModel,
    ) -> AppointmentModel:
        # Проверка на существование автомобиля по id
        car = await self.car_repo.get_car_by_id_with_owners(data.car_id)
        if not car:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Автомобиль с id {data.car_id} не найден",
            )

        # Проверка прав: владелец авто, менеджер или админ (выбросит 403 при отказе)
        check_car_owner_or_manager(car, current_user)

        # проверка пользователя на рейтинг и количество отмен записей подряд и активных записей
        if current_user.role == UserRoleEnum.USER:
            if (
                current_user.rating < MIN_RATING_FOR_BOOKING
                or current_user.cancelled_count >= MAX_CANCELLED_COUNT
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Онлайн-запись недоступна из-за частых отмен. Пожалуйста, запишитесь по телефону через менеджера.",
                )

            # проверка количества активных записей
            active_count = await self.repo.count_active_appointments_by_car(data.car_id)
            if active_count >= MAX_ACTIVE_APPOINTMENTS:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Нельзя создать более {MAX_ACTIVE_APPOINTMENTS} активных записей на один автомобиль",
                )

        # время выполнения может изменять только менеджер
        if (
            current_user.role in (UserRoleEnum.USER, UserRoleEnum.MECHANIC)
            and "duration_minutes" in data.model_fields_set
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Предполагаемое время выполнения работ может менять только менеджер",
            )

        app_data = data.model_dump()
        new_appointment = await self.repo.create_appointment(app_data)

        if not new_appointment:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Не удалось создать запись",
            )

        return new_appointment

    async def get_appointments_by_id(
        self, appointment_id: str, current_user: UserModel
    ) -> AppointmentModel:
        car, appointment = await self._get_appointment_and_car(appointment_id)

        check_car_owner_or_staff(car, current_user)
        return appointment

    async def get_appointments(
        self,
        filters: AppointmentSearchQueryParams,
        current_user: UserModel,
    ) -> List[AppointmentModel]:
        # если запрашивает обычный клиент, то ограничиваем выборку его автомобилями
        user_id_filter = None
        if current_user.role == UserRoleEnum.USER:
            user_id_filter = current_user.id

        result = await self.repo.get_app_list(filters, user_id=user_id_filter)

        return result

    async def update_appointment(
        self,
        appointment_id: str,
        data: AppointmentUpdateSchema,
        current_user: UserModel,
    ) -> AppointmentModel:
        car, appointment = await self._get_appointment_and_car(appointment_id)

        # проверка прав доступа
        check_car_owner_or_staff(car, current_user)

        # Нельзя менять отмененную или завершенную запись
        if appointment.status in (
            AppointmentStatusEnum.COMPLETED,
            AppointmentStatusEnum.CANCELLED,
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Нельзя изменить запись в статусе {appointment.status.value}",
            )

        update_data = data.model_dump(exclude_unset=True)
        if not update_data:
            return appointment

        # Запрет изменения статуса записи клиентом
        if current_user.role == UserRoleEnum.USER:
            if "status" in update_data:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Клиент не может изменять статус записи",
                )
            if "duration_minutes" in update_data:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Клиент не может изменить время выполнения работ",
                )
            if (
                "scheduled_at" in update_data
                and appointment.status != AppointmentStatusEnum.PENDING
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Запись уже подтверждена. Для изменения времени записи обратитесь к менеджеру.",
                )

        if current_user.role == UserRoleEnum.MECHANIC:
            if "scheduled_at" in update_data:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Механик не может изменять время записи",
                )
            if update_data.get("status") in (
                AppointmentStatusEnum.CONFIRMED,
                AppointmentStatusEnum.CANCELLED,
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Механик не может подтвердить или отменить запись",
                )
            if "duration_minutes" in update_data:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Механик не может изменить время выполнения работ",
                )

        # находим владельца авто (до коммита, пока car.ownerships в памяти)
        primary_owner_id: str | None = None
        if update_data.get("status") == AppointmentStatusEnum.COMPLETED:
            # находим основного владельца машины, или первого по списку, если основного нет
            primary_owner_link = next(
                (
                    own
                    for own in car.ownerships
                    if own.is_primary and own.ownership_end is None
                ),
                car.ownerships[0] if car.ownerships else None,
            )
            if primary_owner_link:
                primary_owner_id = primary_owner_link.user_id

        updated_app = await self.repo.update_appointment(appointment, update_data)
        if not updated_app:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Не удалось обновить запись",
            )

        # если ремонт закончен, повысить рейтинг клиента и сбросить счетчик отмен записей
        if primary_owner_id:
            owner = await self.user_repo.get_by_id(UserModel, primary_owner_id)
            if owner:
                rating = round(min(5.0, owner.rating + COMPLETE_RATING_BONUS), 2)
                updated_user = await self.user_repo.update_user(
                    owner, {"rating": rating, "cancelled_count": 0}
                )
                if updated_user is None:
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail="Произошла ошибка при обновлении данных пользователя",
                    )

        return updated_app

    async def cancel_appointment(
        self, appointment_id: str, current_user: UserModel
    ) -> AppointmentModel:
        car, appointment = await self._get_appointment_and_car(appointment_id)

        check_car_owner_or_manager(car, current_user)

        if appointment.status == AppointmentStatusEnum.COMPLETED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Нельзя отменить уже выполненный ремонт",
            )

        if (
            current_user.role == UserRoleEnum.USER
            and appointment.status != AppointmentStatusEnum.PENDING
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Запись уже подтверждена. Для отмены обратитесь к менеджеру техцентра",
            )

        # Читаем текущие значения ДО коммита в update_appointment
        old_cancelled_count = current_user.cancelled_count
        old_rating = current_user.rating

        cancelled_app = await self.repo.update_appointment(
            appointment, {"status": AppointmentStatusEnum.CANCELLED}
        )

        # если отмена записи юзером, то понизить ему рейтинг и прибавить счетчик отмен записей
        if cancelled_app and current_user.role == UserRoleEnum.USER:
            new_rating = round(
                max(0.0, old_rating - CANCEL_RATING_PENALTY), 2
            )  # рейтинг не может быть отрицательным
            await self.user_repo.update_user(
                current_user,
                {
                    "cancelled_count": old_cancelled_count + 1,
                    "rating": new_rating,
                },
            )

        return cancelled_app
