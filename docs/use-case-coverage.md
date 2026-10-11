# Матрица покрытия: use case ↔ требования и контракт

Документ связывает каждый use case с его источниками требований:

- `requirements/solutions/first/ЛАБ-1-отчёт.md` — US/FR/NFR (единая нумерация);
- `docs/api-contract.md` — §1 (REST), §2 (WS), §4 (константы), §5 (корнер-кейсы);
- `docs/game-rules.md` — правила геймплея, константы, порядок тика.

Сам список use case — в `docs/Архитектура Fullstack проекта WebCam Potato.md` §4.

**Правило покрытия.** У каждого входа (REST/WS), у каждого серверного триггера (таймер, TTL, дедлайн) и у каждого корнер-кейса §5 есть ровно один владелец. Владельцем может быть не только use case, но и домен, presentation или infrastructure — тогда это указано явно. Если у требования нет владельца — это дырка в MVP.

---

## 1. Use case → источники

| Use case | Триггер | FR/NFR | Контракт | KC |
|---|---|---|---|---|
| `CreateGuestPlayerUseCase` | `POST /api/v1/auth/guest` | FR-01 | §1.2 | KC-A1…A3 |
| `GetCurrentPlayerUseCase` | `GET /api/v1/players/me` | — (нужен §1.3) | §1.3 | — |
| `CreateRoomUseCase` | `POST /api/v1/rooms` | FR-02 | §1.4 | KC-R1, KC-R2 |
| `GetRoomUseCase` | `GET /api/v1/rooms/{code}` | FR-02 | §1.5 | KC-R3 |
| `DeleteRoomUseCase` | `DELETE /api/v1/rooms/{code}` | FR-02 | §1.6 | KC-R4 |
| `GetLeaderboardUseCase` | `GET /api/v1/leaderboard` | FR-12 | §1.7 | KC-L1, KC-L2 |
| `GetRtcConfigUseCase` | `GET /api/v1/rtc/config` | FR-14 | §1.8 | KC-W3 |
| `JoinRoomUseCase` | `join_room` | FR-02, FR-15 | §2.3, §2.4 | KC-J1, KC-R5, KC-W2 |
| `SetReadyUseCase` | `ready` / `unready` | FR-03, FR-20 | §2.3, §2.4 | KC-S1, KC-S2 |
| `LeaveRoomUseCase` | `leave_room` | FR-13 | §2.3, §2.4 | KC-D2 |
| `ProcessCursorMoveUseCase` | `cursor_move` | FR-18 (фронт — FR-05) | §2.3 | KC-M1…M4 |
| `RelayWebRtcSignalUseCase` | `webrtc_*` / `ice_candidate` | FR-06, FR-14 | §2.3, §2.4 | KC-W4 |
| `HandleHeartbeatUseCase` | `ping` | — (нужен R-09/KC-D1) | §2.3 | KC-D1 |
| `StartMatchUseCase` | 2× `ready` / дедлайн автостарта | FR-03, FR-04, FR-20 | §2.5 | KC-S1, KC-S3, KC-G1 |
| `RunMatchLoopUseCase` | тик 60 Гц | FR-06…FR-09, NFR-01 | §2.6 | KC-SC1…SC4, KC-SYNC1, KC-SYNC2 |
| `FinishMatchUseCase` | истёк таймер / forfeit / abort | FR-10, FR-11 | §2.7 | KC-SC3, KC-D1, KC-D4 |
| `ExpireIdleRoomsUseCase` | TTL пустой комнаты (фоновый) | — (нужен §1.4/KC-R6) | §1.4 | KC-R6 |
| `HandleDisconnectUseCase` | WS-close / idle-timeout | FR-13, NFR-05 | §2.4 | KC-D1, KC-D4 |
| `HandleReconnectUseCase` | reconnect в окне grace | FR-19, NFR-05 | §2.4 | KC-D3, KC-SYNC1 |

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
| FR-11 сохранение результата | `FinishMatchUseCase` → `match_repository` |
| FR-12 лидерборд TOP-100 | `GetLeaderboardUseCase` |
| FR-13 дисконнект + уведомление | `HandleDisconnectUseCase` |
| FR-14 WebRTC-сигналинг | `RelayWebRtcSignalUseCase` + `GetRtcConfigUseCase` |
| FR-15 режим аватара | `JoinRoomUseCase` (`avatar_mode`); загрузка картинки — **v2** |
| FR-16 / FR-17 квесты и монеты | **v2** (вне MVP) |
| FR-18 анти-чит курсора | `ProcessCursorMoveUseCase` (+ `rate_limiter`) |
| FR-19 переподключение | `HandleReconnectUseCase` |
| FR-20 автостарт при 2× ready | `SetReadyUseCase` → `StartMatchUseCase` |
| NFR-01 60 Гц / ≥10 комнат | `RunMatchLoopUseCase` + архитектура (single worker, R-05) |
| NFR-02 TTI < 3 c | **фронт** (вне backend) |
| NFR-03 медиа не через сервер | `RelayWebRtcSignalUseCase`, `GetRtcConfigUseCase` (signaling-only) |
| NFR-04 JSON/REST/p95/coverage | **presentation** / **тесты** (не use case) |
| NFR-05 graceful disconnect | `HandleDisconnectUseCase`, `HandleReconnectUseCase` |
| NFR-06 персистентность | `FinishMatchUseCase` + `player_repository`, `match_repository` |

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
| KC-R6 (TTL пустой комнаты) | `ExpireIdleRoomsUseCase` |
| KC-J1 | `JoinRoomUseCase` |
| KC-S1, KC-S2 | `SetReadyUseCase` + `StartMatchUseCase` |
| KC-S3 | `HandleDisconnectUseCase` (`waiting`) |
| KC-M1…M4 | `ProcessCursorMoveUseCase` (+ `rate_limiter`; close `4409` — presentation) |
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

| Use case | Порты |
|---|---|
| `CreateGuestPlayerUseCase` | `player_repository`, `token_service` |
| `GetCurrentPlayerUseCase` | `player_repository` |
| `CreateRoomUseCase` | `room_repository`, `code_generator`, `player_repository`, `clock`, `rate_limiter` |
| `GetRoomUseCase` | `room_repository` |
| `DeleteRoomUseCase` | `room_repository`, `realtime_gateway` (+ `FinishMatchUseCase`) |
| `GetLeaderboardUseCase` | `leaderboard_repository` |
| `GetRtcConfigUseCase` | `clock` (TTL TURN-credentials) |
| `JoinRoomUseCase` | `room_repository`, `player_repository`, `realtime_gateway`, `clock` |
| `SetReadyUseCase` | `room_repository`, `realtime_gateway` (+ `StartMatchUseCase`) |
| `LeaveRoomUseCase` | `room_repository`, `realtime_gateway` (+ `FinishMatchUseCase`) |
| `ProcessCursorMoveUseCase` | `room_repository`, `rate_limiter`, `clock` (+ домен `Match`) |
| `RelayWebRtcSignalUseCase` | `room_repository`, `realtime_gateway` |
| `HandleHeartbeatUseCase` | `room_repository`, `clock` |
| `StartMatchUseCase` | `room_repository`, `realtime_gateway`, `clock` (+ `RunMatchLoopUseCase`) |
| `RunMatchLoopUseCase` | `clock`, `realtime_gateway` (+ `FinishMatchUseCase`) |
| `FinishMatchUseCase` | `match_repository`, `player_repository`, `realtime_gateway` |
| `ExpireIdleRoomsUseCase` | `room_repository`, `realtime_gateway`, `clock` |
| `HandleDisconnectUseCase` | `room_repository`, `realtime_gateway`, `clock` (+ `FinishMatchUseCase`) |
| `HandleReconnectUseCase` | `room_repository`, `realtime_gateway`, `clock` |

---

## 6. Что осознанно лежит вне use case

- **presentation:** коды и close-коды (`401`, `4401`, `4404`, `4409`, `4500`, close `4001`), кадры `error`, валидация формата, `Cache-Control`, health/readiness, проверка JWT на входе (§0.1, §0.4, KC-A4…A6), join-timeout 5 c (close `4401`).
- **infrastructure:** RS256-ключи, PostgreSQL, Redis, coturn/TURN, реализация всех портов.
- **домен:** физика и коллизии (FR-07/08, KC-C*), гол/счёт/респавн (FR-09), геометрия (KC-G1), `forfeit`/`abort` как фиксация результата (§11).
- **v2 (вне MVP):** FR-16/17 (квесты, монеты), загрузка картинки аватара, N>2 игроков, регистрация логин/пароль.
