# WebCam Potato

Two players use webcam-powered cursors to hit a shared potato. The browser sends input over WebSocket, FastAPI runs the match, and WebRTC carries the camera streams. (Два игрока отбивают картошку курсорами с веб-камерой. Сервер ведёт матч, а WebRTC передаёт видео.)

## Play on two PCs over Wi-Fi (два компьютера в одной сети)

**Выберите один компьютер для запуска игры.** Пусть ПК A запускает Docker и открывает игру в браузере. ПК B открывает тот же сайт в браузере. Телефон раздаёт Wi-Fi обоим компьютерам. Если у вас две копии репозитория, для этой партии используйте копию на ПК A. У двух запущенных стеков отдельные комнаты, поэтому оба игрока должны подключиться к одному серверу. (Run one game server. Both browsers connect to it.)

Обычный запуск из раздела ниже публикует игру на `127.0.0.1:5173`, доступном с ПК A. Для двух компьютеров опубликуйте nginx на Wi-Fi-адресе ПК A. **Начните с HTTP и аватаров**, чтобы проверить соединение и сыграть первый матч. Камеры можно включить после настройки HTTPS. [Публикация портов Docker](https://docs.docker.com/engine/network/port-publishing/)

### 1. Подключите оба компьютера к телефону и найдите адрес ПК A

Включите точку доступа на телефоне. Подключите оба ПК к её Wi-Fi и выполните команду для своей системы **на ПК A**.

| Система хоста | Как узнать IPv4 |
|---|---|
| Windows | В PowerShell выполните `ipconfig`. Возьмите «IPv4-адрес» в разделе адаптера Wi-Fi. |
| macOS | В Terminal выполните `networksetup -listallhardwareports`. Найдите `Device` в разделе Wi-Fi. Если это `en0`, выполните `ipconfig getifaddr en0`. Для другого интерфейса подставьте его имя. |
| Linux | В терминале выполните `ip -br -4 addr show`. Найдите интерфейс Wi-Fi, например `wlp2s0`. Если указано `192.168.43.101/24`, IPv4 — `192.168.43.101`. |

Дальше для примера используется `192.168.1.10`. Подставляйте **IPv4 ПК A**, полученный после подключения к телефону. Адрес телефона в поле «Основной шлюз» ведёт к точке доступа. [Команда macOS](https://knowledge.broadcom.com/external/article/381804/how-to-determine-which-network-connectio.html) · [Команда Linux](https://man7.org/linux/man-pages/man8/ip.8.html)

### 2. Подготовьте Docker и настройки на ПК A

Запустите Docker Desktop на Windows или macOS, либо Docker Engine на Linux. Нужны Linux-контейнеры и Docker Compose 2.24.4 или новее. Откройте терминал **в корне репозитория**, рядом с `docker-compose.yml`, и выполните `docker compose version`.

Если `backend/.env.local` уже есть, переходите к редактированию. При первом запуске создайте файл из шаблона.

**Windows PowerShell**

```powershell
if (-not (Test-Path backend/.env.local)) {
    Copy-Item backend/.env.local.example backend/.env.local
}
```

**macOS или Linux**

```sh
test -f backend/.env.local || cp backend/.env.local.example backend/.env.local
```

В `backend/.env.local` замените следующие строки. Они задают общий адрес и ссылку-приглашение.

```dotenv
FRONTEND_URL=http://192.168.1.10:5173
CORS_ALLOW_ORIGINS=["http://192.168.1.10:5173"]
TURN_ENABLED=false
```

### 3. Опубликуйте сайт на Wi-Fi-адресе ПК A

В корне репозитория на ПК A создайте файл `docker-compose.lan.local`. В Windows проверьте, что редактор сохранил файл именно с этим именем. Укажите свой IP. `!override` заменяет стандартную привязку nginx к `127.0.0.1`. [Перезапись параметров Compose](https://docs.docker.com/reference/compose-file/merge/#replace-value)

```yaml
services:
  web:
    ports: !override
      - "192.168.1.10:5173:80"
```

Если вы уже собирали образы и генерировали JWT-ключи, переходите к запуску ниже. При первом запуске выполните эти команды. Вторая команда нужна один раз, когда пары ключей в `backend/certs/` ещё нет. Команды одинаковы в PowerShell, Bash и Zsh.

```sh
docker compose --env-file backend/.env.local -f docker-compose.yml build api web
docker compose --env-file backend/.env.local -f docker-compose.yml run --rm --no-deps --user 0:0 -v "./backend/certs:/app/certs" api sh -ec 'python scripts/generate_keys.py && chown 10001 /app/certs/jwt_private.pem'
```

Запустите или обновите существующий стек на ПК A.

```sh
docker compose --env-file backend/.env.local -f docker-compose.yml -f docker-compose.lan.local up -d --wait
docker compose --env-file backend/.env.local -f docker-compose.yml -f docker-compose.lan.local ps
```

### 4. Откройте игру на двух компьютерах

1. На ПК A откройте `http://192.168.1.10:5173/health/ready`. Ожидается ответ со статусом `ok` и проверками `postgres` и `redis`.
2. На ПК B откройте **тот же адрес**. Когда проверка доступна с обоих ПК, откройте на обоих `http://192.168.1.10:5173/`. На ПК B достаточно браузера.
3. Введите разные ники. Игрок на ПК A создаёт комнату и отправляет ссылку или код. Игрок на ПК B входит в эту комнату. Оба отмечают готовность в лобби. Игра по LAN-адресу через HTTP использует аватары. [Доступ браузера к камере](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia#security)

### Если сайт открывается на ПК A, но не на ПК B

С ПК B проверьте доступ к порту хоста, подставив его IPv4.

| Система второго ПК | Команда | Признак успеха |
|---|---|---|
| Windows PowerShell | `Test-NetConnection 192.168.1.10 -Port 5173` | `TcpTestSucceeded: True` |
| macOS или Linux | `nc -vz 192.168.1.10 5173` | TCP-соединение установлено. Если `nc` отсутствует, откройте `/health/ready` в браузере. |

При неудаче проверьте, что оба ПК подключены к точке доступа телефона, IPv4 ПК A совпадает с файлом Compose, а брандмауэр хоста пропускает входящие соединения от ПК B к TCP 5173. В Windows проверьте правила для активного сетевого профиля. В macOS проверьте, что брандмауэр разрешает входящие соединения Docker Desktop. В Linux проверьте правила хоста для порта, опубликованного Docker. [Проверка TCP в PowerShell](https://learn.microsoft.com/powershell/module/nettcpip/test-netconnection)

Если хост доступен себе и брандмауэр пропускает подключение, но второй ПК всё равно не видит порт, точка доступа может изолировать Wi-Fi-клиентов. Используйте сеть, в которой клиенты видят друг друга, или подключите компьютеры по Ethernet. Если телефон выдал ПК A новый IP, обновите его в `backend/.env.local` и `docker-compose.lan.local`, затем повторите запуск. Для HTTPS также выпустите сертификат на новый IP.

### 5. Включите камеры через HTTPS

После успешной игры по HTTP выпустите сертификат для IP хоста. Установите mkcert на ПК A. На macOS можно использовать `brew install mkcert`, на Windows — `choco install mkcert`, на Linux — пакет своего дистрибутива или готовый бинарник. Для браузерного хранилища сертификатов Linux может потребоваться `libnss3-tools` в Debian/Ubuntu или `nss-tools` в Fedora. [Установка mkcert](https://github.com/FiloSottile/mkcert#installation)

**На ПК A** из корня репозитория создайте папку для сертификатов. В PowerShell используйте `New-Item -ItemType Directory -Force ./infrastructure/certs/lan.local`. В macOS и Linux используйте `mkdir -p ./infrastructure/certs/lan.local`. Затем выполните команды с вашим IP.

```sh
mkcert -install
mkcert -cert-file ./infrastructure/certs/lan.local/fullchain.pem -key-file ./infrastructure/certs/lan.local/privkey.pem 192.168.1.10
mkcert -CAROOT
```

Передайте на ПК B только `rootCA.pem` из каталога, который напечатала последняя команда. Храните `rootCA-key.pem` и `privkey.pem` на ПК A. На ПК B установите доверие к CA и перезапустите браузер. [Импорт CA на втором устройстве](https://github.com/FiloSottile/mkcert#installing-the-ca-on-other-systems)

- **Windows** — в PowerShell из папки с полученным файлом выполните `certutil -user -addstore Root .\rootCA.pem`.
- **macOS или Linux** — установите mkcert. Поместите полученный `rootCA.pem` в отдельную папку, откройте в ней терминал и выполните `CAROOT="$PWD" mkcert -install`.

На ПК A замените `http` на `https` в обеих строках адреса в `backend/.env.local`.

```dotenv
FRONTEND_URL=https://192.168.1.10:5173
CORS_ALLOW_ORIGINS=["https://192.168.1.10:5173"]
```

Замените содержимое `docker-compose.lan.local` на следующий вариант, подставив тот же IP.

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

Снова выполните `docker compose --env-file backend/.env.local -f docker-compose.yml -f docker-compose.lan.local up -d --wait` на ПК A. На обоих ПК откройте `https://192.168.1.10:5173/` без предупреждения о сертификате. На экране комнаты нажмите **«Включить веб-камеру»** и разрешите доступ **до** создания комнаты или входа в неё. Если матч работает, а видео соперника не появляется, проверьте разрешение камеры у обоих игроков и возможность прямого WebRTC-соединения в сети телефона. [Камеры и WebRTC в LAN](docs/api-contract.md#195-пошагово-игра-вдвоём-по-wi-fi-и-в-интернете)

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
