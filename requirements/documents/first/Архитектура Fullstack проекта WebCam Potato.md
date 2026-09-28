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
│   └── coturn/                  # TURN server
│
├── .github/
│   └── workflows/
│       ├── backend-ci.yml
│       ├── frontend-ci.yml
│       └── docker.yml
│
├── docker-compose.yml
├── docker-compose.prod.yml
├── .env.example
├── .gitignore
└── README.md
```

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

Важный момент: **видео с камеры не проходит через FastAPI**. FastAPI только участвует в signaling, после чего браузеры устанавливают P2P-соединение. Это соответствует вашему требованию NFR-10.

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
Game Engine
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
│       │   │   ├── player.py
│       │   │   ├── room.py
│       │   │   ├── match.py
│       │   │   └── potato.py
│       │   │
│       │   ├── value_objects/
│       │   │   ├── player_id.py
│       │   │   ├── room_code.py
│       │   │   ├── position.py
│       │   │   └── velocity.py
│       │   │
│       │   ├── services/
│       │   │   ├── collision.py
│       │   │   └── game_engine.py
│       │   │
│       │   ├── repositories/
│       │   │   ├── player_repository.py
│       │   │   ├── match_repository.py
│       │   │   └── leaderboard_repository.py
│       │   │
│       │   └── exceptions.py
│       │
│       ├── application/
│       │   ├── dto/
│       │   │   ├── player.py
│       │   │   ├── room.py
│       │   │   └── match.py
│       │   │
│       │   └── use_cases/
│       │       ├── create_guest.py
│       │       ├── create_room.py
│       │       ├── join_room.py
│       │       ├── start_match.py
│       │       ├── process_cursor_move.py
│       │       ├── finish_match.py
│       │       └── get_leaderboard.py
│       │
│       ├── infrastructure/
│       │   ├── database/
│       │   │   ├── models/
│       │   │   │   ├── player.py
│       │   │   │   ├── match.py
│       │   │   │   └── match_player.py
│       │   │   │
│       │   │   ├── base.py
│       │   │   ├── session.py
│       │   │   └── repositories/
│       │   │       ├── player.py
│       │   │       ├── match.py
│       │   │       └── leaderboard.py
│       │   │
│       │   ├── redis/
│       │   │   ├── client.py
│       │   │   └── repositories/
│       │   │
│       │   └── realtime/
│       │       ├── connection_manager.py
│       │       └── room_manager.py
│       │
│       └── presentation/
│           ├── http/
│           │   ├── dependencies.py
│           │   ├── router.py
│           │   │
│           │   └── v1/
│           │       ├── auth.py
│           │       ├── rooms.py
│           │       └── leaderboard.py
│           │
│           └── websocket/
│               ├── router.py
│               ├── handlers.py
│               └── schemas.py
│
├── tests/
│   ├── unit/
│   │   ├── domain/
│   │   └── application/
│   │
│   ├── integration/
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
└── .env.example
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

А `GameEngine`:

```python
class GameEngine:

    def update(
        self,
        game_state: GameState,
        delta_time: float,
    ) -> GameState:
        ...
```

Здесь нет FastAPI и SQLAlchemy.

### Application

Application отвечает на вопрос:

> Что система должна сделать?

Например:

```text
CreateGuestPlayer
CreateRoom
JoinRoom
StartMatch
ProcessCursorMove
FinishMatch
GetLeaderboard
```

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

Presentation отвечает:

> Как внешний мир обращается к системе?

Например:

```text
POST /api/v1/players/guest
GET  /api/v1/leaderboard
POST /api/v1/rooms

WebSocket /api/v1/ws/{room_code}
```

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
status
started_at
finished_at
winner_id     # NULL → ничья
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

В вашем документе сейчас есть небольшая спецификацию, которую желательно зафиксировать перед реализацией: FR-10 говорит о leaderboard, отсортированном по **MMR**, а MVP в аналитическом разделе описывает TOP-100 по **количеству побед**. 
Для backend это важно, потому что это будут разные модели и правила расчёта.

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
    "x": 0.45,
    "y": 0.72
}
```

Сервер отправляет:

```json
{
    "type": "game_state",
    "timestamp": 123456789,
    "players": [...],
    "potato": {
        "x": 0.51,
        "y": 0.42
    },
    "score": {
        "player_1": 2,
        "player_2": 1
    }
}
```

Основные события:

```text
Client → Server

join_room
ready
cursor_move
ping
leave_room
```

```text
Server → Client

room_joined
player_joined
player_left
game_started
game_state
score_updated
match_finished
error
```

Это соответствует описанным в исходной спецификации событиям `join_room`, `cursor_move`, `game_tick` и `quest_updated`; для MVP квестовую часть можно пока исключить.

---

# 10. Game Loop

Это центральная часть backend.

```text
Room
 │
 └── GameLoop
       │
       ├── receive player input
       │
       ├── update physics
       │
       ├── collision detection
       │
       ├── update score
       │
       └── broadcast state
```

Например:

```python
class GameLoop:

    async def run(self) -> None:
        while self.running:
            start = time.monotonic()

            self.engine.update(self.state)

            await self.broadcast_state()

            elapsed = time.monotonic() - start
            await asyncio.sleep(
                max(0, self.tick_interval - elapsed)
            )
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

python-jose
passlib/bcrypt
```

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

# 14. Docker

Корень проекта:

```text
docker-compose.yml
```

Сервисы MVP:

```yaml
services:

  web:
    build:
      context: ./frontend

  api:
    build:
      context: ./backend

  postgres:
    image: postgres

  redis:
    image: redis

  coturn:
    image: coturn/coturn
```

Итог:

```text
docker compose up --build
```

запускает всю систему.

---

# 15. Backend Dockerfile

Использовать multi-stage не обязательно для backend, достаточно:

```dockerfile
FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml .

RUN pip install --no-cache-dir .

COPY src ./src

CMD ["uvicorn", "src.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

Для production лучше отделить установку зависимостей от runtime image.

---

# 16. Frontend Dockerfile

Типовая схема:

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

То есть:

```dockerfile
FROM node:22 AS build

WORKDIR /app

COPY package*.json ./
RUN npm ci

COPY .. .
RUN npm run build


FROM nginx:alpine

COPY --from=build /app/dist /usr/share/nginx/html
```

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

Это соответствует вашему NFR-07.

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
docker build backend
docker build frontend
docker compose build
```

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
tests/
```

На этом этапе приложение просто должно запускаться:

```bash
uvicorn src.app.main:app --reload
```

Проверка:

```text
GET /health
→ 200 OK
```

---

## Этап 2 — Configuration

Создать:

```text
core/config.py
```

Конфигурация через environment:

```text
DATABASE_URL
REDIS_URL
JWT_SECRET
TURN_SERVER_URL
TURN_USERNAME
TURN_PASSWORD
```

Никаких секретов в Git.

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

## Этап 6 — Repository interfaces

В Domain:

```python
class PlayerRepository(Protocol):

    async def get_by_id(
        self,
        player_id: UUID,
    ) -> Player | None:
        ...

    async def create(
        self,
        player: Player,
    ) -> Player:
        ...
```

Это очень важная часть Clean Architecture.

Domain говорит:

> Мне нужен PlayerRepository.

Но Domain не знает:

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

То есть interface остаётся в Domain, а реализация находится в Infrastructure.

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
GameEngine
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

FR-07 прямо предусматривает unit-тестирование столкновения.

---

## Этап 15 — Game Loop

Создать:

```text
GameLoop
```

Он должен:

```text
1. Получить input игроков
2. Обновить physics
3. Проверить collision
4. Проверить goal
5. Изменить score
6. Проверить конец игры
7. Broadcast GameState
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

Это одновременно решает часть проблемы cheating, указанной в R-11.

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

Это соответствует FR-08.

---

## Этап 18 — Finish Match

При:

```text
timer = 0
```

или другом условии завершения:

```text
GameLoop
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

FR-10 требует TOP-100.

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

Это соответствует NFR-09 и риску ragequit R-10. 
---

## Этап 22 — WebRTC signaling

Только после того, как сама игра работает.

WebSocket добавляет:

```text
webrtc_offer
webrtc_answer
ice_candidate
```

FastAPI только пересылает signaling messages.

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

Для:

```text
cursor_move
join_room
create_room
```

проверять:

```text
message frequency
coordinate range
maximum movement speed
room membership
player ownership
```

Redis можно использовать для rate limiting.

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

Это непосредственно связано с вашим NFR-01 и NFR-04.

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
           Player      Room       Game
                                  Engine
              │          │          │
              └──────────┼──────────┘
                         │
                         ▼
                   INFRASTRUCTURE
                         │
            ┌────────────┼─────────────┐
            │            │             │
       PostgreSQL      Redis         coturn
       SQLAlchemy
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
Game Engine
       ↓
Domain
```

и:

```text
Use Case
       ↓
Repository interface
       ↓
SQLAlchemy repository
       ↓
PostgreSQL
```

Такой вариант оставляет архитектуру достаточно простой для учебного проекта, но одновременно показывает настоящие практики **FastAPI + async SQLAlchemy + Alembic + WebSocket + Redis + Clean Architecture + Docker + CI/CD**.