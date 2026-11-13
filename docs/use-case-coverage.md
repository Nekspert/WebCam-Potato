# Матрица покрытия: use case ↔ требования и контракт

Документ связывает каждый use case с его источниками требований:

- `requirements/solutions/first/ЛАБ-1-отчёт.md` — US/FR/NFR (единая нумерация);
- `docs/api-contract.md` — §1 (REST), §2 (WS), §4 (константы), §5 (корнер-кейсы);
- `docs/game-rules.md` — правила геймплея, константы, порядок тика.

Сам список use case — в `docs/architecture.md` §4.

**Правило покрытия.** У каждого входа (REST/WS), у каждого серверного триггера (таймер, TTL, дедлайн) и у каждого корнер-кейса §5 есть ровно один владелец. Владельцем может быть не только use case, но и домен, presentation или infrastructure — тогда это указано явно. Если у требования нет владельца — это дырка в MVP.

---

## 1. Use case → источники

| Use case                   | Триггер                         | FR/NFR                | Контракт   | KC                                | Статус                                                                                               |
|----------------------------|---------------------------------|-----------------------|------------|-----------------------------------|------------------------------------------------------------------------------------------------------|
| `CreateGuestPlayerUseCase` | `POST /api/v1/auth/guest`       | FR-01                 | §1.2       | KC-A1…A3                          | реализован, тесты есть; лимит по IP                                                                  |
| `GetCurrentPlayerUseCase`  | `GET /api/v1/players/me`        | — (нужен §1.3)        | §1.3       | —                                 | реализован, тесты есть                                                                               |
| `CreateRoomUseCase`        | `POST /api/v1/rooms`            | FR-02                 | §1.4       | KC-R1, KC-R2                      | реализован, тесты есть                                                                               |
| `GetRoomUseCase`           | `GET /api/v1/rooms/{code}`      | FR-02                 | §1.5       | KC-R3                             | реализован, тесты есть; TTL на read-path, лимит по IP, optional auth                                 |
| `DeleteRoomUseCase`        | `DELETE /api/v1/rooms/{code}`   | FR-02                 | §1.6       | KC-R4                             | реализован, тесты есть; abort running через `FinishMatchUseCase` до `delete`, `close_room` последним, автостарт-дедлайн отменяется (§7)                             |
| `GetLeaderboardUseCase`    | `GET /api/v1/leaderboard`       | FR-12                 | §1.7       | KC-L1, KC-L2                      | реализован, тесты есть; adapter сортирует, use case ограничивает TOP-100 и добавляет rank |
| `GetRtcConfigUseCase`      | `GET /api/v1/rtc/config`        | FR-14                 | §1.8       | KC-W3                             | реализован, тесты есть; STUN всегда из config, TURN — short-lived HMAC credentials без persistence |
| `JoinRoomUseCase`          | `join_room`                     | FR-02, FR-15          | §2.3, §2.4 | KC-J1, KC-J2, KC-R5, KC-R7, KC-W2 | реализован, тесты есть; waiting-only, KC-J2-идемпотентность, running → `INVALID_ROOM_STATE` (reconnect), лимит через `consume` |
| `SetReadyUseCase`          | `ready` / `unready`             | FR-03, FR-20          | §2.3, §2.4 | KC-S1, KC-S2                      | реализован, тесты есть; домен валидирует WAITING/членство, дедлайн — через `StartScheduler`          |
| `LeaveRoomUseCase`         | `leave_room`                    | FR-13                 | §2.3, §2.4 | KC-D2                             | реализован, тесты есть; waiting → `player_left` + cancel автостарта, running → немедленный forfeit без grace, повтор — идемпотентный no-op |
| `ProcessCursorMoveUseCase` | `cursor_move`                   | FR-18 (фронт — FR-05) | §2.3, §0.6 | KC-M1…M4                          | реализован, тесты есть; hot-path из `match_store` без БД, `consume` для KC-M4, `Match.apply_cursor_input` для KC-M1…M3 |
| `RelayWebRtcSignalUseCase` | `webrtc_*` / `ice_candidate`    | FR-06, FR-14          | §2.3, §2.4 | KC-W4                             | реализован, тесты есть; sender и target обязаны быть разными участниками той же комнаты, `send_to` без хранения SDP/ICE |
| `HandleHeartbeatUseCase`   | фоновый sweep (`ping` — presentation: `touch`) | — (нужен R-09/KC-D1)  | §2.3, §11  | KC-D1                             | реализован, тесты есть; idle-sweep: `close(IDLE)` → `HandleDisconnect(timeout)`                                                                                                 |
| `StartMatchUseCase`        | 2× `ready` / дедлайн автостарта | FR-03, FR-04, FR-20   | §2.5       | KC-S1, KC-S3, KC-G1               | реализован, тесты есть; идемпотентный no-op при живом матче, `put` — арбитр гонки                     |
| `RunMatchLoopUseCase`      | тик 60 Гц                       | FR-06…FR-09, NFR-01   | §2.6       | KC-SC1…SC4, KC-SYNC1, KC-SYNC2    | реализован, тесты есть; один проход по снапшоту `match_store.list`, темп — lifespan                  |
| `FinishMatchUseCase`       | истёк таймер / forfeit / abort  | FR-10, FR-11          | §2.7       | KC-SC3, KC-D1, KC-D4              | реализован, тесты есть; идемпотентный claim через `MatchStore.remove`, aborted не сохраняется; комната → `finished` (`mark_finished`) до кадра |
| `ExpireIdleRoomsUseCase`   | TTL `waiting`-комнаты (фоновый) | — (нужен §1.4/KC-R6)  | §1.4       | KC-R6                             | реализован, тесты есть; снимок `find_expired` перепроверяется под `find_by_code_for_update`, `running`/`finished` не трогает                                                                                                 |
| `HandleDisconnectUseCase`  | WS-close / idle-timeout         | FR-13                 | §2.4       | KC-D1, KC-D4                      | реализован, тесты есть; waiting → снос участника + `player_left`, running → `player_disconnected` + grace-дедлайн, оба ушли → `aborted` + close(`server`); стейл-состояния молчаливы; `finished` удаляется, когда ушёл последний сокет |
| `HandleReconnectUseCase`   | `reconnect` (в окне grace)      | FR-19                 | §2.3, §2.4 | KC-D3, KC-SYNC1, KC-R7            | реализован, тесты есть; регистрация → `grace.cancel` → `match_resumed` всей комнате + `game_started`/`game_state` вернувшемуся; вытесненный сокет возвращается presentation |

**Статус** — на момент коммита docs: `реализован` — код и тесты есть; `WIP` — файл есть, поведение неполное; `план` — кода нет. `план` не означает «нет требования»: это очередь реализации, а не вычеркнутая функциональность.

---

## 2. Требования → владелец (проверка «всё покрыто»)

| Требование | Владелец |
|---|---|
| FR-01 гостевой вход | `CreateGuestPlayerUseCase` (+ `token_service`) |
| FR-02 создание комнаты и вход по коду | `CreateRoomUseCase`, `GetRoomUseCase`, `JoinRoomUseCase` |
| FR-03 автостарт ≤3 c | `SetReadyUseCase` → `StartMatchUseCase` |
| FR-04 арена 2 сектора | `StartMatchUseCase` (`game_started.geometry`) + **домен** |
| FR-05 камера → круглый курсор | **фронт** (+ приём позиции в `ProcessCursorMoveUseCase`) |
| FR-06 курсор и видео соперника | `RunMatchLoopUseCase` (курсор в `game_state`) + `RelayWebRtcSignalUseCase` (видео) |
| FR-07 отскок по углу и скорости | **домен** (`Match.tick`, `physics`), вызов из `RunMatchLoopUseCase` |
| FR-08 детекция столкновения | **домен**, вызов из `RunMatchLoopUseCase` |
| FR-09 счёт, гол, респавн, broadcast | `RunMatchLoopUseCase` + **домен** |
| FR-10 завершение по таймеру, победитель/ничья | `FinishMatchUseCase` |
| FR-11 сохранение результата | `FinishMatchUseCase` → `match_repository` + `player_repository.update_stats` |
| FR-12 лидерборд TOP-100 | `GetLeaderboardUseCase` |
| FR-13 дисконнект + уведомление | `HandleDisconnectUseCase` |
| FR-14 WebRTC-сигналинг | `RelayWebRtcSignalUseCase` + `GetRtcConfigUseCase` |
| FR-15 режим аватара | `JoinRoomUseCase` (`avatar_mode`); загрузка картинки — **v2** |
| FR-16 / FR-17 квесты и монеты | **v2** (вне MVP) |
| FR-18 анти-чит курсора | `ProcessCursorMoveUseCase` (+ `rate_limiter`) |
| FR-19 переподключение | `HandleReconnectUseCase` |
| FR-20 автостарт при 2× ready | `SetReadyUseCase` → `StartMatchUseCase` |
| FR-21 запрет подключения игрока | **won't-have** (сознательно вне v1) |
| NFR-01 60 Гц / ≥10 комнат | `RunMatchLoopUseCase` + архитектура (single worker, R-05) |
| NFR-02 TTI < 3 c | **фронт** (вне backend) |
| NFR-03 медиа не через сервер | `RelayWebRtcSignalUseCase`, `GetRtcConfigUseCase` (signaling-only) |
| NFR-04 JSON/REST + coverage | **presentation** / **тесты** (не use case) |
| NFR-05 API p95 < 300 мс | **presentation** / **тесты** (не use case) |
| NFR-06 Chrome ≥110 / Firefox ≥115 | **фронт** (вне backend) |
| NFR-07 персистентность | `FinishMatchUseCase` + `player_repository`, `match_repository` |

---

## 3. Контракт → владелец

| Источник | Владелец |
|---|---|
| §1.2 `POST /auth/guest` | `CreateGuestPlayerUseCase` |
| §1.3 `GET /players/me` | `GetCurrentPlayerUseCase` |
| §1.4 `POST /rooms` | `CreateRoomUseCase` |
| §1.5 `GET /rooms/{code}` | `GetRoomUseCase` |
| §1.6 `DELETE /rooms/{code}` | `DeleteRoomUseCase` |
| §1.7 `GET /leaderboard` | `GetLeaderboardUseCase` |
| §1.8 `GET /rtc/config` | `GetRtcConfigUseCase` |
| §2.3 `join_room` | `JoinRoomUseCase` |
| §2.3 `ready` / `unready` | `SetReadyUseCase` |
| §2.3 `cursor_move` | `ProcessCursorMoveUseCase` |
| §2.3 `ping` | presentation: `connection_registry.touch` на любой входящий кадр (use case не нужен) |
| §2.3 `webrtc_offer` / `webrtc_answer` / `ice_candidate` | `RelayWebRtcSignalUseCase` |
| §2.3 `leave_room` | `LeaveRoomUseCase` |
| §2.3 `reconnect` | `HandleReconnectUseCase` |
| §2.4 `room_joined`, `player_joined` | `JoinRoomUseCase` |
| §2.4 `player_left` | `LeaveRoomUseCase`, `HandleDisconnectUseCase` |
| §2.4 `ready_changed` | `SetReadyUseCase` |
| §2.4 `game_started` | `StartMatchUseCase` |
| §2.4 `game_state`, `goal_scored`, `respawn` | `RunMatchLoopUseCase` |
| §2.4 `match_finished` | `FinishMatchUseCase` |
| §2.4 `player_disconnected` | `HandleDisconnectUseCase` |
| §2.4 `match_resumed` | `HandleReconnectUseCase` |
| §2.4 `room_closed` | `DeleteRoomUseCase` (`host_deleted`), `ExpireIdleRoomsUseCase` (`timeout`), `HandleDisconnectUseCase` (`server`) |
| §2.4 `error` | **presentation** (маппинг ошибок) |

Сервер → клиент кадры — это **выходы** use case, а не отдельные use case.

---

## 4. Корнер-кейсы §5 → владелец

| KC | Владелец |
|---|---|
| KC-A1…A3 (ник, повторный вход) | `CreateGuestPlayerUseCase` |
| KC-A4…A6 (токен в query, подпись, ключи) | **presentation / infrastructure** |
| KC-R1, KC-R2 | `CreateRoomUseCase` |
| KC-R3 | `GetRoomUseCase`, `JoinRoomUseCase` |
| KC-R4 | `DeleteRoomUseCase`, `ExpireIdleRoomsUseCase` |
| KC-R5 (третий игрок) | `JoinRoomUseCase` |
| KC-R6 (TTL `waiting`-комнаты) | `ExpireIdleRoomsUseCase` + read-path `GetRoomUseCase`/`JoinRoomUseCase` |
| KC-R7 (join в running/finished) | `JoinRoomUseCase` |
| KC-J1 | `JoinRoomUseCase` |
| KC-J2 (идемпотентный rejoin) | `JoinRoomUseCase` |
| KC-S1, KC-S2 | `SetReadyUseCase` + `StartMatchUseCase` |
| KC-S3 | `HandleDisconnectUseCase` (`waiting`) |
| KC-M1…M4 | `ProcessCursorMoveUseCase` (+ `rate_limiter`; close `4429` — presentation) |
| KC-G1, KC-G2 | `StartMatchUseCase` (geometry) + **домен** |
| KC-C1…C4 | **домен** (`physics`) |
| KC-SC1, KC-SC2 | **домен** (`Match.tick`) |
| KC-SC3 | `FinishMatchUseCase` + **домен** |
| KC-SC4 | **домен** (порядок тика) |
| KC-D1 | `HandleDisconnectUseCase` (+ `HandleHeartbeatUseCase` для idle) |
| KC-D2 | `LeaveRoomUseCase` |
| KC-D3 | `HandleReconnectUseCase` |
| KC-D4 | `HandleDisconnectUseCase` → `FinishMatchUseCase` (`aborted`) |
| KC-L1, KC-L2 | `GetLeaderboardUseCase` |
| KC-W1…W3 | `GetRtcConfigUseCase`, `JoinRoomUseCase` + **фронт** |
| KC-W4 | `RelayWebRtcSignalUseCase` |
| KC-SYNC1, KC-SYNC2 | `RunMatchLoopUseCase` (`seq`, `t`) + `HandleReconnectUseCase` |

---

## 5. Порты по use case

| Use case                   | Порты (методы)                                                                                                                                                                                              | Статус                                                                                    |
|----------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------|
| `CreateGuestPlayerUseCase` | `player_repository.find_by_username/create`, `token_service.issue`, `rate_limiter.check` (IP)                                                                                                               | реализован, тесты есть                                                                    |
| `GetCurrentPlayerUseCase`  | `player_repository.find_by_id`, `room_repository.find_active_by_player`                                                                                                                                     | реализован, тесты есть                                                                    |
| `CreateRoomUseCase`        | `room_repository.find_by_code/find_active_by_player/create`, `player_repository.find_by_id`, `code_generator.next_code`, `clock.now`, `rate_limiter.check`                                                  | реализован, тесты есть                                                                    |
| `GetRoomUseCase`           | `room_repository.find_by_code`, `clock.now` (TTL), `rate_limiter.check` (IP)                                                                                                                                | реализован, тесты есть                                                                    |
| `DeleteRoomUseCase`        | `player_repository.find_by_id`, `room_repository.find_by_code_for_update/delete`, `clock.now` (TTL только для `waiting`), `realtime_gateway.close_room`, `start_scheduler.cancel`; `FinishMatchUseCase` только при `running`, строго до `delete` | реализован, тесты есть; решение принимается под блокировкой комнаты, а не по чтению |
| `GetLeaderboardUseCase`    | `leaderboard_repository.top(limit=100)`                                                                                                                                                                      | реализован, тесты есть; rank — application DTO, сортировка — adapter                  |
| `GetRtcConfigUseCase`      | `clock.now` (TTL TURN-credentials) + `TURNConfig` (`core/config.py`)                                                                                                                                        | реализован, тесты есть; HMAC-SHA1 credentials stateless, secret не попадает в result    |
| `JoinRoomUseCase`          | `room_repository.find_by_code_for_update/find_active_by_player/save`, `player_repository.find_by_id`, `rate_limiter.consume`, `realtime_gateway.send_to/broadcast`, `clock.now` (TTL read-path)                                                          | реализован, тесты есть; атомарный `save` — за адаптером (optimistic lock)                  |
| `SetReadyUseCase`          | `room_repository.find_by_code_for_update/save`, `realtime_gateway.broadcast`, `clock.now` (TTL), `start_scheduler.schedule/cancel` (+ `StartMatchUseCase` — фаер дедлайна)                                                           | реализован, тесты есть                                                                    |
| `LeaveRoomUseCase`         | `room_repository.find_by_code_for_update/save`, `clock.now` (TTL read-path `waiting`), `realtime_gateway.broadcast`, `start_scheduler.cancel`; `FinishMatchUseCase` только при `running` | реализован, тесты есть; идемпотентный no-op вместо ошибки для unknown/expired/finished/не-члена |
| `ProcessCursorMoveUseCase` | `match_store.get`, `rate_limiter.consume`, `clock.now` (+ домен `Match.apply_cursor_input`; без `room_repository` на 120 Гц)                                                                               | реализован, тесты есть                                                                    |
| `RelayWebRtcSignalUseCase` | `room_repository.find_by_code` (sender/target membership), `realtime_gateway.send_to`                                                                                                                       | реализован, тесты есть; waiting разрешён для pre-match negotiation, finished запрещён       |
| `HandleHeartbeatUseCase`   | `connection_registry.find_idle`, `realtime_gateway.close`, `clock.now` (+ `HandleDisconnectUseCase`, `timeout`)                                                                                             | реализован, тесты есть; фоновый проход, `touch` — presentation                            |
| `StartMatchUseCase`        | `room_repository.find_by_code_for_update/save`, `match_store.put`, `realtime_gateway.broadcast`, `clock.now` (+ `RunMatchLoopUseCase`)                                                                      | реализован, тесты есть                                                                    |
| `RunMatchLoopUseCase`      | `match_store.list`, `clock.now`, `realtime_gateway.broadcast` (+ `FinishMatchUseCase` — финализация по `timer`)                                                                                             | реализован, тесты есть                                                                    |
| `FinishMatchUseCase`       | `match_store.get/remove`, `match_repository.save`, `player_repository.find_by_id/update_stats`, `room_repository.mark_finished`, `realtime_gateway.broadcast`, `clock.now`                                      | реализован, тесты есть; `find_by_id` — свежие записи для payload §2.7; `mark_finished` без блокировки, чтобы не вкладывать lock в вызывающих |
| `ExpireIdleRoomsUseCase`   | `room_repository.find_expired(now)/find_by_code_for_update/delete`, `start_scheduler.cancel`, `realtime_gateway.close_room`, `clock.now`                                                                    | реализован, тесты есть; период — `room_sweep_interval` в lifespan                          |
| `HandleDisconnectUseCase`  | `connection_registry.remove/list_room`, `room_repository.find_by_code_for_update/delete/save`, `realtime_gateway.broadcast/close_room`, `clock.now` (TTL), `grace_scheduler.schedule/cancel`, `start_scheduler.cancel` (+ `FinishMatchUseCase`)                                | реализован, тесты есть; стейл-состояния молчаливы                                          |
| `HandleReconnectUseCase`   | `player_repository.find_by_id`, `room_repository.find_by_code`, `match_store.get`, `connection_registry.add`, `grace_scheduler.cancel`, `realtime_gateway.broadcast/send_to`, `clock.now` | реализован, тесты есть; читает запись комнаты (без блокировки: ничего не меняет в агрегате) |

### 5.1 Каталог портов и статус

Все порты живут **только** в `backend/src/app/application/ports/`; domain не импортирует application, application не импортирует infrastructure/presentation.

**Общие правила контрактов.**

1. «Не найдено» — штатный результат (`None`), а не исключение: use case сам решает, это 401, 403 или 404.
2. Бизнес-конфликт — типизированная `ApplicationError`/`DomainError`; адаптер переводит в неё нарушение ограничения хранилища. HTTP/WS-коды знает только presentation.
3. Технический сбой (нет PostgreSQL/Redis, таймаут) не маскируется под бизнес-ошибку: он логируется и всплывает как 500/503. Иначе клиент получит ложный 404/409 и не сможет отличить «комнаты нет» от «база упала».
4. Read-модели (`PlayerRecord`, `RoomRecord`, `LeaderboardEntry`, …) — frozen; запись принимает агрегат или идентификатор, а не read-модель.
5. I/O-методы `async`; чистые методы (`Clock.now`, `CodeGenerator.next_code`, `TokenService`) — `sync`.

**Сводка.**

| Порт                     | Файл                   | Назначение                            | Кто использует                                                                                                                                              | Статус                                               |
|--------------------------|------------------------|---------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------|
| `clock`                  | `clock.py`             | единое время для application/domain   | `CreateRoom`, `GetRoom`, `JoinRoom`, `SetReady`, `StartMatch`, `RunMatchLoop`, `FinishMatch`, `ExpireIdleRooms`, `Heartbeat`, `Disconnect`, `Reconnect`      | реализован                                           |
| `code_generator`         | `code_generator.py`    | генерация `room_code`                 | `CreateRoom`                                                                                                                                                | реализован                                           |
| `player_repository`      | `player_repository.py` | игроки и статистика                   | `CreateGuestPlayer`, `GetCurrentPlayer`, `CreateRoom`, `JoinRoom`, `FinishMatch`                                                                            | реализован                                           |
| `room_repository`        | `room_repository.py`   | комнаты                               | `CreateRoom`, `GetRoom`, `DeleteRoom`, `JoinRoom`, `SetReady`, `LeaveRoom`, `ExpireIdleRooms`                                                               | порт полный (`find_expired` добавлен); адаптер — план                                      |
| `rate_limiter`           | `rate_limiter.py`      | лимиты запросов                       | `CreateGuestPlayer`, `CreateRoom`, `GetRoom`, `JoinRoom`, `ProcessCursorMove`                                                                               | реализован; `check` — REST-гейт, `consume` (`RateLimitResult`) — точный `retry_after_sec` для WS |
| `token_service`          | `token_service.py`     | выпуск и проверка JWT                 | `CreateGuestPlayer`, presentation                                                                                                                           | реализован                                           |
| `leaderboard_repository` | `leaderboard_repository.py` | TOP-N лидерборда (KC-L1 порядок)  | `GetLeaderboard`                                                                                                                                            | порт реализован; адаптер PostgreSQL — план           |
| `match_repository`       | `match_repository.py`  | сохранение завершённых матчей         | `FinishMatch`                                                                                                                                               | порт реализован; адаптер PostgreSQL — план           |
| `match_store`            | `match_store.py`       | реестр живых матчей                   | `StartMatch`, `RunMatchLoop`, `ProcessCursorMove`, `FinishMatch`, `HandleReconnect`                                                                         | порт реализован; in-memory адаптер — план            |
| `realtime_gateway`       | `realtime_gateway.py`  | исходящие WS-кадры и закрытие сокетов | `DeleteRoom`, `JoinRoom`, `SetReady`, `LeaveRoom`, `RelayWebRtc`, `StartMatch`, `RunMatchLoop`, `FinishMatch`, `ExpireIdleRooms`, `Disconnect`, `Reconnect` | порт реализован; адаптер — план; дизайн — §5.3       |
| `start_scheduler`        | `start_scheduler.py`   | дедлайн автостарта: отложенный старт  | `SetReady` (KC-S1/S2), `DeleteRoom`/`Disconnect`-waiting (`cancel`); адаптер — `asyncio.create_task` в инфраструктуре                                       | порт реализован; asyncio-адаптер — план              |
| `grace_scheduler`        | `grace_scheduler.py`   | дедлайн grace дисконнекта: отложенный forfeit | `HandleDisconnect` (KC-D1/D4); адаптер — `asyncio.create_task` в инфраструктуре                                                                      | порт реализован; asyncio-адаптер — план              |
| `connection_registry`    | `connection_registry.py` | живые соединения и `last_seen`      | `Heartbeat`, `Disconnect`, `Reconnect`; адаптер gateway                                                                                                     | порт реализован; адаптер — план                      |

#### `Clock`

Единственный источник времени. Домен не вызывает `datetime.now`: иначе тесты зависят от системных часов, а `Match` не может принять `now` снаружи.

| Метод   | Возвращает                 | Ошибки                                |
|---------|----------------------------|---------------------------------------|
| `now()` | `datetime` — **aware UTC** | нет; адаптер обязан вернуть aware UTC |

#### `CodeGenerator`

Генерирует код комнаты из однозначного алфавита. Коллизия — не ошибка генератора: `CreateRoomUseCase` повторяет генерацию, пока `find_by_code` не вернёт `None`, а окончательную уникальность обеспечивает `RoomRepository.create`.

| Метод         | Возвращает | Ошибки |
|---------------|------------|--------|
| `next_code()` | `RoomCode` | нет    |

#### `PlayerRepository`

| Метод                                                  | Возвращает                                               | Ошибки                                                                        |
|--------------------------------------------------------|----------------------------------------------------------|-------------------------------------------------------------------------------|
| `find_by_username(username)`                           | `PlayerRecord \| None`                                   | нет                                                                           |
| `find_by_id(player_id)`                                | `PlayerRecord \| None`                                   | нет                                                                           |
| `create(player)`                                       | `PlayerRecord` — с серверными `player_id` и `created_at` | `UsernameTakenError` (409) при нарушении уникальности; технические            |
| `update_stats(player_id, *, wins_delta, losses_delta)` | `None`                                                   | нет бизнес-ошибок; отсутствие игрока — нарушение инварианта, а не штатный 404 |

`matches_played` не обновляется: это производное `COUNT(match_players)`, включая ничьи (`wins + losses` без ничьих не совпадает). `update_stats` меняет только `wins`/`losses`; для ничьей вызывается с `0/0`, для `aborted` — не вызывается вовсе. Решение зафиксировано: вызов с `0/0` при ничьей оставлен ради единого пути сохранения (закреплён тестом `test_timer_draw_calls_update_stats_with_zeroes`).

Гонка двух guest-запросов с одним ником: `find_by_username` + `create` неатомарны. Адаптер переводит нарушение уникальности в `UsernameTakenError`, а `CreateGuestPlayer` перечитывает игрока (либо порт получает `find_or_create_by_username`); иначе появятся два игрока с одним ником.

#### `RoomRepository`

| Метод                              | Возвращает                                           | Ошибки                                                            |
|------------------------------------|------------------------------------------------------|-------------------------------------------------------------------|
| `find_by_code(code)`               | `RoomRecord \| None`                                 | нет                                                               |
| `find_by_code_for_update(code)`    | `Room \| None`                                       | нет                                                               |
| `find_active_by_player(player_id)` | `RoomRecord \| None`; активная = `waiting`/`running` | нет                                                               |
| `create(room)`                     | `RoomRecord`                                         | `RoomCodeConflictError`, `ActiveRoomConflictError`; технические   |
| `delete(code)`                     | `None`                                               | нет; метод должен быть идемпотентным                              |
| `save(room)`                       | `RoomRecord`                                         | конфликт optimistic lock — retry/техническая                      |
| `find_expired(now)`                | `list[RoomRecord]`                                   | нет                                                               |
| `mark_finished(code)`              | `None`                                               | нет; условный `running → finished`, повтор и отсутствие — no-op   |

- `create` атомарен: уникальность активного кода и «одна активная комната на игрока» обеспечивает хранилище, а не предварительные чтения use case.
- `save` принимает агрегат `Room`, потому что `RoomRecord` — frozen read model; используется `StartMatch`/`SetReady`. Реализован (см. `room_repository.py`), адаптер PostgreSQL с optimistic lock — план.
- `find_by_code_for_update` отдаёт **агрегат** для мутации через переходы состояния (`mark_ready`, `start_match`); обычный `find_by_code` — frozen read model. У постгрес-адаптера: `SELECT ... FOR UPDATE`.
- Для одновременного join двух игроков в комнату на 2 места нужен optimistic lock (`version`) или атомарный `add_player_atomic`; иначе оба проходят проверку `2/2` и в комнате оказывается трое.
- `delete` сейчас возвращает `None`. Для строгого 404 при конкурентном DELETE нужен `bool` или атомарное удаление с `RoomNotFoundError`; последовательный повтор и так даёт 404 через `find_by_code`.
- `find_expired(now)` ищет только `waiting` с `expires_at <= now`; `running` по TTL не sweep-ится (KC-R6).

#### `RateLimiter`

| Метод                              | Возвращает                                           | Ошибки                                                       |
|------------------------------------|-------------------------------------------------------|--------------------------------------------------------------|
| `check(key, *, limit, window_sec)` | `bool`: `True` — пропустить, `False` — лимит исчерпан | нет бизнес-ошибок; сбой Redis — техническая ошибка (500/503) |
| `consume(key, *, limit, window_sec)` | `RateLimitResult(allowed, remaining, retry_after_sec)` | нет бизнес-ошибок; сбой Redis — техническая ошибка (500/503) |

`TooManyRequestsError` поднимает use case, а не порт: порт не знает, какой HTTP-код и `Retry-After` нужны. Ключ всегда включает действие и идентичность (`guest:{ip}`, `rooms:{player_id}`, `room_lookup:{ip}`, `join_room:{player_id}`, `cursor:{player_id}:{match_id}`), иначе лимит одного игрока расходуется другим. Каждый вызов расходует квоту окна (fixed-window счётчик адаптера). `check` — минимальный REST-гейт существующих сценариев; `consume` реализован (`RateLimitResult` в файле порта): `remaining` — остаток квоты после вызова, `retry_after_sec` — до сброса окна (0 при allowed) — WS-429 §0.6 берёт точные значения, без консервативной верхней границы `window_sec`.

Fixed-window осознанно допускает burst на границе: при лимите 5/60 с клиент может сделать 5 запросов в конце окна и ещё 5 сразу после сброса, то есть до `2 × limit` за пару секунд. Для MVP это приемлемо (лимиты — анти-абьюз, не биллинг); если понадобится строгость, адаптер заменяется на sliding-window counter/log или token bucket без изменения порта. `INCR` + `EXPIRE` должны быть атомарными (Lua), иначе при сбое между ними ключ останется без TTL.

#### `TokenService`

| Метод                           | Возвращает                              | Ошибки                                                           |
|---------------------------------|-----------------------------------------|------------------------------------------------------------------|
| `issue(*, player_id, username)` | `str` — подписанный JWT                 | `SigningKeysMissingError` (нет/нечитаемы RS256-ключи)            |
| `decode(token)`                 | `TokenClaims` — target; сейчас `object` | `TokenError` (подпись, `exp`, `iss`, `aud`, обязательные claims) |

`TokenClaims` должен содержать хотя бы `player_id: PlayerId`, `username: Username`, `expires_at: datetime`; `object` заставляет application делать `dict`-касты и теряет типы. `TokenError` presentation маппит в `UNAUTHENTICATED` 401/4401, `SigningKeysMissingError` — в 500 (в `DEBUG`) или падение старта (в prod).

#### `LeaderboardRepository`

| Метод           | Возвращает                                                   | Ошибки                         |
|-----------------|--------------------------------------------------------------|--------------------------------|
| `top(*, limit)` | `LeaderboardPage(items: list[LeaderboardEntry], total: int)` | нет бизнес-ошибок; технические |

Порт реализован (`ports/leaderboard_repository.py`); `LeaderboardEntry` и `LeaderboardPage` — read-models в `dto/read_models`. `LeaderboardEntry`: `player_id`, `username`, `wins`, `losses`. Сортировка: `wins DESC`, затем `losses ASC`, затем `created_at ASC` — детерминированный порядок при равенстве побед (KC-L1). `limit` ограничивает use case (≤100), `total` — общее число игроков для ответа §1.7. Отдельный `count()` не нужен: два запроса дадут несогласованный снапшот.

#### `MatchRepository`

| Метод         | Возвращает | Ошибки                         |
|---------------|------------|--------------------------------|
| `save(match)` | `None`     | нет бизнес-ошибок; технические |

Precondition: `match.is_ended` (`timer`/`forfeit`, включая ничью). `aborted` не сохраняется — это решает `FinishMatchUseCase`, а не адаптер. `save` должен быть идемпотентным upsert по `match_id`: повтор после сбоя не должен создавать дубль. `finish_reason` в БД — только `timer`/`forfeit`; `aborted` туда не попадает.

`save(match)` и `player_repository.update_stats(...)` — два вызова. Для атомарности нужен `unit_of_work` или единый адаптерный метод «сохранить матч и статистику в одной транзакции»; иначе сбой между ними даст матч без статистики или двойной инкремент при повторе. Это открытый вопрос MVP, а не деталь реализации.

#### `MatchStore`

| Метод               | Возвращает                                                         | Ошибки |
|---------------------|--------------------------------------------------------------------|--------|
| `put(match)`        | `bool`: `True` — сохранён, `False` — в комнате уже есть живой матч | нет    |
| `get(room_code)`    | `Match \| None`                                                    | нет    |
| `list()`            | `list[Match]` — снапшот для тика                                   | нет    |
| `remove(room_code)` | `Match \| None` — атомарный `pop`                                  | нет    |

Живой матч (60 Гц, курсоры, счёт) хранится здесь, а не в PostgreSQL. `get` отдаёт живой mutable-агрегат: писать в него может только один game loop; иначе два тика/два процесса испортят состояние. `remove` обязан быть атомарным, чтобы `FinishMatch` и таймер не финализировали матч дважды. `put` при существующем матче возвращает `False`, а `StartMatchUseCase` поднимает `InvalidRoomStateError` (409): молчаливая замена потеряла бы идущий матч.

#### `RealtimeGateway`

| Метод                                    | Возвращает | Ошибки                           |
|------------------------------------------|------------|----------------------------------|
| `send_to(room_code, player_id, event)`   | `None`     | нет; нет соединения — no-op      |
| `broadcast(room_code, event)`            | `None`     | нет; мёртвые сокеты пропускаются |
| `close(room_code, player_id, *, reason)` | `None`     | нет; повторный вызов — no-op     |
| `close_room(room_code, *, reason)`       | `None`     | нет; идемпотентно                |

Это выходной порт, а не менеджер соединений: `RealtimeEvent` — application-DTO, `CloseReason`/`RoomCloseReason` — application-enums, числовые WS-коды и маппинг исключений остаются в presentation. Полные инварианты, порядок «кадр → close» и граница с `connection_registry` — §5.3.

#### `ConnectionRegistry`

| Метод                                           | Возвращает                                                                | Ошибки           |
|-------------------------------------------------|---------------------------------------------------------------------------|------------------|
| `add(room_code, player_id, connection, *, now)` | `ConnectionHandle \| None` — вытесненное старое соединение, если оно было | нет              |
| `touch(room_code, player_id, *, now)`           | `bool`: `True` — соединение известно, `False` — уже удалено               | нет              |
| `remove(room_code, player_id, *, connection)`   | `bool`: `True` — слот снят, `False` — слот занят другим соединением или пуст | нет              |
| `find_idle(*, now, timeout_sec)`                | `list[ConnectionRef]`                                                     | нет              |
| `list_room(room_code)`                          | `list[ConnectionRef]`                                                     | нет; технические |

Порт реализован (`ports/connection_registry.py`, там же `ConnectionRef`). `ConnectionHandle`/`ConnectionRef` — непрозрачные для application типы: `ConnectionRef` содержит `room_code`, `player_id` и handle, конкретный `WebSocket` знает только адаптер. `add` возвращает вытесненное соединение, чтобы presentation закрыл старый сокет, а не держал два на одного игрока. `last_seen` обновляется на **любой** входящий кадр, а не только на `ping`. Реестр не отправляет кадры и не закрывает сокеты: это делает `realtime_gateway`; `find_idle` лишь возвращает кандидатов (молчание `now − last_seen ≥ timeout_sec`), а `HandleHeartbeatUseCase` решает, кого закрывать с `CloseReason.IDLE` (`4001`). `remove` идентифицирует соединение по handle: поздний `close` вытесненного сокета (после переподключения) возвращает `False` и не сносит живое соединение (KC-D3).

#### `StartScheduler`

| Метод                                                        | Возвращает | Ошибки                                                                    |
|--------------------------------------------------------------|------------|---------------------------------------------------------------------------|
| `schedule(room_code, *, delay_seconds, action)`              | `None`     | нет; **замещает** текущий дедлайн комнаты                                 |
| `cancel(room_code)`                                           | `None`     | нет; no-op, если дедлайна нет                                             |

Отложенный вызов StartMatch (KC-S1: после двух `ready` стартует через `autostart` секунд). `sync`-методы: в порту нет I/O, только управление задачами; сам таймер/`asyncio.create_task` принадлежит адаптеру в infrastructure, а не use case. `schedule` замещает: самое свежее «состав готов» владеет дедлайном, поэтому дубли-кадры и повторные готовности не сбрасывают отсчёт бессмысленно (плюс `SetReadyUseCase` режет дубли до планирования). `cancel` — на любой не-готовый переход (KC-S2). Фаер вызывает `StartMatchUseCase`; протухший дедлайн (состав изменился, комната удалена/истекла) молчит: `SetReadyUseCase._fire_deadline` глотает `InvalidRoomStateError`/`RoomNotFoundError` — «проигравший триггер молчит».

#### `GraceScheduler`

| Метод                                           | Возвращает | Ошибки                                                       |
|--------------------------------------------------|------------|--------------------------------------------------------------|
| `schedule(room_code, *, delay_seconds, action)` | `None`     | нет; **замещает** текущий grace-дедлайн комнаты              |
| `cancel(room_code)`                             | `None`     | нет; no-op, если дедлайна нет                                |

Отложенный forfeit (KC-D1: соперник получил `player_disconnected`, не вернулся за `grace_reconnect` секунд → `FinishMatchUseCase(reason="forfeit", player_id=ушедший)`). Sync-методы, таймер — в адаптере (та же доктрина, что `StartScheduler`); замещение — самый свежий дисконнект владеет отсчётом. Фаер перепроверяет `connection_registry.list_room`: переподключившийся (KC-D3) не форфейтится; протухший дедлайн (матч уже финализирован другим триггером) молчит. `HandleReconnectUseCase` (план) обязан звать `cancel` при возврате.

**Неочевидные связи портов:**

- **`room_repository` нужен `GetCurrentPlayerUseCase`, хоть это и «профиль игрока».** Поле `current_room_code` (§1.3) — состояние **комнаты**, а не игрока: комнаты живут в реестре активных (in-memory/Redis, арх. §8) и не хранятся в `players`. Отсюда общий для трёх use case метод `find_active_by_player(player_id) -> RoomRecord | None` (активная = `waiting`/`running`): `CreateRoomUseCase` и `JoinRoomUseCase` используют его для проверки `ALREADY_IN_ROOM` (KC-R1), `GetCurrentPlayerUseCase` — чтобы заполнить `current_room_code` (`None`, если игрок не в комнате). `find_by_code(room_code) -> RoomRecord | None` — для `GetRoomUseCase`, `JoinRoomUseCase`, `DeleteRoomUseCase`.
- **`room_repository` предоставляет запись агрегата, а не только `create/delete`.** `find_by_code` возвращает **frozen** `RoomRecord`; Join/Ready/Leave меняют `Room.members`, а не read model. Порт обязан давать `save(room: Room)` либо `find_by_code_for_update` + `save`. Для одновременного join двух игроков в 2-местную комнату — optimistic lock (`version`) или атомарный `add_player_atomic(code, player, avatar_mode)`; иначе оба проходят проверку `2/2` и в комнате оказывается трое.
- **`room_repository.create` атомарен на уровне адаптера.** Уникальность активного `room_code` и одну активную комнату на игрока обеспечивает реализация репозитория (ограничения хранилища), а не предварительные чтения `CreateRoomUseCase`. Нарушения транслируются в `RoomCodeConflictError`/`ActiveRoomConflictError`; use case не должен трактовать свой `find_active_by_player`/`find_by_code` как гарантию. `CreateRoomUseCase` на `RoomCodeConflictError` берёт следующий код (до `CODE_ATTEMPTS=10`), на `ActiveRoomConflictError` перечитывает активную комнату и отдаёт `AlreadyInRoomError` (409) с `room_code`; наружу эти конфликты не уходят.
- **`player_repository` нужен `CreateRoomUseCase` для проверки личности.** `POST /rooms` (§1.4) не принимает `player_id` в теле: идентичность приходит из JWT, а `find_by_id` подтверждает, что игрок существует (иначе `UNAUTHENTICATED` 401) и даёт `username` для первого участника. Без этой проверки можно создать комнату для несуществующего `player_id`; это не «лишняя» зависимость.
- **`CreateRoomUseCase` не принимает `avatar_mode`.** §1.4 принимает пустое тело `{}`; host до `join_room` создаётся с нейтральным `avatar_mode=webcam`. Выбор `webcam`/`avatar` приходит в `join_room` (§2.3, FR-15, KC-W2), поэтому `RoomPlayerRecord` его хранит, а `RoomPlayerResult` (§1.4) — нет.
- **`expires_at` считает use case, а не репозиторий.** `room_existing_timeout` — правило игры (`GameRulesConfig`, §3 `game-rules.md`), а `Clock` — порт. `CreateRoomUseCase` создаёт `Room` с `ttl = room_existing_timeout`, домен вычисляет `expires_at = created_at + ttl`, репозиторий только сохраняет и возвращает его в `RoomRecord`. TTL действует на `waiting`; `0` — мгновенное истечение (только тесты). Read-path (`GetRoom`, `JoinRoom`) обязан проверять TTL по `clock`, иначе до sweep можно войти в истёкшую комнату.
- **`matches_played` ≠ `wins + losses`.** Это производное число **сохранённых** матчей игрока; ничья сохраняется (`winner_id = null`) и входит в `matches_played`, но не меняет `wins`/`losses`, а `aborted` не сохраняется вовсе. `player_repository` обязан отдавать его вместе со счётчиками (в read model `PlayerRecord`); вычисление суммой в use case теряет ничьи. `update_stats(player_id, *, wins_delta, losses_delta)` меняет только счётчики; `matches_played` считается по `match_players`.
- **`GetRoomUseCase` использует `clock` и optional auth.** `GetRoomQuery.player_id` опционален: §1.5 разрешает анонимный просмотр. `expires_at` проверяется на read-path через `clock.now()`, чтобы истёкшая комната не отдавалась как живая между sweep-ами.
- **`JoinRoomUseCase` использует `rate_limiter.consume`.** `architecture.md` Этап 24 и контракт §0.6 задают лимит `join_room` (10/60 c) и ключ `join_room:{player_id}`. `consume` (а не `check`) выбран потому, что WS-429 обязан отдать точный `retry_after_sec`; вместе с `TooManyRequestsError` use case поднимает `details{limit, window_sec, retry_after_sec}`. Порядок проверок — §0.6: identity → существование игрока → лимит → правила комнаты. После успешного `save` кадры идут `room_joined` адресно (`send_to`) и только затем `player_joined` broadcast (включая вошедшего, KC-J1): клиент сначала узнаёт своё `self` и состав, потом — дельту.
- **`HandleHeartbeatUseCase` — фоновый sweep по `connection_registry`.** `room_repository` + `clock` не отвечают на вопрос «какое соединение молчит»; нужен last-seen на connection, а не на комнату. `ping` — не use case: presentation обновляет `last_seen` через `touch` (use case, делегирующий один вызов порта, был бы пустым). Порядок на соединение: `realtime_gateway.close(IDLE)` → `HandleDisconnectUseCase(reason="timeout", connection=handle)`. Сокет закрывается **до** снятия слота, потому что gateway находит его по `(room_code, player_id)`; повторный close сокета от presentation — no-op по identity-guard `remove`, поэтому причина `timeout` не теряется и не дублируется. Дисконнект по стейл-комнате молчит (транспортный callback не может ответить ошибкой), поэтому сокет закрывается, а проход не прерывается.
- **`ExpireIdleRoomsUseCase` использует `find_expired` как снимок, а не как аренду.** `room_repository.find_expired(now)` возвращает `RoomRecord` (frozen read model, как и остальные чтения; агрегат выдаётся только через `find_by_code_for_update`). Перед удалением каждая комната перечитывается под блокировкой и пропускается, если она уже не `waiting` или её `expires_at` не наступил. Так закрыты две гонки: матч стартовал сразу после снимка (`running` по TTL не сносится, KC-R6) и лобби пересоздано под тем же кодом. Порядок эффектов — как в `DeleteRoom`: снять автостарт → `delete` → `close_room(timeout)`, чтобы переподключение не попало в уже удалённую комнату. Технический сбой прерывает проход, следующий проход повторяет работу: все шаги идемпотентны. Период — `room_sweep_interval` (30 с) в lifespan.
- **`FinishMatchUseCase` использует `clock`.** `Match._finalize` принимает `now` снаружи (вызовы `finish_by_timer`/`forfeit`/`abort`); домен не берёт `datetime.now`, иначе результат зависит от часов адаптера и не тестируется.
- **`DeleteRoomUseCase` проверяет личность и не дублирует `FinishMatchUseCase`.** `player_repository.find_by_id` нужен потому, что JWT подтверждает подпись, но не существование игрока: неизвестный `sub` — `UNAUTHENTICATED` 401, а не удаление от имени призрака. `expires_at` проверяется только у `waiting`: `running`-матч по TTL не истекает (KC-R6, §1.6), и проверка «для всех» превратила бы удаление живого матча в 404. `finished` → `ROOM_NOT_FOUND` 404 (§1.6). Для `running` вызывается `FinishMatchUseCase` с `aborted` **до** `room_repository.delete`: только он владеет `Match.abort()`, удалением из `match_store`, кадром `match_finished` и правилом «aborted не сохраняется и статистику не меняет» (FR-10/FR-11, §11). Для `waiting` матча нет, поэтому finish не вызывается. `realtime_gateway.close_room` — последним эффектом, после удаления, иначе клиент успеет переподключиться в ещё живую комнату.
- **`realtime_gateway` не владеет соединениями.** Это выходной порт «отправь кадр / закрой сокет»; `last_seen`, heartbeat и поиск простаивающих соединений — у `connection_registry`. Смешение превратило бы `DeleteRoom` в зависимость от heartbeat-полей. Поверхность и инварианты — §5.3.
- **Живой матч — в `match_store`, а не в `match_repository`.** `match_repository` — это PostgreSQL: сохранение **завершённых** матчей (Этап 19). Идущий `Match` (тик 60 Гц, курсоры, счёт) живёт в памяти процесса в реестре `match_store` (`room_code`/`match_id` → `Match`), иначе 60 Гц писали бы в БД (запрещено, арх. §8, Этап 19). Поэтому `match_store` нужен `StartMatchUseCase` (положить матч в реестр), `RunMatchLoopUseCase` (что тикать), `ProcessCursorMoveUseCase` (`cursor_move` должен попасть в нужный `Match`), `FinishMatchUseCase` (финализировать и убрать из реестра) и `HandleReconnectUseCase` (свежий снапшот для `match_resumed`). Домен порт не знает — `Match` передаётся ему снаружи.

### 5.2 Ошибка → владелец → транспорт

| Ошибка                   | Слой                          | REST | WS               | Кто поднимает / триггер                                                                                                               |
|--------------------------|-------------------------------|------|------------------|---------------------------------------------------------------------------------------------------------------------------------------|
| `VALIDATION_ERROR`       | presentation/pydantic, domain | 422  | error, keep open | битый JSON, неверный payload, `x/y` вне `[0,1]` (`InvalidCursorPositionError`), invalid WebRTC payload (`InvalidWebRtcSignalError`), невалидный `room_code` (`RoomCode`), невалидный `avatar_mode` (`InvalidAvatarModeError`)  |
| `METHOD_NOT_ALLOWED`     | presentation/Starlette        | 405  | —                | неподдерживаемый HTTP-метод                                                                                                           |
| `UNSUPPORTED_MEDIA_TYPE` | presentation/Starlette        | 415  | —                | не JSON `Content-Type`                                                                                                                |
| `UNAUTHENTICATED`        | application/presentation      | 401  | 4401             | нет/невалиден/истёк токен, неизвестный `player_id`                                                                                    |
| `FORBIDDEN`              | application                   | 403  | 4403             | не host, не участник, signaling чужому                                                                                                |
| `NOT_FOUND`              | application                   | 404  | 4404             | маршрут/сущность                                                                                                                      |
| `USERNAME_INVALID`       | domain                        | 422  | —                | `Username` value object                                                                                                               |
| `USERNAME_TAKEN`         | domain                        | 409  | 4409             | `Room.add_player` при чужом нике в комнате; `PlayerRepository.create` при гонке guest-ников (use case перечитывает, наружу не отдаёт) |
| `ROOM_NOT_FOUND`         | application                   | 404  | 4404             | `GetRoom`, `JoinRoom`, `DeleteRoom`, `RelayWebRtcSignal`                                                                                 |
| `ROOM_FULL`              | domain                        | 409  | 4409             | `Room.add_player`, 2/2                                                                                                                |
| `ROOM_CLOSED`            | domain                        | 409  | 4409             | `Room.add_player`, `RelayWebRtcSignal`, комната `finished`                                                                             |
| `ALREADY_IN_ROOM`        | application                   | 409  | 4409             | `CreateRoom`, `JoinRoom` — другая активная комната                                                                                    |
| `INVALID_ROOM_STATE`     | domain                        | 409  | 4409 (для `cursor_move` — error, keep open) | `Room.add_player`/`start_match` (включая неготового участника); `mark_ready` вне `waiting`; `ProcessCursorMove` вне `ACTIVE` матча |
| `NOT_IN_ROOM`            | domain                        | 403  | 4403             | `Room.mark_ready`/`ProcessCursorMove`/`RelayWebRtcSignal` вне комнаты/матча; `leave_room` идемпотентен и ошибки не даёт                 |
| `JOIN_TIMEOUT`           | application/presentation      | 408  | 4408             | presentation (WS-handler, WIP), `join_room` не пришёл за 5 с                                                                          |
| `TOO_MANY_REQUESTS`      | application                   | 429  | 4429             | use case по результату `RateLimiter.check`/`consume`, лимиты §0.6                                                                     |
| `SERVER_ERROR`           | presentation fallback         | 500  | 4500             | неизвестная ошибка, необработанное исключение                                                                                         |
| `SERVICE_UNAVAILABLE`    | infrastructure/health         | 503  | —                | PostgreSQL/Redis недоступны; health — особый конверт                                                                                  |

**Правило:** точный код всегда в `error.code`; close-код — только транспортная группа. `4409` не говорит, что именно случилось: `ROOM_FULL`, `ROOM_CLOSED`, `INVALID_ROOM_STATE`, `USERNAME_TAKEN` или `ALREADY_IN_ROOM` — клиент читает кадр. Перед terminal close (кроме `1000`/`4001`) сервер обязан отправить `error`.

### 5.3 `realtime_gateway`: исходящие WS-кадры

**Что это.** Выходной порт application: «отправь кадр» и «закрой соединение». Он не принимает `WebSocket`, не хранит `last_seen`, не делает handshake, не проверяет membership и не знает доменных исключений. Причина — правило зависимостей: application не импортирует Starlette, иначе use case нельзя протестировать без ASGI, а транспорт протекает в бизнес-логику.

| Метод        | Когда                                                             | Поведение                                             |
|--------------|-------------------------------------------------------------------|-------------------------------------------------------|
| `send_to`    | ответ или сигналинг одному игроку (`room_joined`, `webrtc_offer`) | нет соединения — no-op                                |
| `broadcast`  | изменение лобби/матча (`player_joined`, `game_state`)             | снапшот живых соединений; мёртвые пропускаются        |
| `close`      | отказ, кик, idle                                                  | закрыть одно соединение; повторный вызов — no-op      |
| `close_room` | удаление или TTL комнаты                                          | `room_closed` всем, затем закрытие всех; идемпотентно |

`RealtimeEvent` — application-DTO (`type` + `data`), не Starlette-объект и не JSON-строка. Домен отдаёт `MatchFinished`/`GoalScored`; application маппит их в `RealtimeEvent`, адаптер добавляет конверт `{type, data}` и сериализует. `close`/`close_room` принимают application-enum причины, а не число: `CloseReason` (`normal`, `idle`, `auth`, …) и `RoomCloseReason` (`host_deleted`, `timeout`, `server`). Числовой close-код выбирает адаптер по той же таблице, что и `presentation/errors.py`; **исключения** (`RoomFullError` → `4409`, `TooManyRequestsError` → `4429`) gateway не маппит — это делает presentation для текущего сокета.

**Инварианты `close_room`.**

1. `room_closed` уходит до закрытия сокетов: клиент получает причину и не уходит в reconnect-loop, приняв штатное закрытие за обрыв.
2. Сначала фиксируется список соединений комнаты (из `connection_registry`, не из `RoomRepository`: комнаты может уже не быть), затем один broadcast, затем закрытие. Иначе часть клиентов получит `close` раньше `room_closed`.
3. Повторный вызов и неизвестная комната — no-op: `DeleteRoom` и `ExpireIdleRooms` могут сработать одновременно.
4. Ошибка одного сокета не отменяет остальные: отправка best-effort, исключение логируется.
5. `reason` ограничен `host_deleted | timeout | server` (§2.4), а не произвольной строкой.

**Почему `close_room`, а не цикл `close` в use case.** «Закрыть комнату» — один атомарный с точки зрения клиента сценарий: один `room_closed` на соединение, один порядок «кадр → close», единая обработка мёртвых сокетов. Цикл в use case размазал бы это по каждому владельцу (DELETE, sweeper) и допустил бы разные `reason` и порядок.

**Граница с `connection_registry`.**

| Вопрос                                           | Порт                  |
|--------------------------------------------------|-----------------------|
| кто подключён, когда был `last_seen`, кто молчит | `connection_registry` |
| доставить кадр / закрыть сокет                   | `realtime_gateway`    |

`connection_registry` нужен heartbeat/reconnect, которым нечего отправлять; `realtime_gateway` нужен владельцам состояния комнаты, которым не нужен `last_seen`. Слияние заставило бы `DeleteRoom` зависеть от heartbeat-полей и утяжелило бы fake. Адаптеры могут делить одно хранилище: gateway резолвит `(room_code, player_id)` через тот же реестр.

**Порядок эффектов.** Gateway — не транзакция и не откатывает состояние. Use case сначала меняет состояние, потом отправляет кадры; упавшая отправка логируется, но не откатывает удаление. Обратный порядок запрещён: клиент получит `room_closed`, переподключится и найдёт живую комнату. Поэтому в `DeleteRoom`: `FinishMatch(aborted)` при `running` → `room_repository.delete` → `realtime_gateway.close_room(host_deleted)`.

**Порядок кадров тик-прохода (`RunMatchLoop`).** Один проход по снапшоту `match_store.list` рассылает по каждому активному матчу: сначала `game_state` (состояние **после** тика), затем события тика в доменном порядке — `goal_scored` → `respawn`. Терминальный `MatchFinished` из тика (единственный путь `timer`) цикл сам не рассылает: он передаёт управление `FinishMatchUseCase`, и финальный кадр уходит из него (claim из реестра — pop: двойная финализация и двойной кадр невозможны).

**Порядок кадров `JoinRoom`.** Сначала `save`, затем `room_joined` адресно (`send_to`), затем `player_joined` broadcast — включая вошедшего (KC-J1). Идемпотентный rejoin (KC-J2) шлёт только `room_joined` с текущим составом: без `save` и без повторного `player_joined`.

**Чего порт не делает:** handshake и `join_room`, auth, rate limit, heartbeat, TTL, хранение `Match`, проверку host/membership и маппинг исключений. Проверка, что игрок состоит в комнате, — на use case/domain; gateway только доставляет по ключу.

---

## 6. Что осознанно лежит вне use case

- **presentation:** коды и close-коды (`401` — HTTP, не WS; WS: `4401`, `4403`, `4404`, `4408`, `4409`, `4429`, `4500`, close `4001`), кадры `error`, валидация формата, `Cache-Control`, health/readiness, проверка JWT на входе (§0.1, §0.4, KC-A4…A6), join-timeout 5 c (`JOIN_TIMEOUT` + close `4408`).
- **infrastructure:** RS256-ключи, PostgreSQL, Redis, coturn/TURN, реализация всех портов.
- **домен:** физика и коллизии (FR-07/08, KC-C*), гол/счёт/респавн (FR-09), геометрия (KC-G1), `forfeit`/`abort` как фиксация результата (§11).
- **v2 (вне MVP):** FR-16/17 (квесты, монеты), загрузка картинки аватара, N>2 игроков, регистрация логин/пароль.
- **won't-have (вне v1):** FR-21 (запрет подключения конкретного игрока) — владельца в MVP нет.

## 7. Открытые контракты

- Автостарт-дедлайн: `SetReadyUseCase`, `DeleteRoomUseCase`, `HandleDisconnectUseCase` (`waiting`) и `LeaveRoomUseCase` отменяют `start_scheduler.cancel(room_code)` при изменении состава/готовности или удалении комнаты. Фаер протухшего дедлайна заглатывает `RoomNotFoundError`/`InvalidRoomStateError` как no-op (см. `#### StartScheduler`).
- `RoomRepository.save`: адаптер PostgreSQL обязан держать optimistic lock (`version`) — два параллельных перехода (ready/join в полную комнату) не должны пройти оба.
- **Граница транзакции для `find_by_code_for_update` (решить до PostgreSQL-адаптера).** `SELECT ... FOR UPDATE` держит блокировку только до конца транзакции. Если адаптер открывает транзакцию на каждый метод, блокировка снимается сразу после чтения, и два параллельных `join_room` могут оба пройти проверку вместимости. Нужен request-scoped Unit of Work (транзакция охватывает `find_by_code_for_update` → мутация → `save`) либо оптимистичная блокировка по `version` в `save` с повтором/409. Без этого `FOR UPDATE` — иллюзия защиты.
- **Fixed-window rate limiter: burst на границе окна (осознанно для MVP).** Счётчик сбрасывается по границе окна: при лимите 5/60 с можно сделать 5 запросов в конце окна и 5 сразу после сброса — до `2 × limit` за пару секунд. Для анти-абьюза MVP это приемлемо; если нужна строгость — sliding window log/counter или token bucket (см. `#### RateLimiter`). `INCR` и `EXPIRE` в Redis должны выполняться одним Lua-скриптом, иначе ключ может остаться без TTL.
- Атомарность `FinishMatch` (save + stats): см. `#### MatchRepository` — единый адаптерный метод или UoW, когда появится второй атомарный сценарий.
- `HandleReconnectUseCase` отменяет pending grace-дедлайн через `grace_scheduler.cancel(room_code)` при возврате игрока (после регистрации сокета: дедлайн, сработавший в промежутке, видит игрока и молчит). Фаер дополнительно перепроверяет `connection_registry.list_room` (KC-D3).

- **Возврат в матч (решено).** Клиент возвращается кадром `reconnect` (§2.3), потому что `join_room` в `running` по KC-R7 остаётся `INVALID_ROOM_STATE`. Use case: идентичность → запись комнаты (нет/finished/истекла → `ROOM_NOT_FOUND`; лобби → `INVALID_ROOM_STATE`; не участник → `NOT_IN_ROOM`) → живой `Match` в `match_store` (нет → `ROOM_NOT_FOUND`) → регистрация (вытесняет старый сокет и возвращает его presentation'у) → `grace.cancel` → кадры. `match_resumed` уходит **всей комнате**, а не только вернувшемуся: `player_disconnected` не имеет парного кадра развязки, и соперник оставался бы в состоянии «соперник отключён» до конца матча. Вернувшемуся адресно идут `game_started` (раскладка, тот же `match_id`) и `game_state` (снапшот, KC-SYNC1). Это отклонение от первоначального плана «`match_resumed` адресно»: там предполагалось, что соперник уже знает исход, а он не знает.

- **Presentation при вытеснении.** Вытесненный сокет закрывается `1000` без error-кадра. Его close callback вызывает `HandleDisconnect` с identity-guard и становится no-op.
- Пустые `waiting`-комнаты (все участники отвалились) не закрываются дисконнектом мгновенно (KC-R4: «комната живёт до TTL»): их добирает TTL `ExpireIdleRoomsUseCase`.
- **Presentation обязан передавать правильную причину в `HandleDisconnect`.** Close callback сокета вызывает `HandleDisconnect` с `reason="left"`, кроме случая, когда сервер сам закрыл соединение с `4001` (idle): тогда `reason="timeout"` (контракт §2.4 `player_disconnected`/`player_left`). Иначе idle-причина теряется, если callback приходит раньше sweep'а.
- **Узкое окно idle-sweep.** Между `find_idle` и `gateway.close` игрок может переподключиться; `close` адресуется по `(room_code, player_id)` и закроет новый сокет, а не старый. Вероятность мала (переподключение ровно в миллисекундном окне после ≥15 с молчания), последствие — один лишний переподключаемый обрыв; клиент восстанавливается авто-reconnect. Устраняется адресацией `close` по handle, когда адаптер появится.
- **Комната после финала матча (решено).** `FinishMatchUseCase` переводит комнату в `finished` через `room_repository.mark_finished` до кадра `match_finished`: `join_room` → `ROOM_CLOSED` (KC-R7), GET → `ROOM_NOT_FOUND` (KC-R3), `find_active_by_player` такую комнату не считает активной (игрок может создать или войти в другую). Запись-«надгробие» живёт, пока к ней привязаны сокеты, и удаляется `HandleDisconnectUseCase`, когда ушёл последний. Без этого игрок, доигравший матч, оставался бы в `ALREADY_IN_ROOM`, а соперник получал бы ложный `player_disconnected`.
- **Host покинул лобби (решено).** `host_player_id` — идентичность, а не присутствие (KC-R4): после выхода host'а комната живёт до TTL, host может вернуться через `join_room` и удалить её. Гость до этого удалить комнату не может (`FORBIDDEN`). Новой роли «передача host'а» в MVP нет.

## 8. План тестирования инфраструктуры (когда появятся адаптеры)

- **Unit-тесты use case'ов** — только `FakeStartScheduler`/`FakeGraceScheduler`, которые записывают `schedule`/`cancel`; никаких реальных `sleep`.
- **Тест asyncio-адаптера планировщика** — `delay_seconds=0.01`, `asyncio.Event`: action вызвался; отдельно — `cancel` не даёт action вызваться.
- **Тест lifespan** — подменить интервалы на маленькие, поднять приложение через `TestClient`, проверить, что фоновые проходы вызываются, а shutdown отменяет задачи.
- **Тест `ExpireIdleRooms`** — fake clock + fake repo: просроченная `waiting` удаляется; `running` пропускается; комната с новым `expires_at` пропускается; порядок эффектов `cancel → delete → close_room`.
- **Тест гонки `ExpireIdleRooms`** — репозиторий возвращает комнату, которая между `find_expired` и `find_by_code_for_update` стала `running`; use case не должен её удалять.
- **Тест PostgreSQL-адаптера (после выбора UoW/version)** — два параллельных `join_room` в комнату 1/2: один проходит, второй получает `ROOM_FULL`/`ALREADY_IN_ROOM`, в комнате ровно двое; проверить, что `FOR UPDATE` держится до `COMMIT`, а не до возврата из метода.
