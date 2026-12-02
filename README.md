# FastAPI Car Repair Appointment Service

Асинхронный REST API сервис для записи клиентов на обслуживание и ремонт автомобилей в техцентр. Проект построен на **FastAPI**, **SQLAlchemy 2.0 (Async)** и **SQLite (aiosqlite)** с использованием асимметричной JWT-авторизации (**RS256**), гибкой ролевой модели доступа (**RBAC**) и системы репутации клиентов.

## Основные возможности

- **Аутентификация и авторизация (JWT RS256):**
  - Выпуск пары `access` (15 мин) и `refresh` (30 дней) токенов с проверкой типа токена (`type`) и ротацией при обновлении.
  - Асимметричное шифрование на базе RSA-ключей (`jwt-private.pem` / `jwt-public.pem`).
  - Безопасное хеширование паролей с помощью `bcrypt`.
- **Ролевая модель доступа (RBAC):**
  - `USER` (Клиент) — управление своим профилем, добавление собственных автомобилей, создание и отмена своих записей (до подтверждения менеджером).
  - `MECHANIC` (Механик) — просмотр записей и автомобилей в работе, перевод заявок по техническим статусам (без права изменения времени визита или отмены).
  - `MANAGER` (Менеджер приёмки) — управление записями всех клиентов, подтверждение/отмена визитов, редактирование длительности работ, поиск по базе клиентов и авто, ручная корректировка рейтинга.
  - `ADMIN` (Администратор) — полный доступ ко всем ресурсам и управление ролями сотрудников.
- **Система рейтинга доверия и защита от фейковых записей:**
  - Автоматический штраф (`-0.5` к рейтингу и `+1` к счётчику отмен) при самостоятельной отмене записи клиентом.
  - Временная блокировка онлайн-записи при падении рейтинга ниже порога или превышении лимита отмен (запись остаётся доступной через звонок менеджеру).
  - Ограничение максимального количества одновременных активных записей на один автомобиль.
  - Реабилитация клиента: повышение рейтинга (`+0.2`) и обнуление счётчика отмен после успешно завершённого ремонта (`COMPLETED`).
- **Слоистая архитектура:** чёткое разделение на роутеры (`api`), бизнес-логику (`services`), слой доступа к данным (`repositories`), ORM-модели (`models`) и Pydantic v2 схемы (`schemas`).

## Технологический стек

- **Backend:** Python 3.12, FastAPI, Uvicorn
- **Database & ORM:** SQLAlchemy 2.0 (asyncio), aiosqlite, Alembic
- **Security:** PyJWT (`RS256`), cryptography, bcrypt
- **Validation & Settings:** Pydantic v2, pydantic-settings
- **Testing:** pytest, pytest-asyncio, HTTPX

## Структура проекта

```text
fastapi-appointment/
├── alembic/                # Миграции базы данных
├── certs/                  # RSA-ключи для подписи JWT (исключены из Git)
├── src/
│   ├── api/                # Эндпоинты (auth, users, cars, appointments, ...)
│   ├── auth/               # Логика JWT, хеширование паролей и зависимости (RoleChecker)
│   ├── models/             # Асинхронные модели SQLAlchemy
│   ├── repositories/       # Слой работы с БД
│   ├── schemas/            # Pydantic-схемы валидации и сериализации
│   ├── config.py           # Конфигурация приложения
│   ├── database.py         # Настройка движка и асинхронных сессий
│   └── main.py             # Точка входа FastAPI
├── tests/                  # Интеграционные автотесты (pytest)
├── alembic.ini
├── pytest.ini
└── requirements.txt
```

## Установка и запуск

### 1. Клонирование репозитория и настройка окружения

```bash
git clone https://github.com
cd fastapi-appointment

python -m venv venv
# Для Windows:
venv\Scripts\activate
# Для Linux/macOS:
source venv/bin/activate

pip install -r requirements.txt
```

### 2. Генерация RSA-ключей для JWT

Перед первым запуском необходимо сгенерировать пару приватного и публичного ключей в папку `certs/` в корне проекта:

**Через OpenSSL (Linux / macOS / Git Bash в Windows):**
```bash
mkdir -p certs
openssl genrsa -out certs/jwt-private.pem 2048
openssl rsa -in certs/jwt-private.pem -outform PEM -pubout -out certs/jwt-public.pem
```

**Или через Python (если OpenSSL не установлен в PATH):**
```bash
mkdir certs
python -c "from cryptography.hazmat.primitives import serialization; from cryptography.hazmat.primitives.asymmetric import rsa; key = rsa.generate_private_key(65537, 2048); open('certs/jwt-private.pem', 'wb').write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption())); open('certs/jwt-public.pem', 'wb').write(key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))"
```

### 3. Применение миграций базы данных

```bash
alembic upgrade head
```

### 4. Запуск сервера

```bash
uvicorn src.main:app --reload
```

После запуска интерактивная документация Swagger UI будет доступна по адресу:  
`http://127.0.0`

## Запуск тестов

Тесты используют изолированную базу данных SQLite в оперативной памяти (`sqlite+aiosqlite:///:memory:`) и не затрагивают рабочую БД.

```bash
pytest -v
```
