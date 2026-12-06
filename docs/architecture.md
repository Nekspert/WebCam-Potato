# WebCam Potato — структура Fullstack проекта

## 1. Общая архитектура

Проект представляет собой monorepo:

```text
webcam-potato/
│
├── backend/                     # FastAPI
├── frontend/                    # React + Vite
│
├── infrastructure/
│   ├── nginx/                    # конфиг web-контейнера
│   └── coturn/                   # TURN server
│
├── .github/
│   └── workflows/
│       ├── backend-ci.yml
│       ├── frontend-ci.yml
│       └── docker.yml
│
├── docker-compose.yml            # локальный режим (§14.3)
├── docker-compose.prod.yml       # overlay прод-режима (§14.4)
├── docker-compose.override.yml   # локальные удобства, не в Git (§14.1)
├── .gitignore
└── README.md
```

> Реальные файлы `.env` и `certs/` в Git не попадают: в каждом пакете лежат только шаблоны `.env.local.example` и `.env.prod.example` (§14.2).

Архитектура развёртывания:

```text
                         ┌─────────────────────┐
                         │      Browser        │
                         │ React + Canvas      │
                         │ WebRTC              │
                         └──────────┬──────────┘
                                    │
                    HTTP / WebSocket│
                                    ▼
                         ┌─────────────────────┐
                         │   Nginx / Web       │
                         │  frontend container │
                         └──────────┬──────────┘
                                    │
                           /api / /ws
                                    │
                                    ▼
                         ┌─────────────────────┐
                         │       FastAPI       │
                         │   backend container │
                         └──────┬──────┬───────┘
                                │      │
                     SQL         │      │ Redis
                                │      │
                                ▼      ▼
                         ┌──────────┐ ┌─────────┐
                         │PostgreSQL│ │  Redis  │
                         └──────────┘ └─────────┘

             WebRTC media
           ┌──────────────────────────┐
           │ Browser A  <---------->  │
           │ Browser B                │
           └────────────┬─────────────┘
                        │
                   STUN / TURN
                        │
                  ┌──────────┐
                  │  coturn  │
                  └──────────┘
```

Важный момент: **видео с камеры не проходит через FastAPI**. FastAPI только участвует в signaling, после чего браузеры устанавливают P2P-соединение. Это соответствует вашему требованию NFR-03.

---

# 2. Frontend

Стек:

```text
React
TypeScript
Vite
Canvas API
WebRTC
WebSocket
```

Структура:

```text
frontend/
│
├── src/
│   │
│   ├── app/
│   │   ├── App.tsx
│   │   ├── router.tsx
│   │   └── providers/
│   │
│   ├── pages/
│   │   ├── Home/
│   │   ├── Lobby/
│   │   ├── Game/
│   │   ├── Result/
│   │   └── Leaderboard/
│   │
│   ├── features/
│   │   ├── auth/
│   │   ├── room/
│   │   ├── game/
│   │   ├── webcam/
│   │   └── leaderboard/
│   │
│   ├── entities/
│   │   ├── player/
│   │   ├── room/
│   │   ├── potato/
│   │   └── match/
│   │
│   ├── shared/
│   │   ├── api/
│   │   ├── websocket/
│   │   ├── webrtc/
│   │   ├── types/
│   │   ├── components/
│   │   └── utils/
│   │
│   └── main.tsx
│
├── public/
├── Dockerfile
├── package.json
├── tsconfig.json
└── vite.config.ts
```

Frontend отвечает только за:

- UI;
- Canvas rendering;
- получение позиции мыши;
- webcam capture;
- WebRTC;
- отправку команд через WebSocket;
- отображение состояния игры.

### Что frontend НЕ должен делать

Frontend не должен быть источником истины.

Например:

```text
Frontend:
mouse position = (450, 300)
        │
        ▼
WebSocket
        │
        ▼
FastAPI
        │
        ▼
Match (domain)
        │
        ├── collision
        ├── velocity
        ├── position
        ├── score
        └── winner
        │
        ▼
Game State
        │
        ▼
WebSocket
        │
        ▼
Frontend
        │
        ▼
Canvas
```

Это напрямую связано с вашим требованием об authoritative server.

---

# 3. Backend

Основной стек:

```text
Python 3.12
FastAPI
Uvicorn
SQLAlchemy 2.x
asyncpg
Alembic
PostgreSQL
Redis
Pydantic v2
Pydantic Settings
WebSocket
pytest
pytest-asyncio
httpx
pytest-cov
Ruff
```

Backend:

```text
backend/
│
├── src/
│   └── app/
│
│       ├── main.py
│       │
│       ├── core/
│       │   ├── config.py
│       │   ├── logging.py
│       │   └── security.py
│       │
│       ├── domain/
│       │   ├── entities/
│       │   │
│       │   ├── value_objects/
│       │   │
│       │   └── exceptions.py
│       │
│       ├── application/
│       │   ├── dto/
│       │   │
│       │   ├── ports/
│       │   │
│       │   ├── use_cases/
│       │   │
│       │   └── exceptions.py
│       │
│       ├── infrastructure/
│       │   ├── database/
│       │   │   ├── models/
│       │   │   │
│       │   │   ├── base.py
│       │   │   ├── session.py
│       │   │   └── repositories/
│       │   │
│       │   ├── redis/
│       │   │   ├── client.py
│       │   │   └── repositories/
│       │   │
│       │   ├── realtime/
│       │   │   ├── connection_manager.py
│       │   │   └── room_manager.py
│       │   │
│       │   └── exceptions.py
│       │
│       └── presentation/
│           ├── errors.py
│           ├── health.py
│           ├── schemas/
│           ├── dependencies/
│           │
│           └── v1/
│               ├── router.py
│               ├── schemas/
│               ├── dependencies/
│               │
│               ├── http/
│               │   ├── router.py
│               │   ├── schemas/
│               │   ├── dependencies/
│               │   ├── auth.py
│               │   ├── rooms.py
│               │   └── leaderboard.py
│               │
│               └── ws/
│                   ├── router.py
│                   ├── schemas/
│                   ├── dependencies/
│                   └── handlers.py
│
├── certs/                       # RS256 key pair (gitignored, .gitkeep only)
│   ├── jwt_private.pem          # signing key — backend only, never in Git
│   ├── jwt_public.pem           # verification key
│   └── .gitkeep
│
├── scripts/
│   ├── generate_keys.py         # creates the RS256 key pair (cross-platform)
│   └── generate_keys.sh         # same via openssl
│
├── tests/
│   ├── domain/                  # marker: unit
│   ├── application/             # marker: unit
│   │
│   ├── integration/             # marker: integration
│   │   ├── database/
│   │   ├── api/
│   │   └── websocket/
│   │
│   └── conftest.py
│
├── alembic/
│   ├── versions/
│   └── env.py
│
├── alembic.ini
├── pyproject.toml
├── Dockerfile
├── .env.local.example
└── .env.prod.example
```

---

# 4. Что означает Clean Architecture здесь

Главное правило:

```text
Presentation
     ↓
Application
     ↓
Domain

Infrastructure ───────┘
```

Но зависимости направлены **внутрь**.

### Domain

Domain ничего не знает про:

```text
FastAPI
SQLAlchemy
Redis
PostgreSQL
WebSocket
HTTP
Pydantic
```

Например, `Potato`:

```python
@dataclass
class Potato:
    position: Position
    velocity: Velocity
```

А `Match` — агрегат, который владеет состоянием матча и продвигает его за один тик:

```python
@dataclass
class Match:
    potato: Potato
    score: dict[PlayerId, int]

    def tick(self, dt: float, *, now: datetime) -> list[DomainEvent]:
        ...
```

`now` приходит из application-порта `Clock`; домен не вызывает `datetime.now`. Здесь нет FastAPI и SQLAlchemy.

### Application

Application отвечает на вопрос:

> Что система должна сделать?

Например:

```text
REST:
  CreateGuestPlayerUseCase
  GetCurrentPlayerUseCase
  CreateRoomUseCase
  GetRoomUseCase
  DeleteRoomUseCase
  GetLeaderboardUseCase
  GetRtcConfigUseCase

WebSocket:
  JoinRoomUseCase
  SetReadyUseCase
  LeaveRoomUseCase
  ProcessCursorMoveUseCase
  RelayWebRtcSignalUseCase
  HandleReconnectUseCase

Управляющие (таймер / игровой цикл / фоновые задачи, без транспорта):
  StartMatchUseCase
  RunMatchLoopUseCase
  FinishMatchUseCase
  ExpireIdleRoomsUseCase
  HandleHeartbeatUseCase   (idle-sweep, каждые heartbeat_interval)
  HandleDisconnectUseCase
```

Все внешние зависимости application описаны протоколами в `application/ports/`; application не импортирует infrastructure/presentation, domain не импортирует application. Полный каталог портов и их статус — `use-case-coverage.md` §5.1 и Этап 6 ниже.

### Infrastructure

Infrastructure отвечает:

> Как именно это сделать технически?

Например:

```text
PlayerRepository
       ↓
SQLAlchemy
       ↓
PostgreSQL
```

или:

```text
RoomRepository
       ↓
Redis
```

### Presentation

> **Статус: WIP.** Ниже — целевая ответственность слоя, а не отчёт о готовности.
> Уже работают: фабрика приложения и lifespan (`main.py`/`lifespan.py`: очередь
> логов, фоновые проходы с ограниченным backoff, гарантированное закрытие
> контейнера и листенера), health-роутер, сквозной маппинг ошибок со словарём
> литералов (`protocol.py`), HTTP v1 целиком (`auth`, `rooms`, `leaderboard`,
> `rtc`: зависимости, схемы, теги, конверт ошибок) и WS v1: жизненный цикл
> сокета, разбор кадров, обработчики, терминальность, malformed-бюджет и
> закрытие вытесненного соединения. Остаются: производственные адаптеры
> БД/Redis/планировщиков, realtime-адаптер (`infrastructure/realtime`) и
> сборка `build_container`.

Presentation отвечает:

> Как внешний мир обращается к системе?

Например:

```text
POST /api/v1/auth/guest
GET  /api/v1/leaderboard
POST /api/v1/rooms

WebSocket /api/v1/ws/{room_code}
```

---

# 4.1 Exception Handling (Clean Architecture)

Ошибки разделены по слоям. Каждый слой поднимает ошибки, не зная о транспорте (HTTP/WebSocket). Presentation маппит их в одном месте.


## Core Errors (`core/security.py`)

Технические сбои. Не входят в иерархию domain/application.

```python
class TokenError(Exception):
    """JWT невалиден/истёк/подписан не тем ключом.
    Переводится в UnauthenticatedError на уровне application."""

class SigningKeysMissingError(RuntimeError):
    """RSA-ключи не найдены. Используется в startup readiness check."""
```

## Domain Errors (`domain/exceptions.py`)

Бизнес-правила. Не знают про HTTP status codes и WS close codes.

```python
class DomainError(Exception):
    code: str = "DOMAIN_ERROR"

class InvalidUsernameError(DomainError):      # code = "USERNAME_INVALID"
    pass

class UsernameTakenError(DomainError):        # code = "USERNAME_TAKEN"
    pass

class RoomFullError(DomainError):            # code = "ROOM_FULL"
    pass

class RoomClosedError(DomainError):          # code = "ROOM_CLOSED"
    pass

class InvalidRoomStateError(DomainError):    # code = "INVALID_ROOM_STATE"
    pass

class NotInRoomError(DomainError):           # code = "NOT_IN_ROOM"
    pass
```

## Application Errors (`application/exceptions.py`)

Прикладные ошибки. Тоже не знают про HTTP/WS.

```python
class ApplicationError(Exception):
    code: str = "APPLICATION_ERROR"

class NotFoundError(ApplicationError):         # code = "NOT_FOUND"
    pass

class RoomNotFoundError(NotFoundError):       # code = "ROOM_NOT_FOUND"
    pass

class AlreadyInRoomError(ApplicationError):    # code = "ALREADY_IN_ROOM"
    pass

class TooManyRequestsError(ApplicationError):  # code = "TOO_MANY_REQUESTS"
    pass

class ForbiddenError(ApplicationError):       # code = "FORBIDDEN"
    pass

class UnauthenticatedError(ApplicationError): # code = "UNAUTHENTICATED"
    pass

class JoinTimeoutError(ApplicationError):     # code = "JOIN_TIMEOUT"
    pass
```

## Presentation Mapping (`presentation/errors.py`)

Единственное место, которое знает про HTTP status codes и WS close codes.

```python
ERROR_TO_HTTP_STATUS: dict[type[Exception], int] = {
    # Domain errors
    InvalidUsernameError: 422,
    UsernameTakenError: 409,
    RoomFullError: 409,
    RoomClosedError: 409,
    InvalidRoomStateError: 409,
    NotInRoomError: 403,
    # Application errors
    NotFoundError: 404,
    RoomNotFoundError: 404,
    AlreadyInRoomError: 409,
    TooManyRequestsError: 429,
    ForbiddenError: 403,
    UnauthenticatedError: 401,
    JoinTimeoutError: 408,
}

ERROR_TO_WS_CLOSE_CODE: dict[type[Exception], int] = {
    UnauthenticatedError: 4401,
    ForbiddenError: 4403,
    NotInRoomError: 4403,
    NotFoundError: 4404,
    RoomNotFoundError: 4404,
    JoinTimeoutError: 4408,
    RoomFullError: 4409,
    RoomClosedError: 4409,
    InvalidRoomStateError: 4409,
    UsernameTakenError: 4409,
    AlreadyInRoomError: 4409,
    TooManyRequestsError: 4429,
}
```

**Fallback-правила (обязательны):**

- Поиск идёт по MRO (`isinstance`), а не по точному типу: подкласс `RoomNotFoundError` получает 404, даже если отдельной строки нет.
- Неизвестная `DomainError`/`ApplicationError` или необработанное исключение → `500 SERVER_ERROR`, не 400. Неизвестная серверная ошибка не должна выглядеть как ошибка клиента.
- `StarletteHTTPException` маппится явно (`404 → NOT_FOUND`, `405 → METHOD_NOT_ALLOWED`, `415 → UNSUPPORTED_MEDIA_TYPE`). 409 без доменной ошибки — дефект: отдаётся 500, а не `ROOM_CLOSED`.
- `RequestValidationError` → `422 VALIDATION_ERROR`; `details` прогоняется через `jsonable_encoder` (Pydantic `ctx` может быть несериализуемым).
- Перед terminal WS close (кроме `1000`/`4001`) отправляется `error` с точным `code`; `VALIDATION_ERROR` — non-terminal.
- Health readiness — единственное исключение из конверта `error`: 503 отдаёт `{status, version, checks}`.

## Поток ошибки

```text
Domain/Application
    │
    │ raise RoomFullError()
    ▼
Presentation
    │
    │ ERROR_TO_HTTP_STATUS[RoomFullError] → 409
    │ ERROR_TO_WS_CLOSE_CODE[RoomFullError] → 4409
    ▼
HTTP 409 / WS close 4409
```

## Правила

1. **Domain не знает про HTTP.** `RoomFullError` не содержит `status_code = 409`.
2. **Application не знает про HTTP.** `TooManyRequestsError` не содержит `status_code = 429`.
3. **Presentation — единственное место маппинга.** Все HTTP status codes и WS close codes живут в `presentation/errors.py`.
4. **RequestValidationError — не AppError.** Это ошибка валидации FastAPI/Pydantic, обрабатывается отдельно в presentation.
5. **StarletteHTTPException — presentation.** Не domain/application.
6. **TokenError → UnauthenticatedError.** Core поднимает `TokenError`; перевод в `UnauthenticatedError` будет делать JWT-адаптер `TokenService` (адаптера пока нет — это задокументированное обязательство, а не существующий код); presentation маппит в 401/4401.

---

# 4.2 Presentation: версия снаружи, три уровня обмена

## Раскладка

Внешняя ось — **версия API**, внутренние — **уровень обмена** и **транспорт**:

```text
presentation/
├── errors.py                 # общий маппинг domain/application → HTTP status / WS close
├── health.py                 # GET /health/live и /health/ready — вне версионирования (§1.1)
├── schemas/                  # wire-примитивы, общие для всех версий и транспортов
├── dependencies/             # Depends(): контейнер приложения (AppContainer) — общий для всех версий
│
└── v1/                       # ── граница версии
    ├── router.py             # единственный владелец префикса /v1; монтирует оба транспорта
    ├── schemas/              # контракт v1, общий для REST и WS
    ├── dependencies/         # смысл v1: какой токен вален, что значит запрос в v1
    │
    ├── http/                 # ── транспорт REST
    │   ├── router.py         # агрегат ресурсов; без префикса версии
    │   ├── schemas/          # формы v1 REST: тело, query/path, response-модели
    │   ├── dependencies/     # вход REST: Authorization: Bearer (contract §0.1)
    │   ├── auth.py           # §1.2, §1.3
    │   ├── rooms.py          # §1.4, §1.5, §1.6
    │   └── leaderboard.py    # §1.7
    │
    └── ws/                   # ── транспорт WebSocket
        ├── router.py         # /api/v1/ws/{room_code} (contract §2.1)
        ├── schemas/          # конверт {"type", "data"} и payload'ы (§2.2–§2.7)
        ├── dependencies/     # вход WS: токен в ?token=, т.к. браузер не шлёт заголовки
        └── handlers.py       # по тонкому обработчику на тип входящего кадра
```

## Почему версия снаружи

Чистый Clean Architecture — это Dependency Rule, а не вложенность папок: обе
внешние оси (`v1/http` и `http/v1`) ему не противоречат, если запрещены импорты
между соседними версиями и соседними транспортами. Решает не правило, а
**наличие дома для версионированного, но транспорт-независимого кода**:

| Что нужно разместить | Транспорт снаружи (`http/v1/`, `websocket/`) | Версия снаружи (`v1/http/`, `v1/ws/`) |
|---|---|---|
| Контракт версии, общий для обоих транспортов (`PlayerRef`, `Score`, `RoomStatus`) | **некуда**: корень — притвориться неверсионированным; копия в обоих транспортах — разорвать один контракт на два | `v1/schemas/` — родное место |
| Смысл версии в резолве токена/игрока | некуда: общий корень = «v1-логика для всех», версия внутри = ветвление | `v1/dependencies/` |
| Второй транспорт версии (WS v2) | `websocket/v1/` + `websocket/v2/` — версия возвращается внутрь транспорта | `v2/ws/` — та же структура, симметрично |
| Снятие версии (вывод из эксплуатации) | удалить `http/v1/` и поправить `http/router.py` | удалить `v1/` и убрать одну строку в `main` |
| Правка «только HTTP, во всех версиях» | одна папка `http/` | `v1/http/` и `v2/http/` — по числу живых версий |

Последняя строка — единственная, где проигрывает версия снаружи, и она лечится
честно: транспортно-специфичное, но **не** версионированное (middleware, CORS,
request-id, трассировка) не живёт в дереве версий вообще, а остаётся в `core/`
и `main.py`. Взамен версия получает то, чего нет у «транспорта снаружи»:
собственную границу с **сроком жизни**. Версионирование существует именно для
того, чтобы две несовместимые версии жили одновременно, поэтому единственная
граница, которую обязательно держать герметичной, — граница версий, а не граница
протоколов.

## Матрица: две оси, четыре ячейки

|  | транспорт-независимо | транспорт-специфично |
|---|---|---|
| **неверсионируемо** | `errors.py`, `health.py`, `schemas/`, `dependencies/` | `core/`, `main.py` — middleware/CORS/tracing: версии у них нет, и протаскивать их в `v1/` нельзя |
| **v1** | `v1/schemas/`, `v1/dependencies/`, `v1/router.py` | `v1/http/*`, `v1/ws/*` |

Четыре ячейки, из которых заняты три, — не совпадение, а результат: код, который
одновременно «вне версии» и «вне версионируемого», в этом проекте отсутствует.
Если появится (например, общий HTTP-middleware), он получает `core/`, а не
четвёртую папку внутри `v1/`.

## Правила

1. **Версия — герметична.** Никто вне `v1/` не импортирует из `v1/`, и `v1/` не
   импортирует соседнюю версию. Это ровно то свойство, ради которого версия
   вынесена наружу, и именно оно позволяет вывести версию удалением папки.
2. **Транспорт — герметичен.** `v1/http/*` не импортирует `v1/ws/*` и наоборот;
   общее переносится на уровень выше: сначала в `v1/schemas/`, затем в `schemas/`.
3. **Префиксы — из `core/config.py`, никогда из соседнего пакета.** Префикс
   версии (`/v1`) принадлежит `v1/router.py`, сегмент транспорта (`/ws`) —
   `v1/ws/router.py`; второму не нужен импорт первого ради строки префикса, он
   читает `get_api_config()`. Это и отличает пакет-агрегатор от пакета-«соседа».
4. **`errors.py` — в корне, потому что словарь кодов сквозной.** Контракт
   объявляет коды ошибок общими для REST и WS (§0.3) и обещает, что v1 не меняет
   семантику (§7): это обещание *между* версиями, а не свойство одной версии.
   Форма payload версионируется (`v1/schemas/`), словарь кодов — нет. Если v2
   когда-нибудь сломает конверт ошибки, у него появится `v2/errors.py`, а корень
   останется значением по умолчанию.
5. **Зависимости делятся по смыслу, а не по версии.** Корень `dependencies/`
   отвечает на вопрос «как получить хендл инфраструктуры» (settings, session,
   redis) и одинаков для всех версий. `v1/dependencies/` отвечает на вопрос
   «что означает запрос в v1» (какой токен вален, как он даёт игрока), и если v2
   меняет смысл, у неё своя `v2/dependencies/`, а не ветвление внутри v1.
   `v1/http/dependencies/` и `v1/ws/dependencies/` — только про **вход**:
   Bearer-заголовок против `?token=`. Это разные входы, а не разные протоколы,
   поэтому для WS это не копия HTTP-зависимости, а отдельный провайдер.
6. **Pydantic ≠ домен.** Схема проверяет *форму* сообщения; бизнес-правило
   («ник 2–20 символов», «курсор в пределах поля») живёт в `domain/` и
   проверяется повторно. Иначе валидный по форме кадр обходит правило.
7. **Один файл — модуль, два и больше — пакет.** `schemas.py`, пока схема одна;
   `schemas/`, когда файлов ≥ 2. Пустой пакет заводится вместе с первым файлом,
   а не «на вырост»: в MVP `schemas/` и `dependencies/` создаются скелетом, но
   наполняются по этапам (§19).
8. **Ресурс подключается агрегатом, и цепочка фиксирована.**
   `v1/http/auth.py` → `v1/http/router.py` → `v1/router.py` → `main.py`. Забытый
   `include_router` не поднимает ошибку, а молча не монтирует эндпоинт, поэтому
   порядок подключений живёт в агрегатах, а не в `main.py`.
9. **Версионируется форма, а не код.** v1-модули не меняют семантику при
   появлении новых версий; breaking-change — только в новой мажорной версии.
10. **Правила проверяются машинно.** Три уровня вложенности — не само по себе
    clean architecture, а заявка, которую должен уметь проверить CI: тест на
    импорты (запрет `v1 → v2`, `v1/http → v1/ws`, импорта `presentation/*` из
    `domain`/`application`) выполняется в бэкенд-CI рядом с ruff/mypy/pytest
    (§18). Без такой проверки структура остаётся договорённостью.

## Как добавляется v2

```text
1. core/config.py   → ApiConfig получает v2 (префикс версии и сегмент ws)
2. v2/              → структура-клон v1: router.py, schemas/, dependencies/, http/, ws/
3. main.py          → include_router(v2_router)   ← единственное место правки
4. v1/              → не трогается
```

Ни `domain/`, ни `application/`, ни `infrastructure/` про версию API не знают
вообще; правка v2 не требует ни одной строки в v1.

---

# 5. PostgreSQL + SQLAlchemy async

Для БД:

```text
FastAPI
   ↓
SQLAlchemy AsyncSession
   ↓
asyncpg
   ↓
PostgreSQL
```

Пример:

```python
engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
)

async_session_factory = async_sessionmaker(
    engine,
    expire_on_commit=False,
)
```

Все операции с БД:

```python
async with session_factory() as session:
    result = await session.execute(...)
```

Необходимо избегать синхронного:

```python
session.execute(...)
```

в async-коде.

---

# 6. Alembic

Alembic используется исключительно для управления схемой PostgreSQL.

Структура:

```text
alembic/
├── env.py
└── versions/
    ├── 001_create_players.py
    ├── 002_create_matches.py
    └── 003_create_match_players.py
```

Команды:

```bash
alembic revision --autogenerate -m "create players"

alembic upgrade head
```

В production:

```bash
alembic upgrade head
```

И только после этого запускается приложение.

Не стоит делать:

```python
Base.metadata.create_all(...)
```

при старте FastAPI. Для production-системы схема должна изменяться через Alembic.

---

# 7. Database schema

Для MVP я бы не ограничивался только `Users`.

Нужны:

```text
players
matches
match_players
```

### players

```text
players
---------
id
username
wins
losses
created_at
```

### matches

```text
matches
---------
id
room_code
finish_reason   # timer | forfeit (aborted не сохраняется)
started_at
finished_at
winner_id       # NULL → ничья
```

### match_players

```text
match_players
-------------
id
match_id
player_id
score
```

Так можно получить:

```text
player
  │
  ├── matches
  │
  ├── wins
  └── losses
```

и построить leaderboard.

**Производные поля (в `players` их нет):**

- `matches_played` — `COUNT(match_players WHERE player_id = ?)`: число **сохранённых** матчей, **включая ничьи** (ничья пишется как `matches.winner_id = NULL` плюс строки `match_players`). `wins + losses` совпадает с ним только без ничьих; `aborted` в БД не попадает и не считается.
- `current_room_code` — из реестра **активных** комнат (in-memory/Redis, §8), не из БД; `NULL`, если игрок не в комнате (`waiting`/`running`).

Рейтинг для MVP — **счётчики побед** (`wins`/`losses`), лидерборд TOP-100 по победам: противоречие «FR-10 про MMR» против «TOP-100 по количеству побед» из черновиков разрешено в пользу побед (отчёт по Лабе 1, §7.2). `mmr` не хранится — у MMR своя шкала и своя история матчей, это отдельная фича v2 (`GET /api/v2/leaderboard?by=mmr`, контракт §7). Отклонение от tz §4.3/§5 зафиксировано в `requirements-deviations.md` §3.

---

# 8. Redis

Redis не должен становиться второй основной БД.

PostgreSQL:

```text
permanent data
```

Redis:

```text
temporary / realtime data
```

Например:

```text
Redis
├── active rooms
├── connected players
├── heartbeat
├── rate limiting
└── optional pub/sub
```

Для MVP game state можно держать в памяти backend-процесса:

```text
FastAPI process

Room A
 ├── Player 1
 ├── Player 2
 └── Potato

Room B
 ├── Player 3
 ├── Player 4
 └── Potato
```

Это проще.

Но тогда MVP должен работать с **одним game-server process**.

При переходе к нескольким backend replicas realtime state нужно будет вынести в отдельный game server / Redis-based coordination.

---

# 9. WebSocket architecture

FastAPI использует обычный WebSocket. Socket.IO не используется:

```text
WebSocket
/api/v1/ws/{room_code}
```

Без Socket.IO:

```text
❌ python-socketio
❌ socket.io-client
✅ starlette WebSocket (FastAPI)
✅ нативный WebSocket API в браузере
```

Причина: Socket.IO добавляет отдельный протокол, собственный формат событий и клиентскую библиотеку — для MVP это избыточно. Heartbeat и auto-reconnect с backoff реализуются на клиенте самостоятельно.

Клиент отправляет:

```json
{
    "type": "cursor_move",
    "data": { "x": 0.45, "y": 0.72 }
}
```

Сервер отправляет:

```json
{
  "type": "game_state",
  "data": {
    "seq": 12345,
    "t": 12.36,
    "players": [
      { "player_id": "0f2a3c1e...", "x": 0.45, "y": 0.72, "avatar_mode": "webcam" }
    ],
    "potato": { "x": 0.51, "y": 0.42, "vx": 0.11, "vy": -0.08 },
    "score": { "0f2a3c1e...": 2, "other-id": 1 },
    "remaining_sec": 77.64
  }
}
```

Основные события:

```text
Client → Server

join_room
ready
unready
cursor_move
ping
webrtc_offer
webrtc_answer
ice_candidate
leave_room
```

```text
Server → Client

room_joined
player_joined
player_left
ready_changed
webrtc_offer / webrtc_answer / ice_candidate
game_started
game_state
goal_scored
respawn
match_finished
player_disconnected
match_resumed
room_closed
quest_updated   (v2)
error
```

Имена событий, конверт `{ "type": ..., "data": {...} }` и полные payload'ы заданы `docs/api-contract.md` §2.2–2.7 — это источник истины, здесь перечислен только состав. Обоснование отличий от исходной спецификации (`game_tick` → `game_state`, `score_updated` → `goal_scored` + `respawn`, квесты → v2) — `docs/requirements-deviations.md` §2.1–2.2.

Здесь `seq` и `t` обязательны: без номера тика клиент не отличит пропущенный пакет от «картошка стоит» (KC-SYNC1), а серверное `t` нужно для интерполяции вместо локальных часов (KC-SYNC2). Unix-`timestamp` для этого не годится: он не монотонен по тикам, и коррекция часов даёт отрицательную дельту.

Ошибки и close-коды — `api-contract.md` §0.3, §2.3–2.4: `error` всегда идёт перед terminal close (кроме `1000`/`4001`), `4409` — группа join-конфликтов, точный код — в `error.code`. Join timeout — `4408` (`JOIN_TIMEOUT`), rate-limit abuse — `4429`, auth — `4401`.

---

# 10. Тик матча (игровой цикл)

> **Правила игры (физика, счёт, завершение, анти-чит, корнер-кейсы) — `docs/game-rules.md`.**
> Это единый источник истины о геймплее: агенты обязаны читать его перед правкой `backend/src/app/domain/**`.

Это центральная часть backend. Весь игровой цикл живёт в домене — в агрегате `Match`: метод `tick(dt, *, now)` за один шаг получает ввод игроков, продвигает физику, проверяет столкновения и голы, обновляет счёт и таймер, а наружу возвращает список доменных событий. Application-слой только планирует вызовы `Match.tick(dt, now=clock.now())` с частотой тика и рассылает эти события; `now` — aware UTC-момент, домен системные часы не читает.

```text
Room
 │
 └── Match.tick(dt, now=clock.now())
       │
       ├── advance physics (potato)
       │
       ├── collision detection
       │
       ├── goal → score + respawn
       │
       ├── timer
       │
       └── domain events → broadcast
```

Для 60 Hz:

```text
tick ≈ 16.67 ms
```

При этом сервер остаётся authoritative: клиент не говорит:

> «картошка теперь находится здесь».

Он говорит:

> «мой курсор находится здесь».

А сервер самостоятельно решает, что произошло.

---

# 11. WebRTC

FastAPI не передаёт видео.

FastAPI работает как signaling server:

```text
Player A
   │
   │ offer
   ▼
FastAPI
   │
   │ forward signaling
   ▼
Player B
   │
   │ answer
   ▼
FastAPI
```

После установления соединения:

```text
Player A  <================>  Player B
              WebRTC
              video
```

При необходимости:

```text
Player A
    │
    X P2P unavailable
    │
    ▼
  TURN
 coturn
    │
    ▼
Player B
```

В вашем анализе NAT/firewall указан как один из наиболее важных рисков, поэтому coturn лучше предусмотреть сразу в инфраструктуре.

---

# 12. REST API

Я бы сделал API с версионированием:

```text
/api/v1/
```

### Authentication

```http
POST /api/v1/auth/guest
```

Ответ:

```json
{
    "player_id": "uuid",
    "username": "Timur",
    "token": "..."
}
```

### Rooms

```http
POST /api/v1/rooms
GET  /api/v1/rooms/{room_code}
```

Создание:

```json
{
    "room_code": "A7K2"
}
```

### Leaderboard

```http
GET /api/v1/leaderboard
```

Например:

```json
{
    "items": [
        {
            "player_id": "uuid",
            "username": "Player1",
            "wins": 42
        }
    ]
}
```

TOP-100 соответствует вашему MVP-требованию.

> Примеры выше — сокращённая схема, а не контракт. Полные формы ответов, обязательные поля и списки ошибок — `api-contract.md` §1.2–1.8; общий конверт ошибки — §0.2, коды — §0.3, лимиты — §0.6.

---

# 13. Backend dependencies

В `pyproject.toml` логически должны присутствовать:

```text
fastapi
uvicorn[standard]

sqlalchemy
asyncpg
alembic

pydantic
pydantic-settings

redis

pyjwt[crypto]
cryptography
```

Именно эти два пакета стоят в `backend/pyproject.toml`: `pyjwt` разбирает и проверяет токен, `cryptography` даёт RS256 и чтение PEM. `passlib`/`bcrypt` в MVP не нужны — паролей нет, вход только гостевой (FR-01). Если регистрация появится в v2, хеширование добавится тогда.

Для разработки:

```text
pytest
pytest-asyncio
pytest-cov
httpx

ruff
mypy
```

При этом password authentication в первой версии необязательна: ваш FR-01 предусматривает guest access без регистрации.

Поэтому первоначально authentication можно сделать намного проще:

```text
username
   ↓
create guest player
   ↓
signed token
   ↓
token → WebSocket / REST
```

---

# 14. Docker: файлы, режимы и правила

## 14.1 Какие файлы существуют

```text
docker-compose.yml                 # базовый, локальный режим (APP_ENV=local)
docker-compose.prod.yml            # overlay поверх базового, прод (APP_ENV=prod)
docker-compose.override.yml        # локальные авто-удобства, НЕ коммитится (.gitignore)

backend/Dockerfile                 # ровно один Dockerfile на пакет
frontend/Dockerfile

infrastructure/nginx/default.conf
infrastructure/coturn/turnserver.conf

backend/.env.local.example     backend/.env.prod.example
frontend/.env.local.example    frontend/.env.prod.example
```

### Правило: один Dockerfile на деплой-артефакт

`Dockerfile.local`, `Dockerfile.dev`, `Dockerfile.prod` не создаём. Почему:

- артефакт один: у frontend — собранная статика под nginx, у backend — код и venv в slim-образе;
- local и prod отличаются **запуском и значениями**, а не структурой образа: у backend это `--reload` + mount `src/`, у frontend — режим сборки Vite;
- локальные удобства (reload, публикация портов БД, polling для watcher'ов) живут в `docker-compose.override.yml`: compose подхватывает его автоматически, а в Git его нет;
- каждый лишний Dockerfile — это вторая копия, которую надо синхронизировать и которая не используется ни одним из сценариев.

Правило не абсолютно: отдельный Dockerfile оправдан, когда артефакты различаются по существу (builder vs runtime, образ с dev-зависимостями для тестов, отдельный tool-образ). В этом проекте таких нет.

## 14.2 Механизм `.env.*` — как один набор compose обслуживает два режима

Backend (реализовано в `core/config.py`, подробно — contract §9):

```text
приоритет: переменные процесса > backend/.env.{APP_ENV} > backend/.env > default
APP_ENV:   только из окружения процесса; значение по умолчанию — local
```

`APP_ENV` не может прийти из файла: он решает, какой файл вообще открывать. Compose задаёт его ровно в одном месте — `APP_ENV=prod` в prod-overlay; никаких значений доменов, паролей или ключей compose не дублирует.

Frontend: Vite читает `.env.local` в любом режиме, а `.env.[mode]` — только при `--mode`. Поэтому режим фронта передаётся **аргументом сборки**, и `VITE_*` идут в образ как build-args:

```yaml
build:
  context: .
  dockerfile: frontend/Dockerfile
  args:
    BUILD_MODE: prod
    VITE_API_BASE: ""      # same-origin за nginx
    VITE_WS_BASE: ""
    VITE_TURN_FALLBACK_ENABLED: "false"
```

`VITE_*` инлайнятся в бандл, поэтому «прод-фронт» — это другой `docker build`, а не другой Dockerfile.

Следствия, которые обязаны выполняться везде:

- `.env*` **не копируется в образ** — ни в backend, ни в стадию сборки frontend; иначе секрет уезжает в слои и в `docker history` и достаётся из registry без запуска контейнера;
- реальные секреты (`POSTGRES_PASSWORD`, `REDIS_PASSWORD`, `TURN_STATIC_AUTH_SECRET`, приватный ключ RS256) в проде приходят из Docker secrets / CI как переменные окружения, а они по приоритету выше файла;
- `certs/` монтируется, а не копируется (§15);
- один и тот же Dockerfile обслуживает и compose-файл, и CI: собирается образ, режим задаётся окружением.

## 14.3 `docker-compose.yml` — локальный режим

Обязательный состав и зачем:

| элемент | зачем |
|---|---|
| сервисы `web`, `api`, `postgres`, `redis`, `coturn` | §1; пять сервисов MVP |
| `env_file: ./backend/.env.local` + `APP_ENV=local` | локальные значения одним файлом (§14.2) |
| опубликованные `8000`, `5432`, `6379` | отладка с хоста; в проде наружу не выходят |
| `coturn`: опубликованные `3478`/`5349` TCP+UDP и relay UDP-диапазон (`49160-49200`) | клиенты подключаются к TURN напрямую; nginx — HTTP-прокси, TURN он не проксирует. Альтернатива для Linux-VPS — `network_mode: host` |
| `healthcheck` у `api` на `/health/ready` | contract §1.1: процесс может быть жив и при этом не готов |
| `depends_on: {condition: service_healthy}` | API и web стартуют только после готовности БД, а не после старта процесса |
| `./backend/certs:/app/certs:ro` | ключи RS256 монтируются read-only, не запекаются в образ (§1.9.6) |
| две сети: `edge` (`web`, `api`, `coturn`) и `back` с `internal: true` (`api`, `postgres`, `redis`) | БД и кэш недоступны из интернета; coturn не может жить только в `back`: у него нет внешнего маршрута, а клиентам нужны его порты |
| `restart: "no"` | `docker compose up` поднимает стек с нуля, а не возвращает к жизни упавший контейнер |

Ключевые фрагменты:

```yaml
services:
  api:
    build:
      context: ./backend
    environment:
      APP_ENV: local
    env_file:
      - ./backend/.env.local
    volumes:
      - ./backend/certs:/app/certs:ro
    depends_on:
      postgres: {condition: service_healthy}
      redis:    {condition: service_healthy}
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request as u; u.urlopen('http://localhost:8000/health/ready')"]
      interval: 10s
      timeout: 3s
      retries: 5
      start_period: 20s

  web:
    build:
      context: .
      dockerfile: frontend/Dockerfile
      args:
        BUILD_MODE: local
    depends_on:
      api: {condition: service_healthy}

  coturn:
    image: coturn/coturn:4.6
    command: ["-c", "/etc/coturn/turnserver.conf"]
    volumes:
      - ./infrastructure/coturn/turnserver.conf:/etc/coturn/turnserver.conf:ro
      - ./infrastructure/coturn/certs:/etc/coturn/certs:ro
    ports:
      - "3478:3478/tcp"
      - "3478:3478/udp"
      - "5349:5349/tcp"
      - "5349:5349/udp"
      - "49160-49200:49160-49200/udp"
    networks: [edge]
```

`turnserver.conf` задаёт `listening-port=3478`, `tls-listening-port=5349`, `min-port=49160`, `max-port=49200`, `use-auth-secret`, `realm`, `cert`/`pkey`, `fingerprint`, `no-multicast-peers`. Секрет (`static-auth-secret`) приходит из окружения/секрета и в репозитории не хранится; TLS-сертификаты coturn (Let's Encrypt на VPS или mkcert на LAN) монтируются из `infrastructure/coturn/certs` и тоже не коммитятся. На VPS за 1:1 NAT добавляется `external-ip=<public>/<private>`; на Linux-VPS можно заменить `ports` на `network_mode: host`, чтобы не публиковать relay-диапазон по одному порту (тогда `ports` и `networks` у сервиса не задаются). На Docker Desktop (Windows/macOS) host networking ограничен — используйте `ports`.

TURN в этом режиме по умолчанию выключен (`TURN_ENABLED=false` в `.env.local`): соседи в одной сети без AP isolation соединяются host-кандидатами. Если сеть гостевая/AP isolation или запрещён multicast, включите TURN и оставьте `turn:<LAN-IP>:3478`: `turn:` проходит и с HTTPS-страницы (Mixed Content касается HTTP/WS-запросов, а не TURN), а `turns:` нужен для сетей, где фильтруется UDP/plaintext TURN, и требует доверенного сертификата на клиентах.

## 14.4 `docker-compose.prod.yml` — overlay прод-режима

Файл **не самостоятельный**, а накладывается поверх базового: `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d`. Так сервисы описываются один раз, а прод отличается только перечисленными ниже строками.

| элемент | зачем |
|---|---|
| `APP_ENV=prod` | включает guard rails: без ключей, с `DEBUG=true`, с loopback в CORS или без TURN процесс не стартует (KC-A6) |
| `env_file: !override [./backend/.env.prod]` | прод-файл целиком, без остатков локального (обычный список мерджится, а не заменяется) |
| `command: … --workers 1` | состояние матча в памяти процесса; второй worker увидит другую комнату (риск R-05) |
| публикуются `80`/`443` у `web` и TURN-порты `3478`/`5349` + relay UDP-диапазон у `coturn` | один входной nginx для HTTP(S); TURN идёт напрямую в coturn, nginx не проксирует UDP; `api` и БД наружу не выходят |
| `restart: unless-stopped` | переживание перезагрузки/перезагрузки сервиса на хосте |
| `logging: json-file` с `max-size`/`max-file` | без лимита логи съедают диск хоста |
| coturn: `TURN_*` из секретов, TLS-сертификаты монтируются, relay-диапазон открыт в firewall/security group, `external-ip` при NAT VPS | §1.8/§1.9.1: короткоживущие credentials по общему секрету; `turns:` на 5349; клиенты ходят на публичный адрес coturn, а не через nginx |
| `mem_limit` / `mem_reservation` для `api` | игра держит WebRTC-состояние в памяти; лимит делает OOM явным, а не «контейнер молча перезапустился» (`deploy.resources` вне Swarm compose игнорируется) |

Клиенты получают адреса coturn из `GET /api/v1/rtc/config` (§1.8) и подключаются к нему **напрямую**; nginx в TURN не участвует. Поэтому у coturn либо `network_mode: host` (Linux VPS; в этом режиме `ports` и `networks` у сервиса не задаются), либо published `3478`/`5349` TCP+UDP и relay UDP-диапазон; те же порты должны быть открыты в firewall/security group. `internal: true` без публикации или host-сети делает coturn недоступным, а relay — неработоспособным.

Требуется Compose v2.24+ (тег `!override`). На старых версиях альтернатива: `env_file` не указывать в базовом файле, а задавать его в каждом из двух compose-файлов.

## 14.5 `.dockerignore`

Обязателен в `backend/` и `frontend/`:

```text
.env*                     # секреты не попадают в контекст сборки
certs/*  !certs/.gitkeep  # приватный ключ не копируется даже на стадии с ключами
.venv/  __pycache__/  .pytest_cache/  .ruff_cache/  .mypy_cache/
node_modules/  dist/  .vite/
tests/                     # в прод-образе тесты не нужны
```

Зачем: (1) секрет не может утечь через `COPY . .`; (2) мусор в контексте ломает кэш слоёв; (3) размер контекста сборки не зависит от локального мусора.

## 14.6 Чего не делаем

- `version:` в compose — устаревшее поле;
- `COPY . .` — неявное копирование секретов и кэшей;
- `COPY certs` — приватный ключ попадает в слой и переживает ротацию;
- `.env*` внутри образа;
- `--workers` больше 1;
- по Dockerfile на режим;
- публикация портов БД и HTTP API наружу в проде; у coturn наружу открыты только TURN-порты (`3478`/`5349`) и relay UDP-диапазон — это его штатный вход;
- coturn только в `internal: true` без published ports/host network — клиенты не достучатся, а relay не выйдет наружу;
- попытка спрятать TURN за HTTP-nginx: nginx не проксирует TURN, relay-порты идут напрямую;
- `TURN_ENABLED=true` без `turns:` на публичном деплое: `turns:` остаётся основным, `turn:` — только осознанный fallback (§1.8).

---

# 15. Backend Dockerfile

Multi-stage: стадия сборки зависимостей → slim-стадия запуска. «Не обязательно» из ранней редакции этого документа — для прода multi-stage обязателен: иначе в образе остаётся компилятор, `pip` и dev-зависимости.

Обязательный состав:

| элемент | зачем |
|---|---|
| `FROM python:3.12-slim` | маленькая база, меньше CVEs |
| отдельная стадия установки зависимостей | runtime без `pip` и компилятора |
| `COPY pyproject.toml poetry.lock` **до** установки | слой зависимостей не пересобирается при правке кода |
| `pip install --no-cache-dir` / `poetry install` | без `--no-cache-dir` кэш pip утолщает образ |
| `COPY src ./src` после установки | та же причина: код меняется часто, зависимости — редко |
| `certs/` не копировать, каталог создать пустым | §1.9.6: ключ приходит монтированием `:ro`, ротация — без пересборки образа |
| `.env*` не копировать | секреты живут только в рантайме |
| `ENV PYTHONUNBUFFERED=1`, `PYTHONDONTWRITEBYTECODE=1` | логи видны в `docker logs` сразу; нет `.pyc` в слое |
| непривилегированный `USER` | минимальные права, компромисс образа не даёт root в контейнере |
| `EXPOSE 8000`, uvicorn на `0.0.0.0` | внутри контейнера нужен `0.0.0.0`, иначе до контейнера не достучаться ни снаружи, ни healthcheck'у |
| `HEALTHCHECK` на `/health/ready` | contract §1.1: compose ждёт готовности, а не «процесс жив» |
| `CMD … --workers 1` | состояние матча в памяти процесса (риск R-05) |
| `--init` (в compose) либо явный `ENTRYPOINT` | SIGTERM доходит до uvicorn, зомби переиспользуются → WebSocket закрываются корректно, а не обрывом |

Схема:

```dockerfile
FROM python:3.12-slim AS deps
WORKDIR /app
COPY pyproject.toml poetry.lock ./
RUN pip install --no-cache-dir .

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY --from=deps /usr/local /usr/local
COPY src ./src
RUN mkdir -p /app/certs && useradd -r -u 10001 app && chown -R app:app /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request as u; u.urlopen('http://localhost:8000/health/ready')"
CMD ["uvicorn", "src.app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
```

Локальный режим добавляет только две вещи, и обе — свойства запуска, а не сборки: `--reload` и монтирование `./backend/src`. Это делает `docker-compose.override.yml`, поэтому второй Dockerfile не появляется.

---

# 16. Frontend Dockerfile

Схема неизменна — `Node → npm ci → build → nginx → static`:

```text
Node
  ↓
npm ci
  ↓
npm run build
  ↓
Nginx
  ↓
static files
```

Обязательный состав:

| элемент | зачем |
|---|---|
| `FROM node:22 AS build` + `FROM nginx:alpine` | в runtime-образе нет ни node_modules, ни исходников |
| `COPY package*.json ./` до `npm ci` | кэш слоёв: правка кода не переустанавливает зависимости |
| `ARG BUILD_MODE` / `ARG VITE_API_BASE` / `ARG VITE_WS_BASE` / `ARG VITE_TURN_FALLBACK_ENABLED` → `ENV` только на стадии `build` | режим и адреса приходят от деплоя, а не из файла в репозитории (§1.9.5) |
| `RUN npm run build -- --mode $BUILD_MODE` | `VITE_*` инлайнятся именно на этой стадии |
| `.env*` не копировать | локальный `.env.local` с LAN-адресом иначе попадёт в бандл и уедет в image tag |
| конфиг nginx копируется из `infrastructure/nginx/default.conf` | конфигурация живёт в репозитории рядом с coturn, а не внутри образа |
| **build context — корень репозитория**, `dockerfile: frontend/Dockerfile` | `COPY` за пределы контекста невозможен; без этого конфиг nginx и `frontend/` недоступны (ошибка ранней редакции этого раздела) |
| `HEALTHCHECK` на `/` | `depends_on` для `web` проверяем, а не гадаем |

Схема:

```dockerfile
FROM node:22 AS build
WORKDIR /app
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
ARG BUILD_MODE=prod
ARG VITE_API_BASE=""
ARG VITE_WS_BASE=""
ARG VITE_TURN_FALLBACK_ENABLED=false
ENV VITE_API_BASE=$VITE_API_BASE VITE_WS_BASE=$VITE_WS_BASE \
    VITE_TURN_FALLBACK_ENABLED=$VITE_TURN_FALLBACK_ENABLED
RUN npm run build -- --mode $BUILD_MODE

FROM nginx:alpine
COPY infrastructure/nginx/default.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=10s --timeout=3s --retries=5 CMD wget -q -O /dev/null http://localhost/ || exit 1
```

В локальном режиме Vite на хосте (`npm run dev`), а compose поднимает этот же образ для проверки прод-пути «nginx → /api». Контейнеризованный dev-сервер сознательно не делаем: HMR через bind-mount не работает надёжно (особенно на Docker Desktop), а локальная разработка всё равно идёт через `.env.local` с адресом у хоста.

---

# 17. Nginx

Nginx должен обслуживать frontend и проксировать backend:

```text
/
/index.html
/assets/*
```

и:

```text
/api/*
    ↓
FastAPI:8000

/ws/*
    ↓
FastAPI:8000
```

Для WebSocket обязательно настроить Upgrade:

```text
Upgrade: websocket
Connection: Upgrade
```

Помимо этого `default.conf` обязан содержать:

| директива | зачем |
|---|---|
| `try_files $uri /index.html` | SPA-роутинг: прямой заход на `/join/ABCD` отдаёт приложение |
| `proxy_http_version 1.1` + `Upgrade`/`Connection` для `/ws` | иначе WebSocket не поднимется (браузер требует 101) |
| `proxy_read_timeout` длиннее серверного idle-timeout | nginx иначе обрывает соединение раньше приложения |
| `location /api/` с заголовками `Host`/`X-Forwarded-*` | приложение должно видеть реальный схемный host, а не имя сервиса compose |
| `client_max_body_size` небольшим (например `1m`) | payload'ы матча не нужны, лимит отсекает случайную загрузку |
| `index.html` без кэша, `/assets/` с долгим | иначе после деплоя браузер держит старый бандл и ловит несовпадение хэшей |

Так как nginx отдаёт SPA и проксирует `/api` на одном хосте, в проде `VITE_API_BASE` пуст: браузер не делает кросс-доменный запрос, CORS не применяется, а `FRONTEND_URL` и `CORS_ALLOW_ORIGINS` совпадают (§14.4).

---

# 18. GitHub Actions

В GitHub:

```text
.github/
└── workflows/
    ├── backend-ci.yml
    ├── frontend-ci.yml
    └── docker.yml
```

### Backend CI

Пайплайн:

```text
checkout
   ↓
setup Python
   ↓
install dependencies
   ↓
ruff
   ↓
mypy
   ↓
pytest
   ↓
coverage
```

Например:

```text
pytest --cov=src --cov-fail-under=60
```

Это соответствует вашему NFR-04.

Отдельно в этом же пайплайне выполняется проверка правил слоёв (§4.2, правило 10):
тест на импорты, который падает при `v1 → v2`, `v1/http → v1/ws` и при импорте
`presentation/*` из `domain`/`application`. Без него структура presentation
остаётся договорённостью, которую рано или поздно нарушит первый же
рефакторинг.

### Frontend CI

```text
checkout
   ↓
Node
   ↓
npm ci
   ↓
lint
   ↓
typecheck
   ↓
test
   ↓
build
```

### Docker CI

После успешных тестов:

```text
docker compose config -q                     # оба compose-файла валидны
docker build -f backend/Dockerfile backend   # context = backend
docker build -f frontend/Dockerfile .        # context = корень monorepo (§16)
docker compose build
```

Первой строкой идёт `docker compose config -q`: опечатка в `depends_on` или
`healthcheck` иначе обнаруживается только при запуске стенда.

Для production можно дополнительно:

```text
GitHub Actions
      ↓
build images
      ↓
GitHub Container Registry
      ↓
deploy server
```

Образы публикуются без секретов: `.env*` и `certs/` в контекст сборки не
попадают (§14.5), поэтому в registry нет ни паролей, ни приватного ключа —
значения подставляются на хосте из Docker secrets.

---

# 19. Порядок разработки Backend

Здесь особенно важно не начинать сразу с WebSocket.

## Этап 1 — создать backend skeleton

Создать:

```text
FastAPI
src/
domain/
application/
infrastructure/
presentation/
    errors.py
    health.py
    schemas/              # уровень 1: общий для всех версий и транспортов
    dependencies/         # уровень 1: общий для всех версий и транспортов
    v1/                   # уровень 2: граница версии
        router.py         # единственный владелец префикса /v1
        schemas/          # уровень 2: контракт v1, общий для REST и WS
        dependencies/     # уровень 2: смысл v1
        http/             # уровень 3: транспорт REST
            router.py
            schemas/
            dependencies/
            auth.py
            rooms.py
            leaderboard.py
        ws/               # уровень 3: транспорт WebSocket
            router.py
            schemas/
            dependencies/
            handlers.py
tests/
```

Порядок папок в presentation зафиксирован в §4.2: версия снаружи, транспорт
внутри, общие части — на соответствующем уровне обмена. На этом этапе создаются
только роутеры-скелеты; `presentation/dependencies/` наполняется провайдером
сессии БД (этап 3) и гостевой аутентификацией (этап 8), `v1/http/*.py` — на
этапах 8–10, `v1/schemas/` — на этапе 8, `v1/ws/handlers.py` и `v1/ws/schemas/` —
на этапах 11–12.

На этом этапе приложение просто должно запускаться:

```bash
uvicorn src.app.main:app --reload
```

Проверка:

```text
GET /health/live    → 200 OK   (процесс жив, ничего внешнего не проверяет)
GET /health/ready   → 200 OK   (БД и Redis отвечают; до них — 503, contract §1.1)
```

---

## Этап 2 — Configuration

Создать:

```text
core/config.py
```

Конфигурация через environment (реализовано в `core/config.py`; полный перечень с примерами — `backend/.env.local.example` и `backend/.env.prod.example`; как выбирается режим — §14.2):

```text
# приложение и запуск
PROJECT_TITLE, PROJECT_DESCRIPTION, PROJECT_VERSION, DEBUG
RUN_HOST, RUN_PORT, LOG_LEVEL

# API и CORS
API_PREFIX, API_V1_PREFIX
CORS_ALLOW_ORIGINS, CORS_ALLOW_CREDENTIALS, CORS_ALLOW_METHODS, CORS_ALLOW_HEADERS
FRONTEND_URL                     # хост для share_url (contract §1.4)

# PostgreSQL / Redis (части собираются в URL внутри config)
POSTGRES_HOST, POSTGRES_PORT, POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB
REDIS_HOST, REDIS_PORT, REDIS_USER, REDIS_PASSWORD, REDIS_DB

# JWT: RS256, асимметричная подпись
JWT_ALGORITHM=RS256
JWT_KEYS_DIR=certs
JWT_PRIVATE_KEY_FILENAME=jwt_private.pem
JWT_PUBLIC_KEY_FILENAME=jwt_public.pem
JWT_TTL_SECONDS=900
JWT_ISSUER, JWT_AUDIENCE, JWT_LEEWAY_SECONDS

# WebRTC: STUN/TURN (contract §1.8)
TURN_ENABLED, TURN_STATIC_AUTH_SECRET, TURN_URLS, STUN_URLS, TURN_TTL
```

Никаких секретов в Git: `.env`, `.env.*` (кроме `.env.local.example` и `.env.prod.example`) и `certs/*` (кроме `.gitkeep`) перечислены в `.gitignore`.

**JWT: почему RS256 и что нужно фронтенду.** Вместо одного симметричного `JWT_SECRET` используется пара ключей RSA:

- `certs/jwt_private.pem` — подписывает токены, хранится **только на backend** (в проде приходит из секретов и монтируется файлом);
- `certs/jwt_public.pem` — проверяет подпись; публиковать безопасно.

Пара создаётся скриптом `scripts/generate_keys.py` (или `scripts/generate_keys.sh`). Алгоритм фиксируется на обеих сторонах (`algorithms=["RS256"]`), поэтому токены с `alg: none`/`HS256` отклоняются до проверки подписи.

**Фронтенду не нужен ни один из ключей.** Клиент не верифицирует подпись: он получает токен в `POST /api/v1/auth/guest`, хранит его как непрозрачную строку и возвращает в `Authorization: Bearer <JWT>` (REST) или `?token=<JWT>` (WS). Подпись защищает сервер от подделки токена, а не клиента; приватный ключ в клиентском бандле означал бы полную компрометацию. Публичный ключ понадобится вне backend только отдельному сервису-верификатору (v2, JWKS) — и тогда ему отдают **только** `jwt_public.pem`. Подробности — `docs/api-contract.md` §0.4 и §1.9.6.

> Отличие от прежней формулировки этого этапа: `JWT_SECRET` заменён на `JWT_KEYS_DIR` + `JWT_PRIVATE_KEY_FILENAME`/`JWT_PUBLIC_KEY_FILENAME` (единый контракт для путей к ключам); `TURN_SERVER_URL`/`TURN_USERNAME`/`TURN_PASSWORD` — на `TURN_STATIC_AUTH_SECRET`/`TURN_URLS`/`STUN_URLS`/`TURN_TTL`, потому что coturn проверяет короткоживущие HMAC-credentials по общему секрету, а не статичный логин/пароль (contract §1.8).
>
> Старые имена (`JWT_SECRET`, `JWT_PRIVATE_KEY_PATH`, `TURN_SERVER_URL`) не поддерживаются, но **не падают на старте**: в `SettingsConfigDict` стоит `extra="ignore"`, поэтому неизвестный ключ молча игнорируется и остаётся на своём default. Следствие: опечатка в имени (например, `TURN_STATIC_AUTH_SECRT`) даёт пустое значение и ошибку только там, где значение реально используется, — то есть 500 на гостевом входе или отказ TURN, а не внятный отказ конфигурации при старте. Поэтому имена из блока выше нужно сверять с `backend/.env.*.example`, а не с памятью; если такой класс ошибок стоит ловить на старте, это отдельное решение — `extra="forbid"` в `core/config.py`.

---

## Этап 3 — PostgreSQL + SQLAlchemy async

Сделать:

```text
database/base.py
database/session.py
```

Создать:

```text
AsyncEngine
AsyncSession
async_sessionmaker
```

Добавить PostgreSQL в Docker Compose.

Проверка:

```text
FastAPI
   ↓
AsyncSession
   ↓
PostgreSQL
```

---

## Этап 4 — Alembic

Подключить:

```text
alembic
```

Настроить async migrations.

Создать первую migration:

```text
001_create_players
```

Проверить:

```bash
alembic upgrade head
```

и:

```bash
alembic downgrade -1
```

---

## Этап 5 — Domain Player

Создать:

```text
Player
```

и бизнес-правила:

```text
username
wins
losses
```

Здесь пока нет:

```text
FastAPI
SQLAlchemy
PostgreSQL
```

---

## Этап 6 — Ports (Repository interfaces)

В Application (`application/ports/`) — только протоколы; реализации — в Infrastructure. Полный каталог с методами и статусом — `use-case-coverage.md` §5.1.

```python
class PlayerRepository(Protocol):
    async def find_by_username(self, username: Username) -> PlayerRecord | None: ...
    async def find_by_id(self, player_id: PlayerId) -> PlayerRecord | None: ...
    async def create(self, player: Player) -> PlayerRecord: ...
    async def update_stats(
        self, player_id: PlayerId, *, wins_delta: int, losses_delta: int
    ) -> None: ...

class RoomRepository(Protocol):
    async def find_by_code(self, code: RoomCode) -> RoomRecord | None: ...
    async def find_active_by_player(self, player_id: PlayerId) -> RoomRecord | None: ...
    async def create(self, room: Room) -> RoomRecord: ...
    async def save(self, room: Room) -> RoomRecord: ...
    async def find_expired(self, now: datetime) -> list[RoomRecord]: ...
    async def delete(self, code: RoomCode) -> None: ...

class RateLimiter(Protocol):
    async def check(self, key: str, *, limit: int, window_sec: int) -> bool: ...

class Clock(Protocol):
    def now(self) -> datetime: ...

class CodeGenerator(Protocol):
    def next_code(self) -> RoomCode: ...

class TokenService(Protocol):
    def issue(self, *, player_id: PlayerId, username: Username) -> str: ...
    def decode(self, token: str) -> object: ...
```

Порты `leaderboard_repository`, `match_repository`, `match_store`, `realtime_gateway`, `connection_registry` и `RoomRepository` (включая `save` и `find_expired(now)`) — **заведены** (см. `use-case-coverage.md` §5.1). Порт `find_expired` возвращает `RoomRecord`, а не агрегат: см. §5 `ExpireIdleRoomsUseCase`. Статус use case'ов — `use-case-coverage.md` §1.

`RoomRepository.create` атомарен: уникальность активного кода и одну активную комнату на игрока обеспечивает реализация репозитория, а не предварительные чтения use case.

Это очень важная часть Clean Architecture.

Application говорит:

> Мне нужен PlayerRepository.

Но Application не знает:

> Это PostgreSQL.

---

## Этап 7 — SQLAlchemy repository

В Infrastructure:

```text
PlayerRepository
        ↓
SQLAlchemy
        ↓
PostgreSQL
```

То есть порт (interface) остаётся в Application (`application/ports/`), а реализация находится в Infrastructure.

---

## Этап 8 — Guest authentication

Реализовать:

```http
POST /api/v1/auth/guest
```

Flow:

```text
username
   ↓
CreateGuestPlayerUseCase
   ↓
PlayerRepository
   ↓
PostgreSQL
   ↓
token
```

Это реализует FR-01.

---

## Этап 9 — Room domain

Создать:

```text
Room
PlayerConnection
RoomStatus
```

Состояния:

```text
WAITING
RUNNING
FINISHED
```

Для MVP:

```text
max_players = 2
```

---

## Этап 10 — Create Room

Создать:

```http
POST /api/v1/rooms
```

Flow:

```text
HTTP
 ↓
CreateRoomUseCase
 ↓
Room entity
 ↓
RoomManager
 ↓
room_code
```

---

## Этап 11 — WebSocket connection manager

Создать:

```text
ConnectionManager
RoomManager
```

Они отвечают только за realtime connections.

Например:

```python
rooms: dict[str, RoomSession]
```

---

## Этап 12 — Join Room через WebSocket

Flow:

```text
Browser
   │
   │ WebSocket
   ▼
FastAPI
   │
   ▼
JoinRoomUseCase
   │
   ▼
Room
```

Проверить:

```text
Player 1 joins
Player 2 joins
Player 3 rejected
```

---

## Этап 13 — Game domain

Теперь только после комнат создать:

```text
Potato
Position
Velocity
PlayerCursor
GameState
Match
```

Например:

```text
GameState
├── players
├── potato
├── score
├── status
└── remaining_time
```

---

## Этап 14 — Collision engine

Создать чистые unit tests:

```text
cursor + potato
       ↓
collision
       ↓
new velocity
```

Тестировать:

```text
no collision
collision
edge collision
high velocity
opposite direction
```

Столкновение и вектор отскока закрываются unit-тестами: FR-08 (детекция столкновения) и FR-07 (отскок по углу и скорости).

---

## Этап 15 — Тик матча

Реализовать в агрегате `Match` метод `tick(dt, *, now)`. Он должен:

```text
1. Получить input игроков
2. Обновить physics
3. Проверить collision
4. Проверить goal
5. Изменить score
6. Проверить конец игры
7. Вернуть доменные события для broadcast
```

---

## Этап 16 — cursor_move

Клиент отправляет:

```json
{
    "type": "cursor_move",
    "x": 0.45,
    "y": 0.50
}
```

Backend проверяет:

```text
x ∈ [0, 1]
y ∈ [0, 1]
```

и максимальную скорость перемещения.

Это одновременно решает часть проблемы cheating, указанной в R-10.

---

## Этап 17 — Score

Добавить:

```text
score update
```

Например:

```text
potato enters enemy zone
        ↓
score +1
        ↓
broadcast
```

Это соответствует FR-09.

---

## Этап 18 — Finish Match

При:

```text
timer = 0
```

или другом условии завершения:

```text
Match.tick (timer = 0)
   ↓
FinishMatchUseCase
   ↓
calculate winner
   ↓
save match
   ↓
update player statistics
   ↓
broadcast match_finished
```

### Правило определения результата

Победитель определяется по счёту на момент `timer = 0`. Отдельно фиксируется случай равного счёта:

```text
timer = 0
   ↓
compare scores
   ↓
score A != score B ──→ winner: winner_id = A или B, wins++ / losses++
   │
score A == score B ──→ draw (ничья): winner_id = NULL, wins / losses без изменений
   ↓
save match
   ↓
broadcast match_finished
```

Ничья — штатный исход матча, а не ошибка:

```text
matches.winner_id: UUID | NULL        # NULL → ничья
match_finished { "result": "win" | "draw", "winner_id": ..., "score": {...} }
```

Овертайм не реализуется: при равном счёте по истечении таймера матч завершается ничьёй.

---

## Этап 19 — Persist match

Создать:

```text
matches
match_players
```

При завершении:

```text
in-memory GameState
        ↓
FinishMatchUseCase
        ↓
PostgreSQL
```

Realtime state не нужно постоянно писать в PostgreSQL.

Не нужно делать:

```text
60 game ticks/sec
       ↓
60 SQL INSERT/UPDATE
```

Это плохая архитектура.

В БД сохраняется **результат матча**, а не каждый tick.

---

## Этап 20 — Leaderboard

После persistence:

```http
GET /api/v1/leaderboard
```

Flow:

```text
HTTP
 ↓
GetLeaderboardUseCase
 ↓
LeaderboardRepository
 ↓
PostgreSQL
```

FR-12 требует TOP-100.

---

## Этап 21 — Disconnect handling

Обязательно реализовать:

```text
WebSocket disconnect
       ↓
detect player
       ↓
heartbeat timeout
       ↓
finish / abort match
       ↓
notify opponent
```

Это соответствует FR-13 и риску ragequit R-09. 
---

## Этап 22 — WebRTC signaling

Только после того, как сама игра работает.

WebSocket добавляет:

```text
webrtc_offer
webrtc_answer
ice_candidate
```

Application проверяет membership sender/target в одной комнате, затем
FastAPI/gateway только пересылает signaling messages. SDP и ICE не
сохраняются и не логируются.

Видео:

```text
Browser A
    ║
    ║ WebRTC
    ║
Browser B
```

---

## Этап 23 — TURN

Добавить:

```text
coturn
```

Проверить сценарии:

```text
STUN → P2P
TURN → relay
```

Это один из ключевых технических рисков проекта.

---

## Этап 24 — Rate limiting / anti-cheat

Полная таблица лимитов и формы 429/4429 — `api-contract.md` §0.6. Здесь — как это устроено в коде.

| Действие | Лимит | Ключ | Конфиг | При превышении |
|---|---|---|---|---|
| `POST /auth/guest` | 10 / 60 с | client IP | `GAME_GUEST_AUTH_PER_MINUTE` | 429 `TOO_MANY_REQUESTS` |
| `POST /rooms` | 5 / 60 с | `player_id` | `GAME_ROOMS_PER_MINUTE` | 429 |
| `GET /rooms/{code}` | 30 / 60 с | client IP | `GAME_ROOM_LOOKUP_PER_MINUTE` | 429 |
| WS `join_room` | 10 / 60 с | `player_id` | `GAME_JOIN_ROOM_PER_MINUTE` | error + close `4429` |
| WS `cursor_move` | 120 / 1 с | `player_id` + `match_id` | `GAME_CURSOR_RATE_LIMIT` | лишние сэмплы дропаются; ≥2× 5 с → error + close `4429` |
| WS malformed frame | 10 / 60 с | `player_id` | `GAME_MALFORMED_FRAME_LIMIT` / `GAME_MALFORMED_FRAME_WINDOW` | error + close `4429` |

Анти-чит курсора дополнительно проверяет:

```text
coordinate range      x/y ∈ [0,1]
maximum movement speed  > cursor_max_speed → TELEPORT, sample ignored
room membership       player_id в комнате
player ownership      player_id из JWT, не из кадра
message frequency     cursor_rate_limit
```

Реализация лимитера: Redis `INCR` + `EXPIRE` по ключу `rate:{action}:{identity}` (фиксированное окно). `RateLimiter.check` — bare-gate для мест, которым достаточно `bool`; `consume` возвращает решение вместе с точным `retry_after_sec`, его используют REST- и WS-пути, чтобы не подменять остаток окна консервативной верхней границей. При недоступном Redis readiness отдаёт 503; лимитер не должен молча пропускать трафик, если зависимость обязательна для матча.

Порядок проверок: аутентификация → существование игрока → rate limit → бизнес-правило. 429 не маскирует 401.

---

## Этап 25 — Integration tests

Проверить полный backend flow:

```text
guest login
     ↓
create room
     ↓
join room
     ↓
connect second player
     ↓
start match
     ↓
cursor movement
     ↓
collision
     ↓
score
     ↓
finish
     ↓
save match
     ↓
leaderboard
```

---

## Этап 26 — Load testing

После работающего game loop.

Тестировать:

```text
10 rooms
20 players
60 ticks/sec
WebSocket traffic
CPU
RAM
latency
```

Особенно:

```text
average tick
p95 tick
disconnect rate
```

Это непосредственно связано с вашим NFR-01 (tick/комнаты) и обработкой дисконнектов (FR-13).

---

# 20. Что должно попасть в MVP Backend

В первую версию backend я бы включил только:

```text
✅ FastAPI
✅ async/await
✅ PostgreSQL
✅ SQLAlchemy async
✅ Alembic
✅ Redis
✅ REST API
✅ WebSocket
✅ guest authentication
✅ RS256 JWT (приватный ключ на backend, публичный для проверки)
✅ rooms
✅ 1v1
✅ authoritative game loop
✅ collision engine
✅ score
✅ match persistence
✅ leaderboard
✅ disconnect handling
✅ rate limiting
✅ WebRTC signaling
✅ TURN/coturn
✅ unit tests
✅ integration tests
✅ Docker
✅ GitHub Actions
```

А пока оставить за пределами v1:

```text
❌ Daily quests
❌ Coins
❌ avatars shop
❌ N > 2
❌ complex authentication
❌ RabbitMQ
❌ Celery / Taskiq
❌ microservices
```

Это хорошо совпадает с вашим разделением MVP и последующих функций: daily quests, N>2 и аватары в исходном документе отнесены к более поздним версиям.

# 21. Итоговая зависимость компонентов

Самая важная схема backend:

```text
                    PRESENTATION
                         │
             ┌───────────┴───────────┐
             │                       │
           REST                  WebSocket
             │                       │
             └───────────┬───────────┘
                         ▼
                    APPLICATION
                         │
                  Use Cases
                         │
                         ▼
                      DOMAIN
                         │
              ┌──────────┼──────────┐
              │          │          │
           Player      Room       Match
              │          │          │
              └──────────┼──────────┘
                         │
                         ▼
                   INFRASTRUCTURE
                         │
            ┌────────────┼─────────────┬──────────────┐
            │            │             │              │
       PostgreSQL      Redis         coturn      RS256 keys
       SQLAlchemy                               (certs/*.pem)
```

Внутри presentation та же картина: версия — внешняя граница, внутри неё два
независимых транспорта, соединённые через общие уровни `v1/schemas/` и
`v1/dependencies/`, а через корень presentation — ещё и неверсионированные
общие части (§4.2):

```text
                    PRESENTATION
                          │
                 ┌────────┴────────┐
                 │                 │
              v1/http/          v1/ws/        транспорты (не видят друг друга)
                 │                 │
        ┌────────┴────────┐        │
        │                 │        │
   v1/schemas/   v1/dependencies/ ─┘   контракт версии, общий для обоих
        │                 │
        └────────┬────────┘
                 │
     schemas/ · dependencies/ · errors.py    общий уровень, вне версий
                 │
                 ▼
           APPLICATION
```

Главный принцип:

> **FastAPI — это вход в систему, а не сама бизнес-логика.**

Например, нельзя делать всё прямо в:

```python
@router.websocket(...)
async def websocket(...)
```

Вместо этого:

```text
WebSocket handler
       ↓
Use Case
       ↓
Domain (`Match`)
```

и:

```text
Use Case
       ↓
Repository port (application/ports/)
       ↓
SQLAlchemy repository
       ↓
PostgreSQL
```

Такой вариант оставляет архитектуру достаточно простой для учебного проекта, но одновременно показывает настоящие практики **FastAPI + async SQLAlchemy + Alembic + WebSocket + Redis + Clean Architecture + Docker + CI/CD**.
