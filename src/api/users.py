from typing import Annotated, List

from fastapi import APIRouter, Depends, status

from src.auth.deps import get_current_active_user
from src.models.users import UserModel
from src.schemas.users import (
    UserCreateSchema,
    UserResponseSchema,
    UserWithCarsResponseSchema,
    UserSearchQueryParams,
    UserUpdateSchema,
)
from src.schemas.cars import CarByUserResponseSchema
from src.services.user_service import UserService
from src.api.dependencies import (
    allow_management,
    SessionDep,
)

router = APIRouter(prefix="/users", tags=["Users"])


@router.post(
    "/",
    status_code=status.HTTP_201_CREATED,
    response_model=UserResponseSchema,
    summary="Добавление нового пользователя",
)
async def create_user(data: UserCreateSchema, session: SessionDep):
    service = UserService(session)
    user = await service.create_user(data)
    return user


@router.get(
    "/count",
    status_code=status.HTTP_200_OK,
    response_model=dict[str, int],
    summary="Получить общее количество пользователей в БД",
    dependencies=[Depends(allow_management)],  # Только для админа
)
async def get_count_users(session: SessionDep):
    service = UserService(session)
    count = await service.get_count_users()
    return {"count": count}


@router.get(
    "/search",
    status_code=status.HTTP_200_OK,
    response_model=List[UserResponseSchema],
    summary="Получить список пользователей с фильтрацией",
    dependencies=[Depends(allow_management)],
)
async def search_users(
    session: SessionDep,
    params: UserSearchQueryParams = Depends(),
):
    service = UserService(session)

    users = await service.search_users(
        email=params.email,
        first_name=params.first_name,
        middle_name=params.middle_name,
        last_name=params.last_name,
        phone=params.phone,
        address=params.address,
        limit=params.limit,
        offset=params.offset,
    )
    return users


# Статические пути всегда должны идти до динамических путей с переменными.
@router.get(
    "/{user_id}",
    status_code=status.HTTP_200_OK,
    response_model=UserWithCarsResponseSchema,
    summary="Получить пользователя по ID",
)
async def get_user_by_id_with_cars(
    user_id: str,
    current_user: Annotated[
        UserModel, Depends(get_current_active_user)
    ],  # достает sub из jwt-токена и находит в БД юзера, отправляющего запрос
    session: SessionDep,
):
    service = UserService(session)
    user = await service.get_user_by_id_with_cars(user_id, current_user)
    return user


@router.patch(
    "/{user_id}",
    status_code=status.HTTP_200_OK,
    response_model=UserResponseSchema,
    summary="Обновление данных о пользователе",
)
async def update_user(
    user_id: str,
    data: UserUpdateSchema,
    current_user: Annotated[UserModel, Depends(get_current_active_user)],
    session: SessionDep,
):
    service = UserService(session)
    return await service.update_user(user_id, data, current_user)


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_200_OK,
    response_model=UserResponseSchema,
    summary="Удаление персональных данных о пользователе (id, хеш пароля и привязка к автомобилям сохраняются)",
)
async def soft_delete_user(
    user_id: str,
    current_user: Annotated[UserModel, Depends(get_current_active_user)],
    session: SessionDep,
):
    service = UserService(session)
    user = await service.soft_delete_user(user_id, current_user)
    return user


UserWithCarsResponseSchema.model_rebuild()
