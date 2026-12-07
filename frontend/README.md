# WebCam Potato frontend

React + Vite + Tailwind CSS frontend. The real service adapter follows `docs/api-contract.md`; an isolated workspace package at `packages/mock-backend` supplies contract-shaped demo data and a local-only match simulator.

## Run the demo

```sh
npm install
npm run dev
```

The local example uses `VITE_USE_MOCKS=true`. Use “Добавить демо-соперника” in the lobby to walk through a full match without a backend.

## Check the two-player flow

In mock mode, use “Добавить демо-соперника” and then “Готовность демо-соперника” to start a simulated match in one browser. The mock keeps rooms in that page's memory, so a second browser cannot join it. A real two-browser match requires the shared backend; the current backend composition root still raises `NotImplementedError` until production adapters are wired. Once that is implemented, set `VITE_USE_MOCKS=false`, run the backend on port `8000`, and start the frontend with `npm run dev`. Open `http://localhost:5173` in both browsers, create a room in one, copy the room code, join with that code in the other, and mark both players ready. `localhost` permits camera access in both browsers.

## Connect to the backend

Set `VITE_USE_MOCKS=false`. By default, HTTP and WebSocket requests go to the same origin and Vite proxies `/api` and WebSocket upgrades to `http://localhost:8000`. To call a separate API directly, set `VITE_API_BASE` and `VITE_WS_BASE` as in `.env.local.example`.

The browser client implements guest auth, profile, room create/read/delete, leaderboard, RTC configuration, `/api/v1/ws/{room_code}?token=...`, the JSON `{type, data}` envelope, `join_room` as the first WebSocket frame, `ready`, `unready`, `cursor_move`, `ping`, WebRTC signaling, and `leave_room`.

On the game screen the local player marker follows the pointer and is constrained to the sector received in `game_started.geometry`. The frontend sends normalized cursor coordinates; it does not simulate or decide the potato physics, score, goals, or match result when the real backend is selected. Game state snapshots are interpolated for display.

The webcam permission is requested before entering a room so the client can send the correct `avatar_mode`. WebRTC media uses the server's `GET /api/v1/rtc/config` response and is signaled through the room WebSocket. Camera access requires `localhost` or HTTPS.
