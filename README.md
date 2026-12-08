# WebCam Potato

Two players use webcam-powered cursors to hit a shared potato. The browser sends input over WebSocket, FastAPI runs the match, and WebRTC carries the camera streams. (Два игрока отбивают картошку курсорами с веб-камерой. Сервер ведёт матч, а WebRTC передаёт видео.)

## Run locally (локальный запуск)

Use Docker with Linux containers and Compose 2.24.4 or newer. From the repository root, copy `backend/.env.local.example` to `backend/.env.local` on first setup. The template's origin matches the default web port, 5173. (При первой установке скопируйте шаблон. Существующий файл с настройками можно использовать повторно.)

```sh
docker compose --env-file backend/.env.local build api web
docker compose --env-file backend/.env.local run --rm --no-deps --user 0:0 -v "./backend/certs:/app/certs" api sh -ec 'python scripts/generate_keys.py && chown 10001 /app/certs/jwt_private.pem'
docker compose --env-file backend/.env.local up -d --wait
```

Run the middle command once, when the key pair is absent. The API reads these keys from a read-only mount as UID 10001. On Linux an existing private key with mode 0600 must be readable by this UID. (Ключи создаются один раз и сохраняются при перезапуске.)

Open [the game](http://localhost:5173) in two browser profiles, use different nicknames, create a room and join it with the invite link. Both clients connect to nginx on the same origin. The Compose build uses the real API and WebSocket even if a separate Vite development server uses mocks. (Для проверки вдвоём на одном компьютере откройте два профиля браузера, войдите под разными именами и используйте общую комнату.)

| What to check | Local address |
|---|---|
| SPA, REST and room WebSocket | `http://localhost:5173`, `/api/v1/…`, `/api/v1/ws/{code}` |
| PostgreSQL and Redis readiness through nginx | [localhost:5173/health/ready](http://localhost:5173/health/ready) |
| Interactive API documentation | [localhost:8000/docs](http://localhost:8000/docs) |
| Host-side development database and Redis | `127.0.0.1:5432`, `127.0.0.1:6379` |

The API applies `alembic upgrade head` at startup, then starts one Uvicorn worker. Match loops and socket connections belong to that process. PostgreSQL keeps results in the `pgdata` volume. Use `docker compose down` to stop the stack and preserve those results. (Миграции применяются перед стартом API. Один worker обслуживает активные комнаты, а PostgreSQL хранит результаты между перезапусками.)

For two devices, give both browsers the same trusted HTTPS origin and set it in `FRONTEND_URL` and `CORS_ALLOW_ORIGINS`. An HTTPS tunnel to the local web port can carry HTTP and WebSocket. Media uses direct ICE candidates or TURN. [LAN setup and camera requirements](docs/api-contract.md#195-пошагово-игра-вдвоём-по-wi-fi-и-в-интернете)

## Deploy with TLS and TURN (публичный сервер)

1. Point the game and TURN DNS names at the server. Provide each service a directory with `fullchain.pem` and `privkey.pem` for its DNS name. Each mounted directory must contain the certificate material or valid in-mount links. Grant the coturn container's `nobody` user read access to its TLS key.
2. Copy `backend/.env.prod.example` to `backend/.env.prod`. Set `FRONTEND_URL` and `CORS_ALLOW_ORIGINS` to the public HTTPS origin. Set `TURN_URLS` to e.g. `["turns:turn.example.com:5349?transport=tcp","turn:turn.example.com:3478?transport=udp"]` and `STUN_URLS` to the corresponding STUN address.
3. Supply `POSTGRES_PASSWORD`, `REDIS_PASSWORD` and `TURN_STATIC_AUTH_SECRET` from the deployment environment. Use a random hex secret for TURN. Set `TURN_EXTERNAL_IP` to the public relay IPv4 address, `WEB_TLS_DIR` and `TURN_TLS_DIR` to the certificate directories, and optionally `JWT_KEY_DIR` to the directory holding the RS256 pair. The API and coturn receive the same TURN secret.
4. Open TCP 80/443 for nginx, TCP and UDP 3478/5349 for coturn, and UDP 49160–49200 for relay allocations. Forward the same relay ports unchanged through the host firewall and any upstream NAT. A public HTTPS tunnel alone carries the page and signalling.

```sh
docker compose --env-file backend/.env.prod -f docker-compose.yml -f docker-compose.prod.yml config --quiet
docker compose --env-file backend/.env.prod -f docker-compose.yml -f docker-compose.prod.yml up -d --build --wait
```

Check `https://<game-host>/health/ready` for `postgres: ok` and `redis: ok`. Join the same room from two networks, allow both cameras, and inspect the selected ICE pair in `chrome://webrtc-internals` or `about:webrtc`. A `relay` candidate confirms that media traverses TURN. After TLS renewal, reload nginx and restart coturn to pick up the replacement certificate. (Проверка готовности подтверждает доступ к БД и Redis. Для проверки TURN нужны два клиента и выбранная пара ICE с типом `relay`.)

## Integration checks (проверки)

Backend CI runs Ruff, mypy and pytest against a dedicated PostgreSQL database and Redis. To run integration tests locally, set `TEST_DATABASE_URL` to a disposable `postgresql+asyncpg://…` database and `TEST_REDIS_URL` to a dedicated Redis database, then run `poetry run pytest -m integration` from `backend/`. Docker CI builds both images and checks readiness, the invite route, two guest logins, and a full WebSocket match through nginx with a persisted result. [API contract](docs/api-contract.md) · [Architecture](docs/architecture.md)
