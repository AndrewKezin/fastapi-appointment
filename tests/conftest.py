import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.main import app
from src.database import Base, get_session
from src.models.users import UserModel
from src.schemas.users import UserRoleEnum
from src.auth.security import hash_password, create_access_token

# Тестовая БД в памяти — создается заново для каждого теста и не портит рабочую БД
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

engine_test = create_async_engine(TEST_DATABASE_URL, echo=False)
async_session_test = async_sessionmaker(
    engine_test, class_=AsyncSession, expire_on_commit=False
)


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


def get_auth_headers(user: UserModel) -> dict[str, str]:
    """Генерирует заголовок Authorization с валидным access-токеном для пользователя."""
    token = create_access_token(user.id, user.email, user.role.value)
    return {"Authorization": f"Bearer {token}"}
