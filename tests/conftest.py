from datetime import date

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.main import app
from src.database import Base, get_session
from src.models.cars import CarModel
from src.models.ownership import UserCarOwnership
from src.models.users import UserModel
from src.schemas.users import UserRoleEnum
from src.auth.security import hash_password, create_access_token

# Тестовая БД в памяти — создается заново для каждого теста и не портит рабочую БД
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

engine_test = create_async_engine(TEST_DATABASE_URL, echo=False)
async_session_test = async_sessionmaker(
    engine_test, class_=AsyncSession, expire_on_commit=False
)


# ФИКСТУРЫ
@pytest.fixture(autouse=True)
async def prepare_database():
    """Создает таблицы перед каждым тестом и удаляет после."""
    async with engine_test.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine_test.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture
async def db_session() -> AsyncSession:
    async with async_session_test() as session:
        yield session


@pytest.fixture
async def client(db_session: AsyncSession):
    """Асинхронный HTTP-клиент с подмененной сессией БД."""

    async def override_get_session():
        yield db_session

    app.dependency_overrides[get_session] = override_get_session
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.fixture
def create_test_user(db_session: AsyncSession):
    """Фабрика для быстрого создания пользователей с нужной ролью в БД."""

    async def _create_user(
        email: str,
        role: UserRoleEnum = UserRoleEnum.USER,
        password: str = "secret123",
    ) -> UserModel:
        user = UserModel(
            email=email,
            hashed_password=hash_password(password),
            first_name="Тест",
            last_name="Тестов",
            phone="+79990000000",
            address="Москва, ул. Лесная",
            role=role,
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)
        return user

    return _create_user


@pytest.fixture
def create_test_car(db_session: AsyncSession):
    """Фабрика для создания автомобиля и привязки к основному владельцу."""
    async def _create_car(
        owner: UserModel,
        vin: str = "WAUZZZ4G3CMN10918",
        reg_number: str = "А521РР777",
    ) -> CarModel:
        car = CarModel(
            vin_number=vin,
            reg_number=reg_number,
            brand="Audi",
            model="A6",
            mileage=150000,
            year=2021,
            engine_volume=2.0,
            color="Черный",
        )
        db_session.add(car)
        await db_session.flush()  # Получаем car.id до коммита

        ownership = UserCarOwnership(
            user_id=owner.id,
            car_id=car.id,
            ownership_start=date.today(),
            is_primary=True,
        )
        db_session.add(ownership)
        await db_session.commit()
        await db_session.refresh(car)
        return car

    return _create_car


def get_auth_headers(user: UserModel) -> dict[str, str]:
    """Генерирует заголовок Authorization с валидным access-токеном для пользователя."""
    token = create_access_token(user.id, user.email, user.role.value)
    return {"Authorization": f"Bearer {token}"}
