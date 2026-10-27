# Матрица покрытия: use case ↔ требования и контракт

Документ связывает каждый use case с его источниками требований:

- `requirements/solutions/first/ЛАБ-1-отчёт.md` — US/FR/NFR (единая нумерация);
- `docs/api-contract.md` — §1 (REST), §2 (WS), §4 (константы), §5 (корнер-кейсы);
- `docs/game-rules.md` — правила геймплея, константы, порядок тика.

Сам список use case — в `docs/architecture.md` §4.

**Правило покрытия.** У каждого входа (REST/WS), у каждого серверного триггера (таймер, TTL, дедлайн) и у каждого корнер-кейса §5 есть ровно один владелец. Владельцем может быть не только use case, но и домен, presentation или infrastructure — тогда это указано явно. Если у требования нет владельца — это дырка в MVP.

---

## 1. Use case → источники

| Use case | Триггер | FR/NFR | Контракт | KC | Статус |
|---|---|---|---|---|---|
| `CreateGuestPlayerUseCase` | `POST /api/v1/auth/guest` | FR-01 | §1.2 | KC-A1…A3 | реализован; limiter отсутствует |
| `GetCurrentPlayerUseCase` | `GET /api/v1/players/me` | — (нужен §1.3) | §1.3 | — | реализован, тесты есть |
| `CreateRoomUseCase` | `POST /api/v1/rooms` | FR-02 | §1.4 | KC-R1, KC-R2 | реализован, тесты есть; порядок 401→429 — привести |
| `GetRoomUseCase` | `GET /api/v1/rooms/{code}` | FR-02 | §1.5 | KC-R3 | WIP: заглушка, нет `clock` и optional auth |
| `DeleteRoomUseCase` | `DELETE /api/v1/rooms/{code}` | FR-02 | §1.6 | KC-R4 | план |
| `GetLeaderboardUseCase` | `GET /api/v1/leaderboard` | FR-12 | §1.7 | KC-L1, KC-L2 | план |
| `GetRtcConfigUseCase` | `GET /api/v1/rtc/config` | FR-14 | §1.8 | KC-W3 | план |
| `JoinRoomUseCase` | `join_room` | FR-02, FR-15 | §2.3, §2.4 | KC-J1, KC-J2, KC-R5, KC-R7, KC-W2 | план |
| `SetReadyUseCase` | `ready` / `unready` | FR-03, FR-20 | §2.3, §2.4 | KC-S1, KC-S2 | план |
| `LeaveRoomUseCase` | `leave_room` | FR-13 | §2.3, §2.4 | KC-D2 | план |
| `ProcessCursorMoveUseCase` | `cursor_move` | FR-18 (фронт — FR-05) | §2.3, §0.6 | KC-M1…M4 | план |
| `RelayWebRtcSignalUseCase` | `webrtc_*` / `ice_candidate` | FR-06, FR-14 | §2.3, §2.4 | KC-W4 | план |
| `HandleHeartbeatUseCase` | `ping` | — (нужен R-09/KC-D1) | §2.3 | KC-D1 | план |
| `StartMatchUseCase` | 2× `ready` / дедлайн автостарта | FR-03, FR-04, FR-20 | §2.5 | KC-S1, KC-S3, KC-G1 | план |
| `RunMatchLoopUseCase` | тик 60 Гц | FR-06…FR-09, NFR-01 | §2.6 | KC-SC1…SC4, KC-SYNC1, KC-SYNC2 | план |
| `FinishMatchUseCase` | истёк таймер / forfeit / abort | FR-10, FR-11 | §2.7 | KC-SC3, KC-D1, KC-D4 | план |
| `ExpireIdleRoomsUseCase` | TTL `waiting`-комнаты (фоновый) | — (нужен §1.4/KC-R6) | §1.4 | KC-R6 | план |
| `HandleDisconnectUseCase` | WS-close / idle-timeout | FR-13 | §2.4 | KC-D1, KC-D4 | план |
| `HandleReconnectUseCase` | reconnect в окне grace | FR-19 | §2.4 | KC-D3, KC-SYNC1 | план |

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
| §2.3 `ping` | `HandleHeartbeatUseCase` |
| §2.3 `webrtc_offer` / `webrtc_answer` / `ice_candidate` | `RelayWebRtcSignalUseCase` |
| §2.3 `leave_room` | `LeaveRoomUseCase` |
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

| Use case | Порты (методы) | Статус |
|---|---|---|
| `CreateGuestPlayerUseCase` | `player_repository.find_by_username/create`, `token_service.issue`, `rate_limiter.check` (IP) | реализован; limiter отсутствует |
| `GetCurrentPlayerUseCase` | `player_repository.find_by_id`, `room_repository.find_active_by_player` | реализован, тесты есть |
| `CreateRoomUseCase` | `room_repository.find_by_code/find_active_by_player/create`, `player_repository.find_by_id`, `code_generator.next_code`, `clock.now`, `rate_limiter.check` | реализован; порядок 401→429 — привести |
| `GetRoomUseCase` | `room_repository.find_by_code`, `clock.now` (TTL), `rate_limiter.check` (IP) | WIP: заглушка; нет `clock`, limiter и optional auth |
| `DeleteRoomUseCase` | `room_repository.find_by_code/delete`, `realtime_gateway.close_room`, `clock.now` (+ `FinishMatchUseCase` при `running`) | план |
| `GetLeaderboardUseCase` | `leaderboard_repository.top(limit)` | план |
| `GetRtcConfigUseCase` | `clock.now` (TTL TURN-credentials) + `TURNConfig` (`core/config.py`) | план |
| `JoinRoomUseCase` | `room_repository.find_by_code/find_active_by_player/save`, `player_repository.find_by_id`, `rate_limiter.check`, `realtime_gateway.broadcast/close`, `clock.now` | план; нужен атомарный `save` |
| `SetReadyUseCase` | `room_repository.find_by_code/save`, `realtime_gateway.broadcast`, `clock.now` (+ `StartMatchUseCase`) | план |
| `LeaveRoomUseCase` | `room_repository.find_by_code/save/delete`, `realtime_gateway.broadcast`, `clock.now` (+ `FinishMatchUseCase`) | план |
| `ProcessCursorMoveUseCase` | `match_store.get`, `rate_limiter.check`, `clock.now` (+ домен `Match`; `room_repository` — только для membership, если `match_store` этого не даёт) | план |
| `RelayWebRtcSignalUseCase` | `room_repository.find_by_code` (membership), `realtime_gateway.send_to` | план |
| `HandleHeartbeatUseCase` | `connection_registry.touch/find_idle`, `clock.now` | план; вместо пары `room_repository`+`clock` нужен last-seen |
| `StartMatchUseCase` | `room_repository.find_by_code/save`, `match_store.put`, `realtime_gateway.broadcast`, `clock.now` (+ `RunMatchLoopUseCase`) | план |
| `RunMatchLoopUseCase` | `match_store.get/list`, `clock.now`, `realtime_gateway.broadcast` (+ `FinishMatchUseCase`) | план |
| `FinishMatchUseCase` | `match_store.get/remove`, `match_repository.save`, `player_repository.update_stats`, `realtime_gateway.broadcast`, `clock.now` | план; `Match._finalize` не должен брать `datetime.now` |
| `ExpireIdleRoomsUseCase` | `room_repository.find_expired(now)/delete`, `realtime_gateway.close_room`, `clock.now` | план; нужен `room_sweep_interval` |
| `HandleDisconnectUseCase` | `connection_registry.remove`, `room_repository.find_by_code/save`, `realtime_gateway.broadcast`, `clock.now` (+ `FinishMatchUseCase`) | план |
| `HandleReconnectUseCase` | `connection_registry.add`, `room_repository.find_by_code`, `match_store.get`, `realtime_gateway.send_to`, `clock.now` | план |

### 5.1 Каталог портов и статус

Все порты живут **только** в `backend/src/app/application/ports/`; domain не импортирует application, application не импортирует infrastructure/presentation.

| Порт | Файл | Методы | Кто использует | Статус |
|---|---|---|---|---|
| `player_repository` | `player_repository.py` | `find_by_username`, `find_by_id`, `create`, `update_stats` | `CreateGuestPlayer`, `GetCurrentPlayer`, `CreateRoom`, `JoinRoom`, `FinishMatch` | реализован |
| `room_repository` | `room_repository.py` | `find_by_code`, `find_active_by_player`, `create`, `delete` | `CreateRoom`, `GetRoom`, `DeleteRoom`, `JoinRoom`, `SetReady`, `LeaveRoom`, `ExpireIdleRooms` | **неполный**: нет `save(room)` и `find_expired(now)`; `RoomRecord` — frozen read model, для записи нужен агрегат `Room` |
| `rate_limiter` | `rate_limiter.py` | `check(key, limit, window_sec) -> bool` | `CreateGuestPlayer`, `CreateRoom`, `GetRoom`, `JoinRoom`, `ProcessCursorMove` | реализован; `bool` не даёт точный `retry_after_sec` |
| `clock` | `clock.py` | `now()` | `CreateRoom`, `GetRoom`, `JoinRoom`, `StartMatch`, `RunMatchLoop`, `FinishMatch`, `ExpireIdleRooms`, `Heartbeat`, `Disconnect`, `Reconnect` | реализован |
| `code_generator` | `code_generator.py` | `next_code()` | `CreateRoom` | реализован |
| `token_service` | `token_service.py` | `issue`, `decode` | `CreateGuestPlayer`, presentation | реализован |
| `leaderboard_repository` | — | `top(limit)` | `GetLeaderboard` | план; файла нет |
| `match_repository` | — | `save(match)` | `FinishMatch` | план; файла нет |
| `match_store` | — | `put`, `get`, `remove`, `list` | `StartMatch`, `RunMatchLoop`, `ProcessCursorMove`, `FinishMatch`, `HandleReconnect` | план; файла нет |
| `realtime_gateway` | — | `send_to`, `broadcast`, `close`, `close_room` | `DeleteRoom`, `JoinRoom`, `SetReady`, `LeaveRoom`, `RelayWebRtc`, `StartMatch`, `RunMatchLoop`, `FinishMatch`, `ExpireIdleRooms`, `Disconnect`, `Reconnect` | план; файла нет |
| `connection_registry` | — | `add`, `touch`, `remove`, `find_idle(now)` | `Heartbeat`, `Disconnect`, `Reconnect` | план; файла нет |

**Неочевидные связи портов:**

- **`room_repository` нужен `GetCurrentPlayerUseCase`, хоть это и «профиль игрока».** Поле `current_room_code` (§1.3) — состояние **комнаты**, а не игрока: комнаты живут в реестре активных (in-memory/Redis, арх. §8) и не хранятся в `players`. Отсюда общий для трёх use case метод `find_active_by_player(player_id) -> RoomRecord | None` (активная = `waiting`/`running`): `CreateRoomUseCase` и `JoinRoomUseCase` используют его для проверки `ALREADY_IN_ROOM` (KC-R1), `GetCurrentPlayerUseCase` — чтобы заполнить `current_room_code` (`None`, если игрок не в комнате). `find_by_code(room_code) -> RoomRecord | None` — для `GetRoomUseCase`, `JoinRoomUseCase`, `DeleteRoomUseCase`.
- **`room_repository` предоставляет запись агрегата, а не только `create/delete`.** `find_by_code` возвращает **frozen** `RoomRecord`; Join/Ready/Leave меняют `Room.members`, а не read model. Порт обязан давать `save(room: Room)` либо `find_by_code_for_update` + `save`. Для одновременного join двух игроков в 2-местную комнату — optimistic lock (`version`) или атомарный `add_player_atomic(code, player, avatar_mode)`; иначе оба проходят проверку `2/2` и в комнате оказывается трое.
- **`player_repository` нужен `CreateRoomUseCase` для проверки личности.** `POST /rooms` (§1.4) не принимает `player_id` в теле: идентичность приходит из JWT, а `find_by_id` подтверждает, что игрок существует (иначе `UNAUTHENTICATED` 401) и даёт `username` для первого участника. Без этой проверки можно создать комнату для несуществующего `player_id`; это не «лишняя» зависимость.
- **`CreateRoomUseCase` не принимает `avatar_mode`.** §1.4 принимает пустое тело `{}`; host до `join_room` создаётся с нейтральным `avatar_mode=webcam`. Выбор `webcam`/`avatar` приходит в `join_room` (§2.3, FR-15, KC-W2), поэтому `RoomPlayerRecord` его хранит, а `RoomPlayerResult` (§1.4) — нет.
- **`expires_at` считает use case, а не репозиторий.** `room_existing_timeout` — правило игры (`GameRulesConfig`, §3 `game-rules.md`), а `Clock` — порт. `CreateRoomUseCase` создаёт `Room` с `ttl = room_existing_timeout`, домен вычисляет `expires_at = created_at + ttl`, репозиторий только сохраняет и возвращает его в `RoomRecord`. TTL действует на `waiting`; `0` — мгновенное истечение (только тесты). Read-path (`GetRoom`, `JoinRoom`) обязан проверять TTL по `clock`, иначе до sweep можно войти в истёкшую комнату.
- **`matches_played` ≠ `wins + losses`.** Это производное число **сохранённых** матчей игрока; ничья сохраняется (`winner_id = null`) и входит в `matches_played`, но не меняет `wins`/`losses`, а `aborted` не сохраняется вовсе. `player_repository` обязан отдавать его вместе со счётчиками (в read model `PlayerRecord`); вычисление суммой в use case теряет ничьи. `update_stats(player_id, wins_delta, losses_delta)` меняет только счётчики; `matches_played` считается по `match_players`.
- **`GetRoomUseCase` использует `clock` и optional auth.** `GetRoomQuery.player_id` опционален: §1.5 разрешает анонимный просмотр. `expires_at` проверяется на read-path через `clock.now()`, чтобы истёкшая комната не отдавалась как живая между sweep-ами.
- **`JoinRoomUseCase` использует `rate_limiter`.** `architecture.md` Этап 24 и контракт §0.6 задают лимит `join_room` и ключ `GAME_JOIN_ROOM_PER_MINUTE`.
- **`HandleHeartbeatUseCase` использует `connection_registry`.** `room_repository` + `clock` не отвечают на вопрос «какое соединение молчит»; нужен last-seen на connection, а не на комнату.
- **`ExpireIdleRoomsUseCase` использует `find_expired` и sweep-интервал.** `room_repository.find_expired(now)` находит истёкшие комнаты; `room_sweep_interval` (30 с) задаёт период фонового прохода — это триггер владельца KC-R6.
- **`FinishMatchUseCase` использует `clock`.** `Match._finalize` принимает `now` снаружи (вызовы `finish_by_timer`/`forfeit`/`abort`); домен не берёт `datetime.now`, иначе результат зависит от часов адаптера и не тестируется.
- **Живой матч — в `match_store`, а не в `match_repository`.** `match_repository` — это PostgreSQL: сохранение **завершённых** матчей (Этап 19). Идущий `Match` (тик 60 Гц, курсоры, счёт) живёт в памяти процесса в реестре `match_store` (`room_code`/`match_id` → `Match`), иначе 60 Гц писали бы в БД (запрещено, арх. §8, Этап 19). Поэтому `match_store` нужен `StartMatchUseCase` (положить матч в реестр), `RunMatchLoopUseCase` (что тикать), `ProcessCursorMoveUseCase` (`cursor_move` должен попасть в нужный `Match`), `FinishMatchUseCase` (финализировать и убрать из реестра) и `HandleReconnectUseCase` (свежий снапшот для `match_resumed`). Домен порт не знает — `Match` передаётся ему снаружи.

### 5.2 Ошибка → владелец → транспорт

| Ошибка | Слой | REST | WS | Кто поднимает / триггер |
|---|---|---|---|---|
| `VALIDATION_ERROR` | presentation/pydantic | 422 | error, keep open | битый JSON, неверный payload, `x/y` вне `[0,1]` |
| `METHOD_NOT_ALLOWED` | presentation/Starlette | 405 | — | неподдерживаемый HTTP-метод |
| `UNSUPPORTED_MEDIA_TYPE` | presentation/Starlette | 415 | — | не JSON `Content-Type` |
| `UNAUTHENTICATED` | application/presentation | 401 | 4401 | нет/невалиден/истёк токен, неизвестный `player_id` |
| `FORBIDDEN` | application | 403 | 4403 | не host, не участник, signaling чужому |
| `NOT_FOUND` | application | 404 | 4404 | маршрут/сущность |
| `USERNAME_INVALID` | domain | 422 | — | `Username` value object |
| `USERNAME_TAKEN` | domain | 409 | 4409 | `Room.add_player` при чужом нике в комнате |
| `ROOM_NOT_FOUND` | application | 404 | 4404 | `GetRoom`, `JoinRoom`, `DeleteRoom` |
| `ROOM_FULL` | domain | 409 | 4409 | `Room.add_player`, 2/2 |
| `ROOM_CLOSED` | domain | 409 | 4409 | `Room.add_player`, комната `finished` |
| `ALREADY_IN_ROOM` | application | 409 | 4409 | `CreateRoom`, `JoinRoom` — другая активная комната |
| `INVALID_ROOM_STATE` | domain | 409 | 4409 | `Room.add_player`/`start_match`; `mark_ready` пока не проверяет state (§7) |
| `NOT_IN_ROOM` | domain | 403 | 4403 | `Room.mark_ready` вне комнаты; `leave_room` идемпотентен и ошибки не даёт |
| `JOIN_TIMEOUT` | application/presentation | 408 | 4408 | WS-handler, `join_room` не пришёл за 5 с |
| `TOO_MANY_REQUESTS` | application | 429 | 4429 | `RateLimiter`, лимиты §0.6 |
| `SERVER_ERROR` | presentation fallback | 500 | 4500 | неизвестная ошибка, необработанное исключение |
| `SERVICE_UNAVAILABLE` | infrastructure/health | 503 | — | PostgreSQL/Redis недоступны; health — особый конверт |

**Правило:** точный код всегда в `error.code`; close-код — только транспортная группа. `4409` не говорит, что именно случилось: `ROOM_FULL`, `ROOM_CLOSED`, `INVALID_ROOM_STATE`, `USERNAME_TAKEN` или `ALREADY_IN_ROOM` — клиент читает кадр. Перед terminal close (кроме `1000`/`4001`) сервер обязан отправить `error`.

---

## 6. Что осознанно лежит вне use case

- **presentation:** коды и close-коды (`401` — HTTP, не WS; WS: `4401`, `4403`, `4404`, `4408`, `4409`, `4429`, `4500`, close `4001`), кадры `error`, валидация формата, `Cache-Control`, health/readiness, проверка JWT на входе (§0.1, §0.4, KC-A4…A6), join-timeout 5 c (`JOIN_TIMEOUT` + close `4408`).
- **infrastructure:** RS256-ключи, PostgreSQL, Redis, coturn/TURN, реализация всех портов.
- **домен:** физика и коллизии (FR-07/08, KC-C*), гол/счёт/респавн (FR-09), геометрия (KC-G1), `forfeit`/`abort` как фиксация результата (§11).
- **v2 (вне MVP):** FR-16/17 (квесты, монеты), загрузка картинки аватара, N>2 игроков, регистрация логин/пароль.
- **won't-have (вне v1):** FR-21 (запрет подключения конкретного игрока) — владельца в MVP нет.

---

## 7. Текущие расхождения docs ↔ код

Это не «дырки в требованиях», а очередь реализации. Список нужен, чтобы статус `реализован` не читался как «весь контракт уже работает».

- **Транспорт не собран.** `backend/src/app/main.py` пуст: `FastAPI`-приложение не создаётся, `register_exception_handlers` не вызывается, `presentation/v1/router.py` не подключается. `http/router.py` и `ws/handlers.py` — только docstring'и; `auth.py`, `rooms.py`, `leaderboard.py` не содержат роутов. Поэтому health/readiness и `presentation/errors.py` существуют как модули, но недоступны по HTTP, а WS-сценарии нельзя вызвать.
- **`CreateRoomUseCase`** проверяет `rate_limiter` до `find_by_id`, поэтому 429 может маскировать 401. Контракт §0.6 требует порядок 401 → 429 → 409.
- **`GetRoomUseCase`** — пустой dataclass; `GetRoomQuery.player_id` обязателен, хотя §1.5 разрешает анонимный просмотр; `clock` отсутствует, TTL на read-path не проверяется; `RoomDetailsResult` создан, но не используется.
- **`RoomRepository`** не имеет `save(room)` и `find_expired(now)`; `RoomRecord` — frozen read model. Join/Ready/Leave/Expire не могут сохранить изменение агрегата. Нет optimistic lock или атомарного join: два одновременных join могут оба пройти проверку `2/2`.
- **`Room.mark_ready`** не проверяет `is_waiting`: `ready`/`unready` после старта не даёт `INVALID_ROOM_STATE`, как требует §2.3. Проверка должна быть в домене, иначе use case сможет обойти правило.
- **`HandleHeartbeatUseCase`** не имеет `connection_registry`/last-seen; **`ExpireIdleRoomsUseCase`** — `find_expired` и sweep-интервала; **`FinishMatchUseCase`** — `clock`, а `Match._finalize` ставит `ended_at = datetime.now` (`match.py:388`). `GameRulesConfig` уже содержит `room_sweep_interval`/`grace_reconnect`, но их никто не читает.
- **`application/exceptions.py`**: дубль `NotInRoomError` удалён (остался доменный тип). `JoinTimeoutError` добавлен, но `presentation/errors.py` его не маппит (нужен 408/4408), и WS-handler его пока не поднимает.
- **`presentation/errors.py`** ищет точный тип (не MRO): неизвестная `DomainError` отдаёт 400 вместо 500, `InvalidRoomStateError`/`JoinTimeoutError` отсутствуют в HTTP-таблице; `409` без доменной ошибки превращается в `ROOM_CLOSED` вместо 500; `405` → `VALIDATION_ERROR` вместо `METHOD_NOT_ALLOWED`; `415`/`503` не заведены и падают в `VALIDATION_ERROR`/`SERVER_ERROR`; WS-таблица не содержит `INVALID_ROOM_STATE`, `USERNAME_TAKEN`, `ALREADY_IN_ROOM`, `TOO_MANY_REQUESTS`, `JOIN_TIMEOUT`; `details` не сериализуется через `jsonable_encoder`. Health 503 со своим конвертом — наоборот, соответствует контракту (исключение §0.2).
- **`CreateGuestPlayerUseCase` и `GetRoomUseCase`** не принимают `rate_limiter` (и `client_ip` в команде гостя); лимиты `POST /auth/guest` и `GET /rooms/{code}` из §0.6 не применяются. Ключи `guest_auth_per_minute`/`room_lookup_per_minute` в `GameRulesConfig` уже есть, но не читаются.
- **`GameRulesConfig`** содержит `join_room_per_minute`, `room_sweep_interval`, `cursor_abuse_*`, `join_room_timeout`, `grace_reconnect`, но use cases/WS их не читают: лимит `join_room`, sweep и abuse-порог пока не реализованы.
- **WS-обработчики** (`join_room`, `ready`, `cursor_move`, `webrtc_*`, `heartbeat`) не реализованы; таблица ошибок §2.3 — контракт для их реализации.
- **Порты** `leaderboard_repository`, `match_repository`, `match_store`, `realtime_gateway`, `connection_registry` описаны, но файлов ещё нет.
