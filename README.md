# WebCam Potato

Two players use webcam-powered cursors to hit a shared potato. The browser sends input over WebSocket, FastAPI runs the match, and WebRTC carries the camera streams. (Два игрока отбивают картошку курсорами с веб-камерой. Сервер ведёт матч, а WebRTC передаёт видео.)

## Play on two PCs over Wi-Fi (два ПК в одной сети)

Docker запускается только на одном ПК — **хосте**. Команды для одного компьютера публикуют игру на `127.0.0.1:5173`. Чтобы друг смог открыть игру, опубликуйте nginx на Wi-Fi-адресе хоста. Для игры с камерой обоим браузерам нужен доверенный HTTPS. [Требования браузера к камере](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia#security)

1. **Узнайте IPv4 хоста.** В Windows запустите `ipconfig` и возьмите IPv4 адаптера Wi-Fi. Ниже используется пример `192.168.1.10`. Подставьте свой IP в сертификат, конфигурацию и адреса. Оба ПК должны видеть друг друга в сети. Гостевой Wi-Fi может изолировать устройства.
2. **На хосте выпустите HTTPS-сертификат.** Установите mkcert и выполните команды из корня репозитория в PowerShell. Если играете с аватарами по HTTP, пропустите этот шаг. [Установка mkcert](https://github.com/FiloSottile/mkcert#installation)

   ```powershell
   New-Item -ItemType Directory -Force ./infrastructure/certs/lan.local
   mkcert -install
   mkcert -cert-file ./infrastructure/certs/lan.local/fullchain.pem -key-file ./infrastructure/certs/lan.local/privkey.pem 192.168.1.10
   mkcert -CAROOT
   ```

   Передайте другу только `rootCA.pem` из каталога, который напечатала последняя команда. На втором Windows-ПК добавьте его в доверенные корневые сертификаты текущего пользователя командой `certutil -user -addstore Root .\rootCA.pem` из папки с файлом и перезапустите браузер. Храните `rootCA-key.pem` и `privkey.pem` на хосте. [Доверие сертификату на другом устройстве](https://github.com/FiloSottile/mkcert#installing-the-ca-on-other-systems)
3. **Задайте общий адрес.** Замените соответствующие строки в `backend/.env.local`. На обычной домашней сети оставьте `TURN_ENABLED=false`. Для HTTP с аватарами замените `https` на `http` в обеих строках.

   ```dotenv
   FRONTEND_URL=https://192.168.1.10:5173
   CORS_ALLOW_ORIGINS=["https://192.168.1.10:5173"]
   ```

4. **Создайте `docker-compose.lan.local` в корне репозитория.** Этот локальный файл подключает существующую TLS-конфигурацию nginx и публикует порт 5173 на Wi-Fi-адресе хоста. Нужен Docker Compose 2.24.4 или новее. Для HTTP с аватарами оставьте только `services.web.ports` и замените конечный порт `:443` на `:80`. [Compose override](https://docs.docker.com/reference/compose-file/merge/#replace-value)

   ```yaml
   services:
     web:
       ports: !override
         - "192.168.1.10:5173:443"
       volumes:
         - ./infrastructure/nginx/https.conf:/etc/nginx/game-tls/https.conf:ro
         - ./infrastructure/certs/lan.local:/etc/nginx/game-certs:ro
       healthcheck:
         test: ["CMD", "wget", "-q", "--no-check-certificate", "-O", "/dev/null", "https://127.0.0.1/"]
   ```

5. **Примените настройки на хосте.** Если стек уже запущен по инструкции ниже, достаточно одной команды. Существующие образы и JWT-ключи используются повторно. При первом запуске сначала соберите образы и сгенерируйте ключи по разделу [«Run locally»](#run-locally-локальный-запуск).

   ```powershell
   docker compose --env-file backend/.env.local -f docker-compose.yml -f docker-compose.lan.local up -d --wait
   ```

   Если второй ПК не подключается, разрешите входящий TCP 5173 на хосте для частной сети и проверьте, что Wi-Fi не изолирует клиентов. На роутере пробрасывать порт в интернет не требуется.
6. **Откройте один адрес на обоих ПК.** Сначала проверьте `https://192.168.1.10:5173/health/ready` (для аватаров по HTTP используйте `http://`). Затем откройте игру по этому же адресу без `/health/ready`. Войдите под разными никами. Для видео включите камеру на экране комнаты **до** её создания или входа. Один игрок создаёт комнату, второй входит по коду или ссылке, затем оба нажимают «Готов».

### Когда Wi-Fi раздаёт телефон

Включите точку доступа на телефоне и подключите к ней **оба ПК**. Телефон раздаёт сеть. Хост игры — ПК с Docker. В шаге 1 возьмите IPv4 адаптера Wi-Fi **на этом ПК после подключения к телефону**. IP телефона обычно указан в `ipconfig` как «Основной шлюз». Если после переподключения IPv4 ПК изменился, обновите его в `backend/.env.local`, в `docker-compose.lan.local` и, для HTTPS, перевыпустите сертификат на новый IP. Затем повторите шаг 5.

После шага 5 откройте `/health/ready` по этому адресу на ПК с Docker. На втором Windows-ПК проверьте доступ к порту, подставив тот же IP. [Проверка TCP-порта в PowerShell](https://learn.microsoft.com/powershell/module/nettcpip/test-netconnection)

```powershell
Test-NetConnection 192.168.1.10 -Port 5173
```

- **`TcpTestSucceeded: True`** — продолжайте с шага 6. Для камер по-прежнему нужен HTTPS с доверенным сертификатом на обоих ПК.
- **`TcpTestSucceeded: False`** — если `/health/ready` открывается на хосте, проверьте входящий TCP 5173 в брандмауэре Windows для активного сетевого профиля. При необходимости разрешите доступ с IP второго ПК. Если точка доступа изолирует подключённые устройства, подключите оба ПК к обычному роутеру без изоляции клиентов или соедините их по Ethernet. Прямой LAN-запуск через такую точку доступа не заработает и в режиме с аватарами.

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
