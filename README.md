# WebCam Potato

Two or three players use webcam-powered cursors to hit a shared potato. The browser sends input over WebSocket, FastAPI runs the match, and WebRTC carries the camera streams. (Два игрока отбивают картошку курсорами с веб-камерой. Сервер ведёт матч, а WebRTC передаёт видео.)

## Windows: сыграть вдвоём через Wi-Fi телефона

Один Windows-ПК запускает игру в Docker Desktop. На втором ПК нужен только браузер. Этот способ бесплатный и подходит для игры с аватарами.

1. Включите точку доступа на телефоне. Подключите **оба ПК к одной и той же сети телефона**.
2. На Windows-ПК с игрой запустите Docker Desktop. Откройте PowerShell в папке репозитория (там лежит `docker-compose.yml`). Если это первая установка, сначала подготовьте `backend/.env.local` и ключи по разделу [локального запуска](#run-locally-локальный-запуск). На уже настроенном ПК этот шаг подготовки можно пропустить.
3. Выполните `ipconfig`. В разделе **«Адаптер беспроводной локальной сети»** найдите **IPv4-адрес**. В примере ниже это `172.20.10.13`. Подставьте **адрес Windows-ПК** в первую строку и выполните команды в одном окне PowerShell.

   ```powershell
   $env:LOCAL_WEB_BIND = '172.20.10.13'
   $env:LOCAL_WEB_PORT = '5174'
   docker compose --env-file backend/.env.local up -d --wait web
   "http://${env:LOCAL_WEB_BIND}:${env:LOCAL_WEB_PORT}/"
   ```

4. Откройте напечатанную ссылку **на обоих ПК**. На каждом введите свой ник и нажмите **«Играть»**. Первый игрок нажимает **«Создать комнату»** и передаёт другу код из четырёх символов. Второй вводит код и нажимает **«Войти»**. Когда видны оба ника, оба нажимают **«Я готов»**.

**Если друг не видит сайт**, добавьте `/health/ready` к адресу (например, `http://172.20.10.13:5174/health/ready`). Если `postgres` и `redis` показывают `ok` на хосте, проверьте тот же адрес со второго ПК. Если он открывается только на хосте, проверьте разрешение на входящие TCP-подключения для Docker Desktop в брандмауэре Windows и возможность связи между устройствами в точке доступа телефона.

**После игры** выполните на хосте `docker compose --env-file backend/.env.local stop`. Для следующего запуска повторите шаг 3 с текущим IPv4.

По умолчанию комната рассчитана на троих. Для запуска вдвоём добавьте GAME_MAX_PLAYERS=2 в backend/.env.local до запуска API.

## Быстрый старт для двоих — одна HTTPS-ссылка

**Если вы уже выполнили три команды Docker из README, осталась одна команда на ПК с игрой.** Она создаст бесплатную временную ссылку через Cloudflare Quick Tunnel. У друга может быть Windows, macOS или Linux — на его ПК нужен только браузер. Телефон может раздавать Wi-Fi обоим компьютерам. Для этого способа нужен работающий интернет на обоих ПК. Регистрация, домен и настройка телефона не требуются. [Cloudflare Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)

1. **Выберите ПК A, на котором запущена игра.** Даже если репозиторий скачан на оба компьютера, все команды выполняйте только на ПК A. Откройте на нём [проверку готовности игры](http://127.0.0.1:5173/health/ready). Если у `postgres` и `redis` указан `ok`, переходите к шагу 2. При первой установке выполните [локальный запуск](#run-locally-локальный-запуск). Если стек уже настроен, но остановлен, запустите его из корня репозитория командой `docker compose --env-file backend/.env.local -f docker-compose.yml up -d --wait`. Здесь используется обычная конфигурация Docker со стандартным портом 5173.

2. **На ПК A откройте терминал в корне репозитория** (рядом с `docker-compose.yml`). Вставьте всю строку целиком. Она одинакова для Windows PowerShell, Terminal на macOS и Bash на Linux.

   ```sh
   docker run --rm --network "container:$(docker compose --env-file backend/.env.local ps -q web)" cloudflare/cloudflared:latest tunnel --url http://127.0.0.1:80
   ```

   При первом запуске Docker скачает образ `cloudflared`. Команда подключает его к сети работающего контейнера `web`, где nginx слушает порт 80. Дождитесь адреса вида `https://несколько-слов.trycloudflare.com` и сообщения `Registered tunnel connection`. Оставьте терминал открытым до конца игры.

3. **Скопируйте HTTPS-адрес из терминала и отправьте его другу.** Оба откройте именно этот адрес в браузере. Временный сайт доступен любому, у кого есть ссылка. Для проверки с ПК B можно дописать к адресу `/health/ready` — должен появиться тот же ответ, что и на ПК A. Затем вернитесь на главную страницу по полученной ссылке.

4. **Войдите в одну комнату.** Введите разные ники и нажмите **«Играть»**. Для матча с видео каждый нажимает **«Включить веб-камеру»** и разрешает доступ до входа в комнату. Для игры с аватарами просто пропустите кнопку камеры. Игрок A нажимает **«Создать комнату»** и отправляет другу **код из четырёх символов**. Игрок B вводит код в поле **«Войти по коду»** и нажимает **«Войти»**. Когда в лобби видны оба ника, каждый нажимает **«Я готов»**. Сервер начнёт матч.

5. **После матча нажмите `Ctrl+C` в терминале с туннелем на ПК A.** Публичная ссылка перестанет работать. Для следующей партии при работающей игре повторите шаг 2 и отправьте другу новый адрес.

**Если матч идёт, но видео друга не видно**, проверьте, есть ли у каждого предпросмотр своей камеры. Игра и сигналы для соединения идут через HTTPS-ссылку и WebSocket. Само видео браузеры передают отдельно по WebRTC. Если точка доступа изолирует клиентов и прямое соединение не установилось, вы всё равно можете закончить матч с аватарами. Для передачи видео в таких сетях в проекте предусмотрен [TURN-сервер](#deploy-with-tls-and-turn-публичный-сервер).

### Если по ссылке Cloudflare появляется Error 1016

1. На ПК с Docker откройте [локальную проверку](http://127.0.0.1:5173/health/ready). Если у `postgres` и `redis` указан `ok`, локальный сервер готов. Если проверка не открывается, сначала вернитесь к шагу 1 быстрого старта.
2. Посмотрите терминал с туннелем. Если там повторяются `TLS handshake with edge error: EOF` и `Retrying connection`, соединение контейнера с Cloudflare обрывается при установке TLS. Адрес может появиться в терминале ещё до регистрации туннеля. Для временного домена DNS настраивает Cloudflare. [Ошибка 1016](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-1xxx-errors/error-1016/) · [Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)
3. Если нужна HTTPS-ссылка для камер, остановите туннель клавишами `Ctrl+C` и попробуйте HTTP/2 поверх TCP. На ПК с Docker из корня репозитория выполните:

   ```sh
   docker run --rm --network "container:$(docker compose --env-file backend/.env.local ps -q web)" cloudflare/cloudflared:latest tunnel --protocol http2 --url http://127.0.0.1:80
   ```

   Дождитесь `Registered tunnel connection`. Откройте **новый** HTTPS-адрес с добавленным `/health/ready`. Если проверки вернули `ok`, отправьте другу новый адрес главной страницы. HTTP/2 требует исходящего TCP-соединения на порт 7844. Если регистрация снова прерывается, можно сразу сыграть по Wi-Fi следующим способом. [Диагностика соединения Cloudflare](https://developers.cloudflare.com/tunnel/troubleshooting/)

### Сыграть сразу через точку доступа телефона, без туннеля

Этот вариант подходит для матча с аватарами, когда локальная проверка на ПК A уже возвращает `ok`. Оба компьютера должны быть подключены к одному Wi-Fi телефона. Интернет для самого матча не требуется.

1. Узнайте **Wi-Fi IPv4 компьютера с Docker**. На macOS он указан в «Системные настройки → Wi-Fi → Подробнее → TCP/IP», на Windows — в выводе `ipconfig` у адаптера Wi-Fi, на Linux — в выводе `ip -br -4 addr` у беспроводного интерфейса. Ниже `192.168.1.10` приведён для примера.
2. В корне репозитория на ПК A выполните команду, **заменив IP на свой**. Она временно открывает ещё один nginx на порту 5174 и подключает его к уже работающему игровому серверу. Оставьте терминал открытым.

   ```sh
   docker compose --env-file backend/.env.local -f docker-compose.yml run --rm --no-deps -p "192.168.1.10:5174:80" web
   ```

3. На ПК B откройте `http://192.168.1.10:5174/health/ready` со своим IP хоста. Получили `ok`? На обоих ПК откройте `http://192.168.1.10:5174/`. Используйте разные ники, создайте одну комнату, передайте её четырёхсимвольный код и оба нажмите **«Я готов»**. После игры нажмите `Ctrl+C` в терминале из шага 2.
4. Если проверка по Wi-Fi-адресу открывается только на ПК A, проверьте, разрешает ли его брандмауэр входящее соединение от ПК B на TCP 5174 и разрешает ли точка доступа связь между клиентами. Для игры с камерами через локальную сеть используйте инструкцию по HTTPS ниже.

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
docker compose --env-file backend/.env.local -f docker-compose.yml run --rm --no-deps --user 0:0 -v "./backend/certs:/keys:rw" api sh -ec 'JWT_KEYS_DIR=/keys python scripts/generate_keys.py && chown 10001 /keys/jwt_private.pem'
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

## Frontend dev server (прототип без Docker)

The React prototype can run without the backend: by default it uses the mock backend package and covers the full screen flow. From the repository root, install the frontend dependencies once and start Vite:

```sh
npm --prefix frontend ci
npm run dev
```

`npm run dev` is a root-level proxy for `frontend/`, so both `npm run dev` here and `cd frontend && npm run dev` start the same Vite server on [localhost:5173](http://localhost:5173). To call the real API instead of mocks, create `frontend/.env.local` from `frontend/.env.local.example`, set `VITE_USE_MOCKS=false`, and start the backend from the section below. (Корневой `npm run dev` запускает тот же Vite-сервер, что и команда из каталога `frontend/`.)

## Run locally (локальный запуск)

Use Docker with Linux containers and Compose 2.24.4 or newer. From the repository root, copy `backend/.env.local.example` to `backend/.env.local` on first setup. The template's origin matches the default web port, 5173. (При первой установке скопируйте шаблон. Существующий файл с настройками можно использовать повторно.)

```sh
docker compose --env-file backend/.env.local build api web
docker compose --env-file backend/.env.local run --rm --no-deps --user 0:0 -v "./backend/certs:/keys:rw" api sh -ec 'JWT_KEYS_DIR=/keys python scripts/generate_keys.py && chown 10001 /keys/jwt_private.pem'
docker compose --env-file backend/.env.local up -d --wait
```

Run the middle command once, when the key pair is absent. The API reads these keys from a read-only mount as UID 10001. On Linux an existing private key with mode 0600 must be readable by this UID. (Ключи создаются один раз и сохраняются при перезапуске.)

Open [the game](http://localhost:5173) in two browser profiles, use different nicknames, create a room and join it with the invite link. Both clients connect to nginx on the same origin. The Compose build uses the real API and WebSocket even if a separate Vite development server uses mocks. (Для проверки вдвоём на одном компьютере откройте два профиля браузера, войдите под разными именами и используйте общую комнату.)

| What to check | Local address |
|---|---|
| SPA, REST and room WebSocket | `http://localhost:5173`, `/api/v1/…`, `/api/v1/ws/{code}` |
| PostgreSQL and Redis readiness through nginx | [localhost:5173/health/ready](http://localhost:5173/health/ready) |
| Interactive API documentation | [localhost:8000/docs](http://localhost:8000/docs) |
| Host-side development database and Redis | `127.0.0.1:5432`, `127.0.0.1:16379` |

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
