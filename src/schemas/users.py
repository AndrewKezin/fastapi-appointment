from __future__ import annotations

import re
from typing import List, Optional, TYPE_CHECKING
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from enum import Enum

if TYPE_CHECKING:
    from src.schemas.cars import CarByUserResponseSchema


class UserRoleEnum(Enum):
    USER = "user"
    ADMIN = "admin"
    MANAGER = "manager"
    MECHANIC = "mechanic"


class UserBaseSchema(BaseModel):
    email: EmailStr = Field(..., description="Электронная почта")
    first_name: str = Field(..., min_length=2, max_length=50, description="Имя")
    middle_name: Optional[str] = Field(
        None, min_length=2, max_length=50, description="Отчество"
    )
    last_name: str = Field(..., min_length=2, max_length=50, description="Фамилия")
    phone: str = Field(
        ..., min_length=10, max_length=15, description="Номер телефона с префиксом"
    )
    address: str = Field(..., min_length=10, max_length=200, description="Адрес")


class UserCreateSchema(UserBaseSchema):
    password: str = Field(
        ..., min_length=5, max_length=100, description="Пароль минимум 5 символов"
    )

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "email": "test@testmail.com",
                "first_name": "Иван",
                "middle_name": "Иванович",
                "last_name": "Иванов",
                "phone": "9991234567",
                "address": "г.Подольск, ул.Маркса, д.500, кв.500",
                "password": "testpass123",
            }
        },
    }


class UserChangeRoleSchema(UserBaseSchema):
    role: UserRoleEnum = UserRoleEnum.USER


class UserResponseSchema(UserBaseSchema):
    model_config = ConfigDict(from_attributes=True)

    id: str
    is_active: bool
    role: UserRoleEnum
    created_at: datetime
    updated_at: datetime


class UserWithRatingResponseSchema(UserResponseSchema):
    cancelled_count: int
    rating: float


class UserMinResponseSchema(BaseModel):
    id: str
    email: EmailStr
    first_name: str
    last_name: str

    model_config = {
        "from_attributes": True,  # Чтобы схема умела читать объекты SQLAlchemy
    }


class UserWithCarsResponseSchema(UserResponseSchema):
    cars: List["CarByUserResponseSchema"] = None

    model_config = {
        "from_attributes": True  # Чтобы схема умела читать объекты SQLAlchemy
    }


class UserSearchQueryParams(BaseModel):
    email: Optional[str] = Field(
        None, min_length=2, max_length=50, description="Минимум 2 символа из email"
    )
    first_name: Optional[str] = Field(
        None, min_length=2, max_length=50, description="Минимум 2 первых буквы имени"
    )
    middle_name: Optional[str] = Field(
        None, min_length=2, max_length=50, description="Минимум 2 первых буквы отчества"
    )
    last_name: Optional[str] = Field(
        None, min_length=2, max_length=50, description="Минимум 2 первых буквы фамилии"
    )
    phone: Optional[str] = Field(
        None, min_length=3, max_length=15, description="Минимум 3 цифры номера телефона"
    )
    address: Optional[str] = Field(
        None,
        min_length=3,
        max_length=50,
        description="Минимум 3 буквы или цифры адреса",
    )

    # пагинация
    limit: int = Field(
        10, ge=1, le=100, description="Количество записей на страницу (макс. 100)"
    )
    offset: int = Field(
        0, ge=0, description="Количество пропускаемых записей (смещение)"
    )

    @field_validator("email", "first_name", "middle_name", "last_name", "address")
    @classmethod
    def lowercase_search_method(cls, value: Optional[str]) -> Optional[str]:
        return value.capitalize() if value else None

    @field_validator("phone")
    @classmethod
    def clean_phone_number(cls, value: Optional[str]) -> Optional[str]:
        if not value:
            return None
        else:
            return re.sub(r"\D", "", value)


class UserUpdateSchema(BaseModel):
    email: Optional[EmailStr] = Field(None, description="Новый email пользователя")
    password: Optional[str] = Field(
        None, min_length=6, max_length=100, description="Новый пароль"
    )
    first_name: Optional[str] = Field(None, min_length=2, max_length=50)
    middle_name: Optional[str] = Field(None, min_length=2, max_length=50)
    last_name: Optional[str] = Field(None, min_length=2, max_length=50)
    phone: Optional[str] = Field(None, min_length=10, max_length=15)
    address: Optional[str] = Field(None, min_length=5, max_length=200)
    cancelled_count: Optional[int] = Field(None, ge=0, le=100)
    rating: Optional[float] = Field(None, ge=0, le=5.0)
