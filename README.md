# WebCam Potato

Два или три игрока отбивают общую картошку курсорами с веб-камерой. Браузер отправляет ввод по WebSocket, FastAPI ведёт матч, WebRTC передаёт видео. (Two or three players hit a shared potato with webcam-driven cursors.)

## Быстрый старт

Все команды выполняются из корня репозитория.

### 1. Локально без Docker

Нужны Node.js 20+ и npm. По умолчанию frontend использует mock-backend: доступны все экраны и демо-матч без сервера.

**Windows PowerShell**

```powershell
npm --prefix frontend ci
npm run dev
```

**macOS / Linux**

```sh
npm --prefix frontend ci && npm run dev
```

Откройте [http://localhost:5173](http://localhost:5173).

### 2. Полный стек в Docker

Нужны Docker Desktop (Windows/macOS) или Docker Engine с Compose (Linux).

**Windows PowerShell**

```powershell
if (-not (Test-Path backend/.env.local)) { Copy-Item backend/.env.local.example backend/.env.local }
docker compose --env-file backend/.env.local build api web
docker compose --env-file backend/.env.local run --rm --no-deps --user 0:0 -v "./backend/certs:/keys:rw" api sh -ec 'JWT_KEYS_DIR=/keys python scripts/generate_keys.py && chown 10001 /keys/jwt_private.pem'
docker compose --env-file backend/.env.local up -d --wait
```

**macOS / Linux**

```sh
test -f backend/.env.local || cp backend/.env.local.example backend/.env.local
docker compose --env-file backend/.env.local build api web
docker compose --env-file backend/.env.local run --rm --no-deps --user 0:0 -v "./backend/certs:/keys:rw" api sh -ec 'JWT_KEYS_DIR=/keys python scripts/generate_keys.py && chown 10001 /keys/jwt_private.pem'
docker compose --env-file backend/.env.local up -d --wait
```

Команда `run ... generate_keys.py` нужна один раз — она создаёт пару RS256-ключей в `backend/certs/`. Откройте [http://localhost:5173](http://localhost:5173).

| Что | Адрес |
|---|---|
| Игра | `http://localhost:5173` |
| Проверка готовности | `http://localhost:5173/health/ready` |
| Документация API | `http://localhost:8000/docs` |
| PostgreSQL и Redis на хосте | `127.0.0.1:5432`, `127.0.0.1:16379` |

Остановить стек: `docker compose --env-file backend/.env.local down`. Данные PostgreSQL в томе `pgdata` сохраняются; `down -v` удаляет и их. API сам применяет миграции Alembic при старте, а активные комнаты обслуживает один Uvicorn worker.

### 3. Игра на одной сети

Оба устройства должны быть в одной локальной сети: Wi-Fi, Ethernet или точка доступа телефона. Docker запускается только на одном компьютере (хосте), второму нужен только браузер.

Узнайте IPv4 хоста:

| ОС | Команда |
|---|---|
| Windows | `ipconfig` — «IPv4-адрес» активного адаптера |
| macOS | `ipconfig getifaddr en0` для Wi-Fi; для другого интерфейса подставьте его имя |
| Linux | `ip -br -4 addr` — адрес активного интерфейса |

В `backend/.env.local` укажите адрес хоста. Ниже пример `192.168.1.10` — замените его своим:

```dotenv
LOCAL_WEB_BIND=192.168.1.10
LOCAL_WEB_PORT=5173
FRONTEND_URL=http://192.168.1.10:5173
CORS_ALLOW_ORIGINS=["http://192.168.1.10:5173"]
GAME_MAX_PLAYERS=2
```

`GAME_MAX_PLAYERS=2` включает комнату на двоих. Без этой строки действует значение по умолчанию — три игрока.

Перезапустите `web`:

```sh
docker compose --env-file backend/.env.local up -d --wait web
```

На обоих устройствах откройте `http://192.168.1.10:5173/` (свой IP). HTTP-режим позволяет играть с аватарами. Для видео нужен HTTPS — следующий раздел.

Если второй компьютер не открывает сайт, проверьте `http://192.168.1.10:5173/health/ready`, firewall хоста и доступность порта 5173.

### 4. Камеры: HTTPS

Браузер даёт доступ к камере только в secure context: на HTTPS или `localhost`. Адрес `http://<IP>` таким не является, поэтому камера на нём не запускается — игра работает с аватарами.

На хосте установите [mkcert](https://github.com/FiloSottile/mkcert#installation): Windows — `choco install mkcert`, macOS — `brew install mkcert`, Linux — пакет дистрибутива или бинарник с GitHub.

Создайте каталог для сертификата и выпустите его на IP хоста:

**Windows PowerShell**

```powershell
New-Item -ItemType Directory -Force infrastructure/certs/camera.local | Out-Null
mkcert -install
mkcert -cert-file infrastructure/certs/camera.local/fullchain.pem -key-file infrastructure/certs/camera.local/privkey.pem 192.168.1.10
mkcert -CAROOT
```

**macOS / Linux**

```sh
mkdir -p infrastructure/certs/camera.local
mkcert -install
mkcert -cert-file infrastructure/certs/camera.local/fullchain.pem -key-file infrastructure/certs/camera.local/privkey.pem 192.168.1.10
mkcert -CAROOT
```

`mkcert -CAROOT` покажет каталог с `rootCA.pem`. Передайте второму устройству **только** этот файл. `rootCA-key.pem` и `privkey.pem` остаются на хосте.

Установите доверие к корневому сертификату на втором устройстве:

- **Windows:** `certutil -user -addstore Root .\rootCA.pem` (если сертификат уже в `.cer`, подставьте имя этого файла)
- **macOS:**
  ```sh
  security add-trusted-cert -r trustRoot -p ssl \
    -k "$HOME/Library/Keychains/login.keychain-db" \
    "$HOME/Downloads/rootCA.pem"
  ```
- **Linux:** импортируйте `rootCA.pem` в доверенные корневые сертификаты системы или браузера.

В `backend/.env.local` замените origin на HTTPS:

```dotenv
FRONTEND_URL=https://192.168.1.10:5443
CORS_ALLOW_ORIGINS=["https://192.168.1.10:5443"]
```

Запустите HTTP и HTTPS вместе:

```sh
docker compose --env-file backend/.env.local \
  -f docker-compose.yml -f docker-compose.camera.yml \
  up -d --wait
```

На обоих устройствах откройте `https://192.168.1.10:5443/` без предупреждения о сертификате. Нажмите **«Включить веб-камеру»**, разрешите доступ и дождитесь предпросмотра **до** создания комнаты или входа. Если камера недоступна, игра остаётся доступной с аватарами; плашка с подсказкой про HTTPS исчезает через 5 секунд.

### 5. Как начать играть

1. На каждом устройстве введите свой ник и нажмите **«Играть»**.
2. На хосте нажмите **«Создать комнату»** и передайте четырёхсимвольный код.
3. Второй игрок вводит код в **«Войти по коду»** и нажимает **«Войти»**.
4. Когда в лобби видны оба игрока, каждый нажимает **«Я готов»**.
5. Матч начнётся автоматически. Для видео камеру включают до входа в комнату.

Для игры втроём установите `GAME_MAX_PLAYERS=3` (значение по умолчанию) и повторите шаги для третьего устройства. Для проверки на одном компьютере откройте два разных профиля браузера.

## Если игроки в разных сетях

Можно поднять временный HTTPS-туннель Cloudflare на хосте с Docker. На втором компьютере нужен только браузер.

```sh
docker run --rm --network "container:$(docker compose --env-file backend/.env.local ps -q web)" cloudflare/cloudflared:latest tunnel --url http://127.0.0.1:80
```

Дождитесь адреса вида `https://несколько-слов.trycloudflare.com` и откройте его на обоих устройствах. Терминал с туннелем должен оставаться открытым до конца игры. Для камер этот адрес уже HTTPS; отдельный сертификат не нужен.

## Если что-то не работает

- **Сайт не открывается со второго устройства.** Проверьте `http://<IP-хоста>:5173/health/ready`, firewall и что оба устройства в одной сети. На Windows разрешите входящие подключения Docker Desktop; на macOS — входящие для Docker.
- **Браузер предупреждает о сертификате.** Корневой сертификат mkcert не установлен на этом устройстве. Повторите установку `rootCA.pem` и перезапустите браузер.
- **Камера не включается.** Откройте именно `https://<IP>:5443`, а не HTTP-адрес. Проверьте разрешение камеры в браузере.
- **Видео соперника не появляется, хотя предпросмотр есть.** Сеть может изолировать клиентов (частая проблема гостевого Wi-Fi). Матч можно доиграть с аватарами; для видео в таких сетях нужен TURN — он настраивается в production-конфигурации.
- **Ключи уже существуют.** Команда `generate_keys.py` без `--force` не перезаписывает `backend/certs/`; это нормально.

## Разработка и проверки

```sh
npm run build
```

Backend-проверки выполняются из каталога `backend/`:

```sh
poetry install --with dev
poetry run ruff check .
poetry run ruff format --check .
poetry run mypy .
poetry run pytest
```

Часть тестов требует PostgreSQL и Redis; адреса задаются через `TEST_DATABASE_URL` и `TEST_REDIS_URL` (см. `.github/workflows/backend-ci.yml`).

## Production

1. Направьте DNS-имена игры и TURN на сервер, выпустите TLS-сертификаты для каждого имени.
2. Скопируйте `backend/.env.prod.example` в `backend/.env.prod` и заполните публичные HTTPS-origin, пароли, TURN-секрет и пути к сертификатам.
3. Передайте секреты через окружение: `POSTGRES_PASSWORD`, `REDIS_PASSWORD`, `TURN_STATIC_AUTH_SECRET`. Для TURN используйте случайный hex-секрет. Боевые значения не храните в `backend/.env.prod`; экспортируйте их в окружение перед запуском.
4. Откройте TCP 80/443 для nginx, TCP и UDP 3478/5349 для coturn и UDP 49160–49200 для relay-аллокаций.
5. Запустите production-конфигурацию:

```sh
docker compose --env-file backend/.env.prod \
  -f docker-compose.yml -f docker-compose.prod.yml \
  up -d --build --wait
```

Проверьте `https://<game-host>/health/ready`: `postgres` и `redis` должны быть `ok`. Для проверки TURN подключитесь из двух разных сетей и посмотрите выбранную ICE-пару в `chrome://webrtc-internals` или `about:webrtc`; тип `relay` подтверждает, что видео идёт через TURN.

## Конфигурация

### Локальная игра

Основной файл — `backend/.env.local` (создаётся из `backend/.env.local.example`).

| Переменная | Назначение |
|---|---|
| `LOCAL_WEB_BIND` | IP, на котором nginx доступен: `127.0.0.1` или LAN-IP хоста |
| `LOCAL_WEB_PORT` | HTTP-порт сайта, по умолчанию `5173` |
| `CAMERA_WEB_PORT` | HTTPS-порт для `docker-compose.camera.yml`, по умолчанию `5443` |
| `CAMERA_TLS_DIR` | Каталог с `fullchain.pem` и `privkey.pem`, по умолчанию `./infrastructure/certs/camera.local` |
| `LOCAL_API_PORT` | Порт API на хосте, по умолчанию `8000` |
| `LOCAL_POSTGRES_PORT` | Порт PostgreSQL на хосте, по умолчанию `5432` |
| `LOCAL_REDIS_PORT` | Порт Redis на хосте, по умолчанию `16379` |
| `FRONTEND_URL` | Публичный origin сайта: HTTP или HTTPS |
| `CORS_ALLOW_ORIGINS` | Тот же origin в виде JSON-массива |
| `GAME_MAX_PLAYERS` | `2` или `3`; по умолчанию `3` |
| `TURN_ENABLED` | Для игры в одной сети — `false` |
| `JWT_KEY_DIR` | Host-каталог с ключами, по умолчанию `./backend/certs`; внутри контейнера используется `/app/certs` |

Для frontend без Docker используется `frontend/.env.local` из `frontend/.env.local.example`: `VITE_USE_MOCKS=true` — демо без backend, `false` — реальный API через `VITE_API_BASE` и `VITE_WS_BASE`.

После изменения локальных настроек перезапустите нужные сервисы:

```sh
docker compose --env-file backend/.env.local up -d --wait
```

Для HTTPS добавьте `-f docker-compose.camera.yml`.

### Production

Основной файл — `backend/.env.prod` (создаётся из `backend/.env.prod.example`). При `APP_ENV=prod` приложение не стартует, если `DEBUG=true`, `FRONTEND_URL` не HTTPS или TURN выключен.

| Переменная | Назначение |
|---|---|
| `APP_ENV`, `DEBUG` | `prod`, `false` |
| `FRONTEND_URL`, `CORS_ALLOW_ORIGINS` | Публичный HTTPS-origin |
| `POSTGRES_PASSWORD`, `REDIS_PASSWORD` | Пароли; Compose требует их из окружения |
| `TURN_ENABLED`, `TURN_URLS`, `STUN_URLS` | `true` и публичные адреса TURN/STUN |
| `TURN_STATIC_AUTH_SECRET` | Общий секрет API и coturn |
| `TURN_EXTERNAL_IP` | Публичный IPv4, который coturn объявляет клиентам |
| `WEB_TLS_DIR`, `TURN_TLS_DIR` | Каталоги с TLS-сертификатами nginx и coturn |
| `JWT_KEY_DIR` | Host-каталог с RS256-ключами |

Точные команды и переменные production-overlay приведены в разделе [Production](#production). Дополнительные детали: [API contract](docs/api-contract.md), [архитектура](docs/architecture.md).
