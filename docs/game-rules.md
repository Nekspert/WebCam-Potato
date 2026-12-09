# WebCam Potato — Game Rules (единый источник истины)

> **Для агентов и разработчиков.** Это канонический источник истины о **правилах игры** (геймплей, физика, счёт, завершение матча, анти-чит, дисконнекты).
> Перед любой правкой `backend/src/app/domain/**`, относящейся к геймплею (`Match`, `Potato`, `Cursor`, физика, счёт, результат), прочитай этот файл.
> Правила, зафиксированные здесь, согласованы с `docs/api-contract.md` §2.5–§2.7, §3, §4, §5 и `docs/architecture.md` Этапы 13–19.
> **Приоритет при конфликте:** `docs/api-contract.md` → `docs/game-rules.md` → `docs/architecture.md`. Это отступление от «Архитектура главнее» осознанное: игра — это контракт с клиентом.

**Где это живёт в коде:** `backend/src/app/domain/` — игровая логика и физика; настраиваемые числа — `GameRulesConfig` в `backend/src/app/core/config.py`.

---

## 1. Область и глоссарий

| Термин | Смысл |
|---|---|
| **Arena** | круг в квадрате `[0,1]×[0,1]`: центр `(0.5, 0.5)`, радиус `0.5`; стены отражают картошку |
| **Sector** | равная доля арены игрока (в матче на троих — треть круга), на её периметре стоит **Basket** |
| **Basket** | корзина игрока: окружность на периметре; попадание в неё = **игрок пропустил** |
| **Potato** | картошка — единственный общий объект с позицией и скоростью (entity) |
| **Cursor** | курсор игрока (точка + радиус); позицию задаёт клиент, сервер валидирует |
| **Score** | число **пропущенных** голов; **меньше — лучше** |
| **Match** | агрегат игрового раунда (authoritative server) |
| **Room** | лобби (WAITING / RUNNING / FINISHED); матч стартует из него |

---

## 2. Система координат и соглашения

1. Всё — в нормализованных единицах: арена `[0,1]×[0,1]`, круг вписан. Позиции картошки, курсоров и корзин передаются только так (§3 контракта).
2. **Углы:** градусы, `0°` — направление `+x` (вправо), отсчёт **по часовой стрелке**, `y` растёт вниз (экранная система). Точка на периметре: `x = cx + R·cos θ`, `y = cy + R·sin θ`.
3. Углы нужны только клиенту для отрисовки территории; физика сервера работает с **точками корзин**, а не с углами.
4. Сектор и корзина игрока строятся сервером в `game_started.geometry` (KC-G1): клиент ничего не хардкодит.

**Ориентация на экране — правило клиента, не домена.** В серверной системе координат геометрия матча едина для обоих игроков. При отображении клиент обязан располагать локального игрока снизу; если его сектор задан сверху, клиент поворачивает отображение всего поля на 180° и обратно преобразует отправляемые координаты `cursor_move`. Подробный контракт преобразования — `docs/api-contract.md` §3, п.7.

---

## 3. Константы (`GameRulesConfig`)

Значения по умолчанию = `docs/api-contract.md` §4. Изменяются только через конфиг (`GAME_*` env), не хардкодом.

| Правило (`GameRulesConfig`) | Env | Значение | Назначение |
|---|---|---|---|
| `autostart` | `GAME_AUTOSTART` | 3 | сек — дедлайн автостарта после готовности всех игроков (FR-03/20) |
| `max_players` | `GAME_MAX_PLAYERS` | 3 | матч на троих |
| `match_duration` | `GAME_MATCH_DURATION` | 90 | сек — длительность матча |
| `room_existing_timeout` | `GAME_ROOM_EXISTING_TIMEOUT` | 360 | сек — TTL `waiting`-лобби от `created_at`; `running`/`finished` не sweep-ятся; `0` — мгновенное истечение (только тесты) |
| `rooms_per_minute` | `GAME_ROOMS_PER_MINUTE` | 5 | попыток `POST /rooms` на игрока за окно 60 с (лимит создания комнат, §1.4) |
| `join_room_timeout` | `GAME_JOIN_ROOM_TIMEOUT` | 5 | сек — ожидание `join_room` после WS-open |
| `grace_reconnect` | `GAME_GRACE_RECONNECT` | 10 | сек — окно переподключения |
| `tick_rate` | `GAME_TICK_RATE` | 60 | тиков/с |
| `respawn_delay_ms` | `GAME_RESPAWN_DELAY_MS` | 800 | мс — пауза до респавна картошки |
| `heartbeat_interval` | `GAME_HEARTBEAT_INTERVAL` | 5 | сек — период `ping` |
| `heartbeat_timeout` | `GAME_HEARTBEAT_TIMEOUT` | 15 | сек — порог молчания (нет кадров ≥ порога → close `4001` + `player_disconnected`) |
| `arena_radius` | `GAME_ARENA_RADIUS` | 0.5 | радиус арены |
| `potato_radius` | `GAME_POTATO_RADIUS` | 0.035 | радиус картошки |
| `cursor_radius` | `GAME_CURSOR_RADIUS` | 0.055 | радиус курсора |
| `basket_radius` | `GAME_BASKET_RADIUS` | 0.08 | радиус корзины |
| `potato_base_speed` | `GAME_POTATO_BASE_SPEED` | 0.5 | ед./с — базовая (и минимальная) скорость |
| `potato_max_speed` | `GAME_POTATO_MAX_SPEED` | 1.5 | ед./с — cap скорости (защита физики) |
| `cursor_max_speed` | `GAME_CURSOR_MAX_SPEED` | 3.0 | ед./с — анти-чит «телепорт» |
| `cursor_rate_limit` | `GAME_CURSOR_RATE_LIMIT` | 120 | `cursor_move`/с |
| `cursor_bounce_transfer` | `GAME_CURSOR_BOUNCE_TRANSFER` | 0.6 | доля нормальной скорости курсора, добавляемая отскоку |
| `wall_restitution` | `GAME_WALL_RESTITUTION` | 1.0 | упругость стен (1.0 = без потерь) |
| `rng_seed` | `GAME_RNG_SEED` | `null` | детерминизм физики в тестах/реплеях |

### 3.1 TTL и лимиты (целевые значения)

Эти значения описаны контрактом (`api-contract.md` §0.6, §4). Ключи конфига уже есть в `GameRulesConfig` и читаются реализованными use case: `guest_auth_per_minute` — `CreateGuestPlayerUseCase`, `room_lookup_per_minute` — `GetRoomUseCase`. Лимиты `join_room` и `cursor_move` применяет WS-слой (`JoinRoomUseCase`, `ProcessCursorMoveUseCase`); malformed-кадры считает endpoint через общий `RateLimiter`. Статус — `use-case-coverage.md` §5.1, §7.

| Ключ | Env | Значение | Назначение |
|---|---|---|---|
| `guest_auth_per_minute` | `GAME_GUEST_AUTH_PER_MINUTE` | 10 | `POST /auth/guest`, client IP |
| `room_lookup_per_minute` | `GAME_ROOM_LOOKUP_PER_MINUTE` | 30 | `GET /rooms/{code}`, client IP (анти-скан 4-символьного кода) |
| `join_room_per_minute` | `GAME_JOIN_ROOM_PER_MINUTE` | 10 | WS `join_room`, `player_id` |
| `malformed_frame_limit` | `GAME_MALFORMED_FRAME_LIMIT` | 10 | битые/неуместные WS-кадры на `player_id` за окно |
| `malformed_frame_window` | `GAME_MALFORMED_FRAME_WINDOW` | 60 | сек — окно счётчика malformed-кадров |
| `room_sweep_interval` | `GAME_ROOM_SWEEP_INTERVAL` | 30 | сек — период фонового поиска истёкших `waiting`-комнат |
| `cursor_abuse_factor` | `GAME_CURSOR_ABUSE_FACTOR` | 2 | порог abuse = `factor × cursor_rate_limit` |
| `cursor_abuse_window` | `GAME_CURSOR_ABUSE_WINDOW` | 5 | сек — сколько держится превышение до close `4429` |

**TTL комнаты.** `expires_at = created_at + room_existing_timeout`; это TTL **`waiting`-лобби от создания**, а не «пустой комнаты»: host становится участником сразу, поэтому ноль игроков не бывает. `running` и `finished` по TTL не удаляются — ими владеет матч/host. `0` — мгновенное истечение, допустимо только в тестах. Фоновый sweep идёт каждые `room_sweep_interval` (30 с), но read-path (`GET /rooms/{code}`, `join_room`) обязан проверять `expires_at` сам: между проходами нельзя пускать в истёкшую комнату.

**Rate limit.** `cursor_move` до 120/с: лишние сэмплы дропаются без error. Если частота ≥ `cursor_abuse_factor × cursor_rate_limit` (240/с) держится `cursor_abuse_window` (5 с) подряд, сервер отправляет `error{TOO_MANY_REQUESTS}` и закрывает WS `4429`; клиент делает backoff ≥5 с. `join_room` — 10/60 с на игрока, при превышении error + close `4429`; REST-лимиты — `api-contract.md` §0.6.

---

## 4. Жизненный цикл матча

```
MatchState: WAITING → ACTIVE → ENDED | ABORTED
```

- **WAITING** — создан из комнаты (`Match.create_from_room`), ещё не запущен.
- **ACTIVE** — `start(rules, now)` построил геометрию/курсоры/счёт, заспавнил картошку, пошёл таймер.
- **ENDED** — дошёл до конца: `timer` (истёк таймер) или `forfeit` (соперник ушёл). Результат есть, статистика пишется.
- **ABORTED** — доиграть не удалось (оба ушли / host закрыл комнату). Результата нет, не сохраняется.

`FinishReason` различает причины: `timer` / `forfeit` / `aborted` (иначе ничья и тех. слив неразличимы, §2.7).

Старт матча: `Room.start_match(now=...)` требует, чтобы все участники были `ready`, переводит комнату в `RUNNING` и отдаёт `Match` в состоянии `WAITING`; application-слой вызывает `match.start(rules, now=clock.now())`. Если кто-то не готов, домен поднимает `INVALID_ROOM_STATE`. Домен не знает про WebSocket и планировщик.

---

## 5. Конвейер тика (единственно верный порядок)

Каждый тик (`Match.tick(dt, *, now)`), 60 раз в секунду:

```
1. применить входы игроков      (уже лежат в курсорах: apply_cursor_input)
2. physics картошки             (интеграция + отскок от курсоров и стен)
3. collision                    (CCD/swept; см. §7)
4. goal                         (вход в корзину; см. §8)
5. score                        (+1 пропустившему) и respawn
6. проверка конца               (elapsed ≥ match_duration → финализация)
7. снапшот/события наружу       (game_state, goal_scored, respawn, match_finished)
```

`tick()` возвращает список доменных событий; рассылку делает presentation/application.

`now` — aware UTC-момент, который передаёт application (`Clock.now()`). Домен не читает системные часы: `started_at`/`ended_at` — метаданные, а таймер и синхронизация с фронтом идут по `elapsed_sec`/`seq`/`t`. Поэтому backend и frontend не зависят от расхождения часов.

**Важно (KC-SC4):** гол обрабатывается **до** проверки таймера — гол на последнем тике засчитывается.

---

## 6. Семантика счёта (не перепутать!)

- `score[player_id]` = **число пропущенных** голов (сколько раз картошка залетела в **его** корзину).
- **Меньше — лучше.** Победитель — у кого `score` **меньше**.
- В `game_state.score` и в `match_finished.players[].score` — то же число (пропущенные).
- Счёт ведёт только сервер; клиент не считает (§3 п.6).

---

## 7. Физика

1. **Спавн.** В центре `(0.5,0.5)`, случайное направление, скорость `potato_base_speed`.
2. **Интеграция.** `p' = p + v·dt` (нет трения; скорость постоянна между столкновениями).
3. **Отскок от стены (KC-G2).** Картошка не выходит за круг радиусом `arena_radius − potato_radius`; скорость отражается от радиальной нормали: `v' = v − (1+e)·(v·n)·n`, `e = wall_restitution`.
4. **Отскок от курсора (FR-07/08, KC-C1/C2).** Эластичное отражение от нормали `n` в точке касания (из центра курсора к картошке): `v' = v − 2·(v·n)·n`, затем добавляется доля нормальной скорости курсора: `v' += n · max(0, v_cursor·n) · cursor_bounce_transfer`. Угол отскока зависит от точки касания, сила — от скорости курсора.
5. **CCD / swept (KC-C3).** Столкновение ищется на **отрезке** пути картошки за `dt` (ray–circle), а не по конечной точке — быстрая картошка не «туннелирует» через тонкий курсор. За тик обрабатывается до 4 под-столкновений (после отскока остаток времени доводится до конца).
6. **Скорость после столкновения** клампится в `[potato_base_speed, potato_max_speed]`. Минимум-база ⇒ картошка не «залипает» (KC-SC2 закрыт конструктивно).
7. Если за тик не было столкновений/гола — позиция «доводится» до границы арены (страховка от вылета).

---

## 8. Гол и респавн

- **Гол (KC-C4, KC-SC1):** центр картошки вошёл в окружность корзины (`distance(potato, basket.center) ≤ basket.radius`).
- Владелец корзины **пропустил**: `score[basket.owner_id] += 1`. Событие `goal_scored { scored_by: соперник, conceded_by: владелец, score, potato_owner_reset: true }`.
- **Респавн:** картошка сразу возвращается в центр и становится **неактивной** на `respawn_delay_ms` (800 мс); по истечении — снова активна, случайное направление, базовая скорость. Событие `respawn { potato: {x:0.5,y:0.5}, delay_ms: 800 }`.
- Во время респавна курсоры двигаются, таймер идёт; картошка не коллизируется и не ловит голы.

---

## 9. Завершение и правило результата

```
timer = 0 (elapsed ≥ match_duration)
   ├── score A != score B → победитель = меньший score,  loser = больший,  wins++ / losses++
   └── score A == score B → draw, winner_id = NULL, wins/losses НЕ меняются
```

- Причина `timer` (FR-10, KC-SC3). Ничья — **штатный** исход, овертайма нет.
- `reason=forfeit` — соперник покинул/таймаут: оставшемуся победа (KC-D1). `score` остаётся как есть.
- `reason=aborted` — доиграть не удалось: статистика не пишется, `winner_id = NULL`.
- После финализации фиксируются `winner_id`, `loser_id`, `draw`, `finish_reason`, `ended_at` (из переданного `now`, не `datetime.now`).
- `matches_played` игрока — число **сохранённых** матчей (включая ничьи); `aborted` не сохраняется и не считается. Это **не** `wins + losses`: ничья увеличивает `matches_played`, но не меняет `wins`/`losses`.

---

## 10. Ввод курсора и анти-чит (FR-18, KC-M1…M4)

`Match.apply_cursor_input(player_id, x, y, *, now)` возвращает результат:

| Результат | Условие |
|---|---|
| `NOT_IN_MATCH` | матч не `ACTIVE` |
| `UNKNOWN_PLAYER` | `player_id` не участник матча |
| `OUT_OF_RANGE` | `x` или `y` вне `[0,1]` (KC-M1) |
| `RATE_LIMITED` | с прошлого принятого ввода прошло `< 1 / cursor_rate_limit` сек (KC-M3) |
| `TELEPORT` | скорость `> cursor_max_speed` между сэмплами; сэмпл **игнорируется**, курсор остаётся на последней валидной позиции (KC-M2) |
| `ACCEPTED` | позиция обновлена; вычислена скорость курсора (для отскока) |

Скорость курсора = `|p_new − p_prev| / Δt` по времени последнего **принятого** сэмпла. Телепорт не обновляет точку отсчёта, поэтому повторные телепорты продолжают отклоняться.

**Ошибки и закрытие.** `OUT_OF_RANGE` → non-terminal `error{VALIDATION_ERROR}` (`InvalidCursorPositionError`); `TELEPORT` и `RATE_LIMITED` — тихий дроп сэмпла (KC-M2/M3), курсор остаётся на последней валидной позиции. `NOT_IN_MATCH` маппится в non-terminal `INVALID_ROOM_STATE` (сэмпл дропается), `UNKNOWN_PLAYER` — в terminal `NOT_IN_ROOM` (`4403`, §2.3): `player_id` из JWT не участник матча. Устойчивый abuse ≥ `cursor_abuse_factor × cursor_rate_limit` в течение `cursor_abuse_window` → `TOO_MANY_REQUESTS` + close `4429` (KC-M4).

---

## 11. Дисконнект / переподключение / abort (KC-D1…D4)

- Обрыв WS **или** молчание ≥ `heartbeat_timeout` (15 с ≈ 3 пропущенных `ping`) → сервер закрывает соединение close `4001` и шлёт сопернику `player_disconnected { reason: "timeout", grace_sec: 10 }`; матч **не** ставится на паузу (время и счёт идут). Причина `timeout` — у idle-закрытия, `left` — у обычного обрыва.
- Возврат тем же `player_id` за `grace_reconnect` кадром `reconnect` → `match_resumed` всей комнате, вернувшемуся — раскладка и снапшот; игра продолжается (FR-19).
- Не вернулся за grace → `forfeit`: оставшемуся победа, `match_finished { reason: "forfeit" }`.
- Явный `leave_room` до старта/в лобби → `player_left`, без штрафа; в `running` — немедленный `forfeit` без grace (явный выход = отказ от переподключения).
- Оба ушли / host закрыл комнату → `abort()`: `match_finished { reason: "aborted" }`, матч не сохраняется.

Домен предоставляет `forfeit(player_id, now=...)` и `abort(now=...)`; таймеры grace/heartbeat ведёт application/infrastructure (Redis), домен только фиксирует результат.

---

## 12. Доменные события и мэппинг на wire

| Доменное событие | Wire (`api-contract.md`) |
|---|---|
| `GoalScored(scored_by, conceded_by, score, potato_owner_reset)` | `goal_scored` (§2.4) |
| `Respawn(potato, delay_ms)` | `respawn` (§2.4) |
| `MatchFinished(match_id, reason, winner_id, loser_id, draw, score)` | `match_finished` (§2.7) |
| `Match.to_game_state()` | `game_state` (§2.6) |
| `Geometry.to_dict()` | `game_started.data.geometry` (§2.5) |

---

## 13. Каталог корнер-кейсов → решение

| Код | Кейс | Решение в домене |
|---|---|---|
| KC-SC1 | гол в корзину B → B пропустил | `score[B] += 1`, счёт одинаков у обоих |
| KC-SC2 | картошка застряла | конструктивно исключено: скорость ≥ `potato_base_speed` (§7.6) |
| KC-SC3 | timer=0, разный/равный счёт | §9: winner = меньший score; равенство → draw |
| KC-SC4 | гол одновременно с таймером | §5: goal до проверки таймера |
| KC-C1 | удар по центру | отражение от нормали + доля скорости курсора |
| KC-C2 | скольжение по касательной | нормальная компонента мала ⇒ слабый отскок |
| KC-C3 | туннелирование | swept/CCD по отрезку пути (§7.5) |
| KC-C4 | попадание в корзину | §8: гол + респавн |
| KC-G2 | выход за круг | отражение от стены (§7.3) |
| KC-M1 | x/y вне [0,1] | `OUT_OF_RANGE` |
| KC-M2 | телепорт | `TELEPORT`, позиция не меняется |
| KC-M3 | спам >120/с | `RATE_LIMITED`, лишний сэмпл дропается без close |
| KC-M4 | устойчивый abuse | ≥240/с 5 с подряд → `TOO_MANY_REQUESTS` + close `4429` |
| KC-D1 | ragequit | `forfeit` |
| KC-D3 | реконнект | grace ведёт application; домен — `forfeit` по истечении |
| KC-D4 | оба ушли | `abort` |

---

## 14. Принятые решения по неоднозначностям

Там, где контракт задавал константы, но не формулы/порядок, принято следующее (все — настраиваемые через `GameRulesConfig`):

1. **Стартовое направление картошки** — случайное; `rng_seed` даёт детерминизм в тестах.
2. **Формула отскока от курсора** — отражение от нормали + перенос доли нормальной скорости курсора (§7.4).
3. **CCD** — swept ray–circle по отрезку пути (§7.5).
4. **Гол** — «центр картошки внутри окружности корзины» (§8).
5. **Респавн** — картошка в центре, неактивна `respawn_delay_ms`, затем активна (§8).
6. **Порядок тика** — §5 (goal до timer).
7. **Скорости** — интеграция без трения; кламп в `[base, max]` (§7.6).
8. **Анти-чит** — по времени последнего принятого сэмпла (§10).
9. **Ничья** — штатный исход, статистика не меняется (§9).
10. **TTL комнаты** — `waiting` от `created_at`, не «пустая комната»; `running`/`finished` не sweep-ятся; `0` — только тесты (§3.1).
11. **Rate limit** — `cursor_move` 120/с с дропом, abuse ≥240/с 5 с → `4429`; `join_room` 10/60 с → `4429`; REST — `api-contract.md` §0.6.
12. **Ошибки WS** — `error` перед terminal close; `VALIDATION_ERROR` non-terminal; close-коды `4401/4403/4404/4408/4409/4429/4500` (`api-contract.md` §0.3).

Все эти константы и формулы изолированы в домене и тюнятся конфигом, поэтому «ощущение» игры (скорости, упругость, задержка респавна) меняется без правки кода.
